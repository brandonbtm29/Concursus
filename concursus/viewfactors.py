"""View factors between straight pieces of surface in the plane (infinitely long in the third direction).

From a point, the view factor to a piece that spans the angles a to b from the normal is (sin b - sin a)/2.
That is exact, so the only error is the average over the points of the emitting piece. Pieces that hide
others are found by sweeping over the angles: between two neighbouring ends the nearest piece is seen.
Two pieces in full view of each other get Hottel's crossed strings instead, which has no error at all.

A piece may reflect a part of what arrives like a mirror. What a point sees in a flat mirror is what its image
behind the mirror sees through it, so the same sweep is repeated from the image (Sparrow and Lin 1965, Int. J.
Heat Mass Transfer 8, 769). A curved mirror has no single image: there one ray is followed for every piece
that a point sees, turned by the true normal at the place it meets.

Nothing here knows about meshes, temperatures or solvers.
"""
from __future__ import annotations

import numpy as np

GAUSS_POINTS = 4
LITTLE = 1e-3               # what is left of a beam when the last mirror it meets gets all of it
LITTLE_RAY = 1e-2           # the same for the single rays of a curved mirror
BOUNCES = 5000


class Trapped(ValueError):
    """Radiation runs to and fro between perfect mirrors without end."""


def exchange_areas(P, normals, seen, mirrors=(), specular=None, bend=None):
    """``P`` (M, 2, 2) holds the end points of the pieces, ``normals`` (M, 2) the side they radiate to, ``seen``
    (M,) which of them take part. The others only hide what is behind them. ``mirrors`` lists symmetry lines as
    (axis, position): everything is then repeated on their other side.

    Returns three arrays, all length times view factor: S (N, N) among the N pieces that take part, symmetric;
    the view (N,) that ends on a piece that does not take part; and the view (N,) that meets nothing.

    ``specular`` (M,) is the share of the arriving radiation that each piece reflects like a mirror. Every view then
    also counts what is seen by way of the mirrors, so a row of S times (1 - specular) adds up to the length.
    ``bend`` (M, 2, 2) holds the true normals at both ends of each piece, where those of a curved mirror differ."""
    P, normals, seen = np.asarray(P, float), np.asarray(normals, float), np.asarray(seen, bool)
    who = np.flatnonzero(seen)
    N, M = len(who), len(P)
    A, B, nor = [P[:, 0]], [P[:, 1]], [normals]
    for axis, at in mirrors:                    # each line doubles what is there: two lines give four copies
        for k in range(len(A)):
            a, b, n = A[k].copy(), B[k].copy(), nor[k].copy()
            a[:, axis], b[:, axis], n[:, axis] = 2 * at - a[:, axis], 2 * at - b[:, axis], -n[:, axis]
            A.append(a), B.append(b), nor.append(n)
    copies = len(A)
    if specular is not None and np.any(specular):
        bend = [np.repeat(normals[:, None], 2, axis=1) if bend is None else np.asarray(bend, float)]
        for axis, _ in mirrors:
            bend += [b * np.where(np.arange(2) == axis, -1.0, 1.0) for b in bend]
    A, B, nor = np.concatenate(A), np.concatenate(B), np.concatenate(nor)
    length = np.linalg.norm(P[:, 1] - P[:, 0], axis=1)
    size = np.ptp(np.concatenate([A, B]), axis=0).max()
    gp, gw = np.polynomial.legendre.leggauss(GAUSS_POINTS)
    gp, gw = 0.5 * (gp + 1), 0.5 * gw
    F, full = np.zeros((N, len(A))), np.ones((N, len(A)), bool)
    mirror = None if specular is None or not np.any(specular) else _Mirrors(
        A, B, nor, np.concatenate(bend), np.tile(np.asarray(specular, float), copies), size)
    via, out = np.zeros_like(F), np.zeros(N)
    for row, i in enumerate(who):
        for s, w in zip(gp, gw):
            x = P[i, 0] + s * (P[i, 1] - P[i, 0])
            t = np.array([-normals[i][1], normals[i][0]])
            j, part, whole, beams = _view(x, normals[i], t, A, B, nor, 1e-10 * size)
            F[row, j] += w * part
            if mirror:
                mirror.follow(row, w, x, normals[i], t, beams, via, out)
            here = np.zeros(len(A), bool)
            here[j] = whole
            full[row] &= here
    opening = length[who] * np.maximum(1.0 - F.sum(axis=1), 0.0)
    if mirror:
        mirror.trace(via, out)
        opening += length[who] * out
        via = via.reshape(N, copies, M)
    F = F.reshape(N, copies, M)
    full = full.reshape(N, copies, M)[:, :, who]
    A, B = A.reshape(copies, M, 2)[:, who], B.reshape(copies, M, 2)[:, who]
    S = length[who, None, None] * F[:, :, who]
    lost = length[who] * F[:, :, ~seen].sum(axis=(1, 2))
    # A copy sees the original just as the original sees the copy, so the same index pair swapped is the way back
    both = full & full.transpose(2, 1, 0)
    a, c, b = np.nonzero(both)
    p1, p2, q1, q2 = P[who[a], 0], P[who[a], 1], A[c, b], B[c, b]
    d = lambda u, v: np.linalg.norm(u - v, axis=1)
    S[a, c, b] = 0.5 * np.abs(d(p1, q1) + d(p2, q2) - d(p1, q2) - d(p2, q1))
    S = S.sum(axis=1)
    if mirror:
        S += length[who, None] * via[:, :, who].sum(axis=1)
        lost += length[who] * via[:, :, ~seen].sum(axis=(1, 2))
    return 0.5 * (S + S.T), lost, opening


