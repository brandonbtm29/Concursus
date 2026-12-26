"""Radiation between surfaces, on top of the NGSolve backend.

Every radiating boundary element K holds one value G_K of the irradiation. The emitted power e(T) and the
emissivity a(T) are averaged over each element, and all G follow from the temperatures at once:

    (I - F (1 - a - r)) G = F e + c,    c what comes from the surroundings.

r is the share a surface reflects like a mirror. F then also counts what is seen by way of the mirrors, so it depends
on r, which has to be a fixed number.

So G is no unknown of the finite element system. The boundary term a (sigma T^4 - G) is assembled like any other,
with G as a given function. Its Jacobian A misses how G follows T. That part is C H D: D (elements x unknowns) is
how the net radiated power of each element changes with the solution, H = (I - F (1 - a - r))^-1 F, and C is how G
enters the heat equation. A Newton step solves (A + C H D) x = r with one factorisation of A and a small
iteration on y = D x, whose size is the number of radiating elements.
"""
from __future__ import annotations

import ngsolve as ng
import numpy as np
import scipy.linalg as sl
import scipy.sparse as sp

from ..expr import ExprError
from ..physics.base import Context, is_zero
from ..viewfactors import Trapped, exchange_areas

# One rule for every term on a radiating boundary, so that what leaves one surface is what the others receive
RULE = {ng.SEGM: ng.IntegrationRule(ng.SEGM, 9)}
CLOSED = 1e-3               # largest part of an element's view that may be missing in a cavity called closed


