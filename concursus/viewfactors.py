"""View factors between straight pieces of surface in the plane (infinitely long in the third direction).

From a point, the view factor to a piece that spans the angles a to b from the normal is (sin b - sin a)/2.
That is exact, so the only error is the average over the points of the emitting piece. Pieces that hide
others are found by sweeping over the angles: between two neighbouring ends the nearest piece is seen.
Two pieces in full view of each other get Hottel's crossed strings instead, which has no error at all.

Nothing here knows about meshes, temperatures or solvers.
"""
from __future__ import annotations

import numpy as np

GAUSS_POINTS = 4


def exchange_areas(P, normals, seen, mirrors=()):
    """``P`` (M, 2, 2) holds the end points of the pieces, ``normals`` (M, 2) the side they radiate to, ``seen``
    (M,) which of them take part. The others only hide what is behind them. ``mirrors`` lists symmetry lines as
    (axis, position): everything is then repeated on their other side.

    Returns three arrays, all length times view factor: S (N, N) among the N pieces that take part, symmetric;
    the view (N,) that ends on a piece that does not take part; and the view (N,) that meets nothing."""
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
    A, B, nor = np.concatenate(A), np.concatenate(B), np.concatenate(nor)
    length = np.linalg.norm(P[:, 1] - P[:, 0], axis=1)
    size = np.ptp(np.concatenate([A, B]), axis=0).max()
    gp, gw = np.polynomial.legendre.leggauss(GAUSS_POINTS)
    gp, gw = 0.5 * (gp + 1), 0.5 * gw
    F, full = np.zeros((N, len(A))), np.ones((N, len(A)), bool)
    for row, i in enumerate(who):
        for s, w in zip(gp, gw):
            x = P[i, 0] + s * (P[i, 1] - P[i, 0])
            j, part, whole = _view(x, normals[i], A, B, nor, 1e-10 * size)
            F[row, j] += w * part
            here = np.zeros(len(A), bool)
            here[j] = whole
            full[row] &= here
    F = F.reshape(N, copies, M)
    full = full.reshape(N, copies, M)[:, :, who]
    A, B = A.reshape(copies, M, 2)[:, who], B.reshape(copies, M, 2)[:, who]
    S = length[who, None, None] * F[:, :, who]
    lost = length[who] * F[:, :, ~seen].sum(axis=(1, 2))
    opening = length[who] * np.maximum(1.0 - F.sum(axis=(1, 2)), 0.0)
    # A copy sees the original just as the original sees the copy, so the same index pair swapped is the way back
    both = full & full.transpose(2, 1, 0)
    a, c, b = np.nonzero(both)
    p1, p2, q1, q2 = P[who[a], 0], P[who[a], 1], A[c, b], B[c, b]
    d = lambda u, v: np.linalg.norm(u - v, axis=1)
    S[a, c, b] = 0.5 * np.abs(d(p1, q1) + d(p2, q2) - d(p1, q2) - d(p2, q1))
    S = S.sum(axis=1)
    return 0.5 * (S + S.T), lost, opening


def _view(x, n, A, B, nor, tiny):
    """What a point ``x`` on a surface with normal ``n`` sees: indices, view factor to each, and whether each one
    is seen whole."""
    t = np.array([-n[1], n[0]])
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
        return j, 0.5 * (hi - lo), ~cut         # nothing hides anything
    if not len(j):
        return j, lo, cut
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
    return j, 0.5 * part, ~cut & (part > (hi - lo) * (1 - 1e-9))