def _view(x, n, t, A, B, nor, tiny):
    """What a point ``x`` on a surface with normal ``n`` and tangent ``t`` sees: indices, view factor to each, whether
    each one is seen whole, and the beams (piece, from, to) in terms of the sine of the angle from the normal."""
    a, b = A - x, B - x
    ua, va, ub, vb = a @ t, a @ n, b @ t, b @ n
    facing = (np.einsum("ij,ij->i", a, nor) < -tiny) & (np.maximum(va, vb) > tiny)
    j = np.flatnonzero(facing)
    ua, va, ub, vb = ua[j], va[j], ub[j], vb[j]
    cut = (va < -tiny) | (vb < -tiny)           # reaches behind the surface: only the part in front counts
    with np.errstate(divide="ignore", invalid="ignore"):
        u0 = ua + (ub - ua) * va / (va - vb)
    ua, va = np.where(va < -tiny, u0, ua), np.maximum(va, 0.0)
    ub, vb = np.where(vb < -tiny, u0, ub), np.maximum(vb, 0.0)
    sa, sb = ua / np.hypot(ua, va), ub / np.hypot(ub, vb)
    lo, hi = np.minimum(sa, sb), np.maximum(sa, sb)
    wide = hi - lo > 1e-14
    j, lo, hi, cut, ua, va, ub, vb = (q[wide] for q in (j, lo, hi, cut, ua, va, ub, vb))
    order = np.argsort(lo)
    if len(j) and np.all(np.maximum.accumulate(hi[order])[:-1] <= lo[order][1:] + 1e-12):
        return j, 0.5 * (hi - lo), ~cut, (j, lo, hi)    # nothing hides anything
    if not len(j):
        return j, lo, cut, (j, lo, hi)
    ends = np.unique(np.concatenate([lo, hi]))
    i0, i1 = np.searchsorted(ends, lo), np.searchsorted(ends, hi)
    count = i1 - i0
    k = np.repeat(np.arange(len(j)), count)                                         # piece ...
    e = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count) + np.repeat(i0, count)   # ... in interval
    mid = 0.5 * (ends[e] + ends[e + 1])
    du, dv = mid, np.sqrt(np.maximum(1.0 - mid * mid, 0.0))
    eu, ev = ub[k] - ua[k], vb[k] - va[k]
    with np.errstate(divide="ignore", invalid="ignore"):
        dist = (ua[k] * ev - va[k] * eu) / (du * ev - dv * eu)
    dist = np.where(np.isfinite(dist), dist, np.inf)
    rank = np.lexsort((dist, e))
    first = np.r_[True, np.diff(e[rank]) > 0]
    k, e = k[rank][first], e[rank][first]
    part = np.bincount(k, ends[e + 1] - ends[e], len(j))
    return j, 0.5 * part, ~cut & (part > (hi - lo) * (1 - 1e-9)), (j[k], ends[e], ends[e + 1])