class Exchange:
    def __init__(self, system, ph):
        self.s, self.ph, self.mesh = system, ph, system.mesh
        self.space = ng.SurfaceL2(self.mesh, order=0)
        self.G = ng.GridFunction(self.space)
        self.dofs, self.area, self.F, self.opening, self.specular = self._geometry()
        self.key, self.fixed = None, None

    # ---- geometry, once per mesh
    def _geometry(self):
        m, ph = self.s.model, self.ph
        mirrors = tuple(ph.mirrors())
        kept = m.__dict__.setdefault("_exchange", {})
        rho = {b: ph.specular(b) for b in ph.conditions}
        key = (tuple(rho.items()), tuple(ph.domains), mirrors, ph.closed)
        if key in kept:
            return kept[key]
        P, normals, seen, dofs, names = [], [], [], [], []
        for b in m.geometry.boundaries():
            facts, listed = m._boundary_facts(b), b in ph.conditions
            for el, pts, sides in zip(self.mesh.Boundaries(b).Elements(), facts["points"], facts["normals"]):
                near = [n for d, n in sides if d in ph.domains]
                if listed and len(near) != 1:
                    raise ExprError(f"{ph.label}: '{b}' has material of {', '.join(ph.domains)} on both sides, so nothing "
                                    "can be seen from it. List only the opaque bodies under domains, and leave out the "
                                    "space the radiation crosses.")
                if len(near) == 1:
                    P.append(pts), normals.append(near[0]), seen.append(listed), names.append(b)
                    dofs.append(self.space.GetDofNrs(el)[0])
        P, normals, seen = np.array(P), np.array(normals), np.array(seen)
        every, names = names, np.array(names)[seen]
        lines = [(i, at / m.geometry.unit) for i, at in mirrors]
        for i, at in lines:
            lo, hi = P[..., i].min(), P[..., i].max()
            if lo < at - 1e-6 * (hi - lo) and hi > at + 1e-6 * (hi - lo):
                raise ExprError(f"{ph.label}: the model reaches across its own mirror plane at {'xy'[i]} = "
                                f"{at * m.geometry.unit:g} m. Model one side only.")
        spec = np.array([rho.get(b, 0.0) for b in every])
        bend = self._bend(every, P, normals) if spec.any() else None
        try:
            S, lost, opening = exchange_areas(P, normals, seen, lines, spec, bend)
        except Trapped:
            raise ExprError(f"{ph.label}: radiation runs to and fro between perfect mirrors without end. Give them a mirror "
                            "reflectivity a little below 1.") from None
        spec = spec[seen]
        dofs = np.array(dofs)[seen]
        chord = np.linalg.norm(P[seen, 1] - P[seen, 0], axis=1)
        one = ng.LinearForm(self.space)
        one += self.space.TestFunction() * ng.ds(definedon=self.mesh.Boundaries("|".join(ph.conditions)), intrules=RULE)
        area = one.Assemble().vec.FV().NumPy()[dofs].copy()
        # the pieces are chords; a curved element is a little longer
        r = np.sqrt(area / chord)
        S, away = S * r * r[:, None], (lost + opening) * r * r
        if ph.closed:
            worst = int(np.argmax(away / area))
            if away[worst] > CLOSED * area[worst]:
                what = "surfaces that are not listed" if lost[worst] > opening[worst] else "an opening"
                raise ExprError(f"{ph.label}: the cavity is not closed. Part of '{names[worst]}' sees {what} "
                                f"({100 * away[worst] / area[worst]:.2g} % of its view). List every surface, or give "
                                "T_amb, the temperature of the surroundings.")
            away = np.zeros(len(area))
        # Every row should add up to what is not lost to the outside. Curvature and shadow edges leave it off by a
        # little: scale rows and columns alike, and leave the last remainder on the element itself.
        goal, d = np.maximum(area - away, 0.0), np.ones(len(S))
        kept_back = 1.0 - spec                  # what a mirror passes on is already counted where it ends up
        for _ in range(100):
            row = d * (S @ (d * kept_back))
            d = d * np.sqrt(np.divide(goal, row, out=np.ones(len(d)), where=row > 0.01 * area))
        S = S * d * d[:, None]
        rest = area - S @ kept_back - away
        S[np.diag_indices(len(S))] += np.divide(rest, kept_back, out=np.zeros(len(S)), where=kept_back > 0)
        kept[key] = dofs, area, S / area[:, None], away / area, spec
        return kept[key]

    def _bend(self, names, P, normals):
        """The true normals at both ends of every piece: a curved piece turns between them."""
        out = np.repeat(normals[:, None], 2, axis=1)
        at = 0
        for b in dict.fromkeys(names):
            for el, pts in zip(self.mesh.Boundaries(b).Elements(), self.s.model._boundary_facts(b)["points"]):
                if at < len(P) and names[at] == b and np.array_equal(P[at], pts):
                    trafo = self.mesh.GetTrafo(el)
                    for s in (0.0, 1.0):
                        q = trafo(s, 0, 0)
                        t, x = np.array(q.jacobi).reshape(-1), np.array(q.point)[:2]
                        n = np.array([t[1], -t[0]]) / np.linalg.norm(t)
                        end = int(np.argmin(np.linalg.norm(pts - x, axis=1)))
                        out[at, end] = n if n @ normals[at] > 0 else -n
                    at += 1
        return out

    # ---- the irradiation that belongs to the current temperatures
    def _sides(self):
        """(boundary, domain, mask, conditions) of every radiating surface."""
        for b, items in self.ph.conditions.items():
            for d in self.s.model.sides(b, self.ph.domains):
                yield b, d, self.s._side(b, d)[1], items

    def _means(self, fn):
        """Average of fn(ctx, bc) over every radiating element. A plain array when it cannot change."""
        w, form, plain, used = self.space.TestFunction(), ng.LinearForm(self.space), np.zeros(self.space.ndof), False
        for b, d, mask, items in self._sides():
            ctx = self.s.raw_context("eval", d, b)
            for bc in items:
                v = fn(ctx, bc)
                if is_zero(v):
                    continue
                v = v if mask is None else v * mask
                form += v * w * ng.ds(definedon=self.mesh.Boundaries(b), intrules=RULE)
                used = True
        if used:
            plain = form.Assemble().vec.FV().NumPy().copy()
        return plain[self.dofs] / self.area

    def _constant(self, fn):
        """True when fn(ctx, bc) is a plain number on every surface."""
        return all(isinstance(fn(self.s.raw_context("eval", d, b), bc), float)
                   for b, d, _, items in self._sides() for bc in items)

    def update(self):
        """Bring G up to date with the solution. Does nothing when neither the solution nor the time moved."""
        x, t = self.s.x, self.s.t.Get()
        if self.key is not None and self.key[0] == t and np.array_equal(self.key[1], x):
            return
        self.key = (t, x.copy())
        ph = self.ph
        if self.fixed is None:
            self.fixed = {k: self._means(fn) if self._constant(fn) else None for k, fn in self._parts().items()}
            self.lu = None
        now = {k: self._means(fn) if self.fixed[k] is None else self.fixed[k] for k, fn in self._parts().items()}
        a = now["emissivity"]
        if self.lu is None or self.fixed["emissivity"] is None:
            even = 1.0 - a - self.specular
            if even.min() < -1e-9:
                raise ExprError(f"{ph.label}: emissivity and mirror reflectivity add up to {1 - even.min():.3g} somewhere, "
                                "more than 1")
            M = np.eye(len(a)) - self.F * even
            if ph.closed and np.all(a < 1e-12):
                raise ExprError(f"{ph.label}: every surface reflects everything, so nothing sets the radiation")
            self.lu = sl.lu_factor(M)
        G = sl.lu_solve(self.lu, self.F @ now["emitted"] + self.opening * now["surroundings"])
        self.G.vec.FV().NumPy()[self.dofs] = G

    def _parts(self):
        ph = self.ph
        return {"emissivity": ph.emissivity, "emitted": ph.emitted, "surroundings": lambda ctx, bc: ph.surroundings(ctx)}

    # ---- its share of the Jacobian
    def tangent(self):
        """C (unknowns x elements) and H D (elements x unknowns, applied as a function)."""
        s = self.s
        if "T" in s.frozen or "T" not in s.index:
            return None
        if not hasattr(self, "pair"):
            self._pair()
        nd = s.space.ndof
        v = self.at.vec.FV().NumPy()
        v[:nd] = s.x
        v[nd:] = self.G.vec.FV().NumPy()
        self.pair.AssembleLinearization(self.at.vec)
        val, col, ptr = self.pair.mat.CSR()
        A = sp.csr_matrix((np.asarray(val), np.asarray(col), np.asarray(ptr)), shape=(nd + self.space.ndof,) * 2)
        return A[:nd][:, nd + self.dofs].tocsr(), A[nd + self.dofs][:, :nd].tocsr(), self.lu

    def _pair(self):
        """The radiating term with G as an unknown beside the fields, tested both ways: once as in the heat
        equation and once per element."""
        s, m, ph = self.s, self.s.model, self.ph
        space = ng.FESpace([*s.space.components, self.space])
        trial, test = space.TnT()
        P = _With(s, trial, test, {id(ph): trial[-1]})
        self.pair, self.at = ng.BilinearForm(space, check_unused=False), ng.GridFunction(space)
        for b, d, mask, items in self._sides():
            ctx = Context(m, s.provider(P, b, s._side(b, d)[0]), d, b)
            heat = m.geometry.unit ** (m.dim - 1) * ctx.weight() * ctx.test("T")
            for bc in items:
                q = ph.net(ctx, bc)
                if not is_zero(q):
                    q = q if mask is None else mask * q
                    self.pair += (q * (heat + test[-1])).Compile() * ng.ds(definedon=self.mesh.Boundaries(b), intrules=RULE)

    def respond(self, y, lu):
        """H y: how G changes when the net radiated power of each element changes by y."""
        return sl.lu_solve(lu, self.F @ (y / self.area))


class _With:
    """A system whose trial and test functions come from a larger space."""

    def __init__(self, system, trial, test, incident):
        self._system, self.trial, self.testf, self.incident = system, trial, test, incident
        self.needs_skeleton = False

    def __getattr__(self, name):
        return getattr(self._system, name)


def coupled(solve, r, parts, rough):
    """Solve (A + sum C H D) x = r. ``solve`` applies A^-1, ``parts`` lists (exchange, (C, D, lu))."""
    C = sp.hstack([p[0] for _, p in parts]).tocsr()
    D = sp.vstack([p[1] for _, p in parts]).tocsr()
    ends = np.cumsum([0] + [p[1].shape[0] for _, p in parts])

    def G(y):
        return np.concatenate([ex.respond(y[a:b], p[2]) for (ex, p), a, b in zip(parts, ends, ends[1:])])

    x0 = solve(r).copy()
    b = D @ x0
    size = np.linalg.norm(b)
    if not size or not np.isfinite(size):
        return x0
    # GMRES on y + D A^-1 C H y = b, without restarts: a few dozen steps whatever the size of the model
    V, H, tol = [b / size], np.zeros((201, 200)), 1e-3 if rough else 1e-11
    for k in range(200):
        w = V[k] + D @ solve(C @ G(V[k]))
        for _ in range(2):
            for i, v in enumerate(V):
                h = v @ w
                H[i, k] += h
                w = w - h * v
        H[k + 1, k] = np.linalg.norm(w)
        e = np.zeros(k + 2)
        e[0] = size
        c, *_ = np.linalg.lstsq(H[: k + 2, : k + 1], e, rcond=None)
        left = np.linalg.norm(H[: k + 2, : k + 1] @ c - e)
        if left <= tol * size or H[k + 1, k] <= 1e-14 * size:
            break
        V.append(w / H[k + 1, k])
    y = np.array(V[: len(c)]).T @ c
    return x0 - solve(C @ G(y))