class _Mirrors:
    """Follows what reaches the pieces that reflect like a mirror."""

    def __init__(self, A, B, nor, bend, rho, size):
        self.A, self.B, self.nor, self.bend, self.rho, self.tiny = A, B, nor, bend, rho, 1e-10 * size
        self.curved = np.abs(bend - nor[:, None]).max(axis=(1, 2)) > 1e-6
        # pieces in one line act as one flat mirror
        key = np.round(np.column_stack([nor, np.einsum("ij,ij->i", A, nor) / size, rho]) * 1e7).astype(np.int64)
        self.plane = np.unique(key, axis=0, return_inverse=True)[1].reshape(-1)
        self.rays = []

    def follow(self, row, share, x, n, t, beams, via, out):
        """Add to ``via`` what the point sees by way of flat mirrors, and to ``out`` what leaves through openings.
        ``share`` is the weight of the point. What meets a curved mirror is kept for ``trace``."""
        todo = [(1.0, x, n, t, beams)]
        for _ in range(BOUNCES):
            if not todo:
                return
            after = []
            for w, x, n, t, (j, lo, hi) in todo:
                on = self.rho[j] > 0
                j, lo, hi = j[on], lo[on], hi[on]
                on = self.curved[j]
                if on.any():
                    self._as_rays(row, w * share, x, n, t, j[on], lo[on], hi[on])
                    j, lo, hi = j[~on], lo[~on], hi[~on]
                for p in np.unique(self.plane[j]):
                    mine = self.plane[j] == p
                    k, l, h = j[mine], lo[mine], hi[mine]
                    m, at, rho = self.nor[k[0]], self.A[k[0]], self.rho[k[0]]
                    if w * rho < LITTLE and rho < 1:
                        np.add.at(via[row], k, 0.5 * share * w * (h - l) * rho / (1 - rho))
                        continue
                    turn = lambda v: v - 2 * (v @ m) * m
                    x2, n2, t2 = at + turn(x - at), turn(n), turn(t)
                    seen = self._through(x2, n2, t2, m, at, *_join(l, h))
                    np.add.at(via[row], seen[0], 0.5 * share * w * rho * (seen[2] - seen[1]))
                    out[row] += 0.5 * share * w * rho * max((h - l).sum() - (seen[2] - seen[1]).sum(), 0.0)
                    after.append((w * rho, x2, n2, t2, seen))
            todo = after
        raise Trapped

    def _through(self, x, n, t, m, at, l, h):
        """The beams seen from the image ``x`` through the windows ``l`` to ``h``, beyond the mirror at ``at``."""
        a, b = (self.A - at) @ m, (self.B - at) @ m
        k = np.flatnonzero(np.maximum(a, b) > self.tiny)
        a, b, A, B = a[k, None], b[k, None], self.A[k], self.B[k]
        with np.errstate(divide="ignore", invalid="ignore"):
            cross = A + (B - A) * a / (a - b)
        A, B = np.where(a < 0, cross, A), np.where(b < 0, cross, B)
        j, lo, hi = _view(x, n, t, A, B, self.nor[k], self.tiny)[3]
        lo, hi = np.maximum(lo[:, None], l), np.minimum(hi[:, None], h)
        i, q = np.nonzero(hi - lo > 1e-14)
        return k[j[i]], lo[i, q], hi[i, q]

    def _as_rays(self, row, w, x, n, t, k, lo, hi):
        s, w = 0.5 * (lo + hi), 0.5 * w * (hi - lo)
        d = s[:, None] * t + np.sqrt(np.maximum(1 - s * s, 0.0))[:, None] * n
        m = self.nor[k]
        far = np.einsum("ij,ij->i", self.A[k] - x, m) / np.einsum("ij,ij->i", d, m)
        self.rays.append((np.full(len(k), row), w, x + far[:, None] * d, d, k))

    def _turn(self, x, d, k):
        """Directions after the rays ``d`` meet the pieces ``k`` at ``x``."""
        e = self.B[k] - self.A[k]
        s = np.clip(np.einsum("ij,ij->i", x - self.A[k], e) / np.einsum("ij,ij->i", e, e), 0, 1)[:, None]
        m = (1 - s) * self.bend[k, 0] + s * self.bend[k, 1]
        m /= np.linalg.norm(m, axis=1)[:, None]
        d = d - 2 * np.einsum("ij,ij->i", d, m)[:, None] * m
        under = np.minimum(np.einsum("ij,ij->i", d, self.nor[k]) - 1e-9, 0.0)   # never into the piece itself
        return d - under[:, None] * self.nor[k]

    def trace(self, via, out):
        """Follow the rays, all at once, until little is left of them."""
        if not self.rays:
            return
        row, w, x, d, last = (np.concatenate(q) for q in zip(*self.rays))
        w, d = w * self.rho[last], self._turn(x, d, last)
        left, e, step = self.rho[last], self.B - self.A, max(1, 2_000_000 // len(self.A))
        for _ in range(BOUNCES):
            to, far = np.empty(len(w), int), np.empty(len(w))
            for c in range(0, len(w), step):
                q = slice(c, c + step)
                rel0, rel1 = self.A[:, 0] - x[q, 0, None], self.A[:, 1] - x[q, 1, None]
                det = d[q, 0, None] * e[:, 1] - d[q, 1, None] * e[:, 0]
                with np.errstate(divide="ignore", invalid="ignore"):
                    dist = (rel0 * e[:, 1] - rel1 * e[:, 0]) / det
                    along = (rel0 * d[q, 1, None] - rel1 * d[q, 0, None]) / det
                good = (d[q] @ self.nor.T < 0) & (dist > self.tiny) & (along >= -1e-9) & (along <= 1 + 1e-9)
                good[np.arange(len(good)), last[q]] = False
                dist = np.where(good, dist, np.inf)
                to[q] = np.argmin(dist, axis=1)
                far[q] = dist[np.arange(len(dist)), to[q]]
            met = np.isfinite(far)
            np.add.at(out, row[~met], w[~met])
            rho = self.rho[to]
            end = met & (left * rho < LITTLE_RAY) & (rho < 1)
            np.add.at(via, (row[met], to[met]), w[met] / np.where(end, 1 - rho, 1.0)[met])
            go = met & (rho > 0) & ~end
            if not go.any():
                return
            row, last, d, rho = row[go], to[go], d[go], rho[go]
            x = x[go] + far[go, None] * d
            w, left, d = w[go] * rho, left[go] * rho, self._turn(x, d, last)
        raise Trapped


def _join(lo, hi):
    """Merge neighbouring intervals."""
    order = np.argsort(lo)
    lo, hi = lo[order], hi[order]
    new = np.r_[True, lo[1:] > hi[:-1] + 1e-12]
    return lo[new], hi[np.r_[np.flatnonzero(new)[1:] - 1, len(hi) - 1]]
