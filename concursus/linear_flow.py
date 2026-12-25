"""Block preconditioner for laminar flow: velocity components and pressure (Taylor-Hood).

The flow block of the Jacobian is  [[F, Bt], [B, C]]  with the velocity block F, the pressure gradient
Bt, the divergence B and a tiny pressure block C. One application is block triangular:

    p = S^-1 rp,    u = F^-1 (ru - Bt p)

S^-1 is the least-squares commutator:  -G^-1 (B D F D Bt) G^-1  with  G = B D Bt  and D the inverse of
the diagonal of the velocity mass matrix. G is a pressure Laplacian and gets one multigrid cycle. It
needs no extra operators and no choices at boundaries, and it covers Stokes, convection, Brinkman
terms and time stepping, because all of them are in F.

F^-1 is taken one velocity component at a time (the coupling between components is left to the outer
solver): two cycles of Gauss-Seidel over the component with a solve on its vertex unknowns in between.
Where convection dominates inside elements (element Peclet number above 1) Gauss-Seidel and the vertex
solve diverge on the Jacobian itself, because the equations have no streamline stabilisation. There
the cycle runs on the component with streamline diffusion added, which is only a preconditioner: the
solution still belongs to the unchanged equations.

Orphan pressures: a pressure at a corner whose element has every velocity fixed appears in no momentum
equation. Only the tiny stabilising term sets it, so a residual cannot see whether it is right. Each
application sets these pressures exactly from their own equations.

Mass conservation has a residual near zero from the second Newton step on, so its target cannot be a
fraction of where it starts. It is asked for relative to the flows that cancel in it (``relative`` below).
An earlier version asked for rounding level instead and needed an inner solve to get there, which made
it about ten times slower.

The preconditioner is rebuilt for every matrix (``cheap``): it costs about as much as ten iterations, and
one that was built for another velocity stalls.

Measured on a pipe bend at Reynolds number 50: 5 to 40 iterations for each Newton step from 28 000 to
940 000 unknowns. Known limits: the count grows with the Reynolds number on a fixed mesh (43, 97 and 192
at 50, 150 and 300), and a mesh with only two or three elements across a channel has almost no free
vertex unknowns, so the velocity cycles are weak there. The direct solver is the right tool for such
small models, and for small 2D and axisymmetric ones, where the iterations can stall on rounding.
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu

from .linear import in_threads, product, rows, vertices

LU_VERTICES = 60_000        # vertex unknowns of one component up to which their block is factorised

CYCLES = 2                  # velocity cycles per application


class FlowBlock:
    """The preconditioner for a flow block. Raises when the block is not velocity components plus one
    pressure, which counts as a failed solve."""
    relative, restart, cheap = ("p",), 60, True
    label = "least-squares commutator with two-level velocity cycles"

    def __init__(self, system, fields, A):
        self.system, f = system, system.fields
        self.ph = f[fields[0]].physics
        vel = [k for k, i in enumerate(fields) if f[i].group == "velocity"]
        pre = [k for k, i in enumerate(fields) if f[i].group == "p"]
        if len(pre) != 1 or len(vel) != system.mesh.dim or len(vel) + 1 != len(fields):
            raise ValueError("the flow preconditioner needs one velocity component per direction and a pressure")
        sl, vm = rows(system, fields), vertices(system, fields)
        self.comp = [sl[k] for k in vel]                            # rows of each velocity component
        self.u = np.concatenate([np.arange(s.start, s.stop) for s in self.comp])
        self.p = np.arange(sl[pre[0]].start, sl[pre[0]].stop)
        self.vert = [np.flatnonzero(vm[s]) for s in self.comp]      # vertex unknowns inside each component
        self.fi = [fields[k] for k in vel]                          # the components in system.fields
        self.local = [system.free_mask[system.slices[i]] for i in self.fi]
        self.D = 1.0 / np.concatenate([self._scalar("mass")[m][:, m].diagonal() for m in self.local])
        self.B = self.Bt = None
        self.update(A)

    # ---- operators assembled here, on the space of one velocity component
    def _velocity(self):
        import ngsolve as ng
        return ng.CF(tuple(self.system.gf.components[i] for i in self.fi))

    def _scalar(self, what):
        """The mass matrix of one velocity component, or its streamline diffusion: artificial viscosity
        rho |w| h / 2 along the flow, switched on where the element Peclet number is above 1."""
        import ngsolve as ng
        s, ph = self.system, self.ph
        L, mesh = s.model.geometry.unit, s.mesh
        V = s.space.components[self.fi[0]]
        u, v = V.TnT()
        form = ng.BilinearForm(V, check_unused=False)
        for d in ph.domains:
            ctx = s.context("eval", d)
            vol = L ** mesh.dim * ctx.weight()
            dx = ng.dx(definedon=mesh.Materials(d))
            if what == "mass":
                form += vol * u * v * dx
                continue
            w, rho, mu = self._velocity(), s.ease * ph.ev(ctx, "rho"), ph.ev(ctx, "mu")
            h = ng.specialcf.mesh_size * L / 2.0                    # second order elements: half the size
            speed = ng.sqrt(w * w + 1e-60)
            pe = rho * speed * h / (2.0 * mu)
            tau = h / (2.0 * rho * speed) * ng.IfPos(pe - 1.0, 1.0 - 1.0 / pe, 0.0)
            form += vol * tau * rho * rho * (w * ng.grad(u)) * (w * ng.grad(v)) / L ** 2 * dx
        form.Assemble()
        val, col, ptr = form.mat.CSR()
        return sp.csr_matrix((np.array(val), np.array(col), np.array(ptr)), shape=(V.ndof, V.ndof))

    def _peclet(self):
        """The largest element Peclet number rho |w| h / (2 mu) of the current solution."""
        import ngsolve as ng
        s, ph = self.system, self.ph
        if not ph.get("inertia") or not s.ease.Get():
            return 0.0
        gf = ng.GridFunction(ng.L2(s.mesh, order=0))
        for d in ph.domains:
            ctx = s.context("eval", d)
            pe = s.ease * ng.CF(ph.ev(ctx, "rho")) * ng.Norm(self._velocity()) * ng.specialcf.mesh_size \
                * s.model.geometry.unit / (2.0 * ng.CF(ph.ev(ctx, "mu")))
            gf.Set(pe, definedon=s.mesh.Materials(d))
        return float(np.max(gf.vec.FV().NumPy()))

    # ---- set-up
    def update(self, A):
        import pyamg
        self.A, self.times, u, p = A, product(A), self.u, self.p
        Bt, B = A[u][:, p].tocsr(), A[p][:, u].tocsr()
        if self.B is None or not (np.array_equal(B.data, self.B.data) and np.array_equal(Bt.data, self.Bt.data)):
            self.Bt, self.B = Bt, B         # the same in every Newton step, so this is usually done once
            self._pressure(A)
        # velocity components, with streamline diffusion where convection dominates inside elements
        extra = self._scalar("streamline") if self._peclet() >= 1.0 else None

        def build(k):
            s, vert, m = self.comp[k], self.vert[k], self.local[k]
            F = A[s, s].tocsr()
            if extra is not None:
                F = (F + extra[m][:, m]).tocsr()
            F.sort_indices()
            if not len(vert):
                return F, None
            Fvv = F[vert][:, vert]
            if len(vert) <= LU_VERTICES:
                return F, splu(Fvv.tocsc()).solve
            ml = pyamg.smoothed_aggregation_solver(Fvv.tocsr(), symmetry="nonsymmetric", max_coarse=200)
            return F, ml.aspreconditioner(cycle="V").matvec
        self.F, self.coarse = zip(*map(build, range(len(self.comp))))

    def _pressure(self, A):
        """The pressure Laplacian of the commutator, and the pressures that no velocity feels."""
        import pyamg
        p = self.p
        col = np.sqrt(np.asarray(self.Bt.multiply(self.Bt).sum(axis=0)).ravel())
        self.orphan = np.flatnonzero(col <= 1e-10 * col.max())
        G = (self.B @ sp.diags(self.D) @ self.Bt).tocsr()
        if len(self.orphan):
            C = A[p][:, p].tocsr()
            keep = np.ones(len(p))
            keep[self.orphan] = 0.0
            self.Con = (C[self.orphan] @ sp.diags(keep)).tocsr()
            self.Coo = splu(C[self.orphan][:, self.orphan].tocsc())
            G = (G + sp.diags((1.0 - keep) * abs(G).max())).tocsr()     # keeps G regular; they are set afterwards
        self.ginv = pyamg.smoothed_aggregation_solver(G, max_coarse=200).aspreconditioner(cycle="V").matvec

    # ---- one application
    def _component(self, k, b):
        from pyamg.relaxation.relaxation import gauss_seidel
        F, vert, coarse = self.F[k], self.vert[k], self.coarse[k]
        x = np.zeros_like(b)
        for _ in range(CYCLES):
            gauss_seidel(F, x, b, sweep="forward")
            if coarse is not None:
                x[vert] += coarse((b - F @ x)[vert])
            gauss_seidel(F, x, b, sweep="backward")
        return x

    def _schur(self, rp):
        y = np.zeros(self.A.shape[0])
        y[self.u] = self.D * (self.Bt @ self.ginv(rp))
        y = self.times(y)[self.u]                    # the velocity block times a velocity vector
        return -self.ginv(self.B @ (self.D * y))

    def apply(self, r):
        """One block triangular step: pressure from the commutator, then each velocity component."""
        z = np.zeros_like(r)
        rp = r[self.p]
        if len(self.orphan):
            rp = rp.copy()
            rp[self.orphan] = 0.0
        yp = self._schur(rp)
        yp[self.orphan] = 0.0
        ru = r[self.u] - self.Bt @ yp
        parts = np.split(ru, np.cumsum([s.stop - s.start for s in self.comp])[:-1])
        work = in_threads if len(ru) > 20_000 else map
        for s, x in zip(self.comp, work(lambda k: self._component(k, parts[k]), range(len(parts)))):
            z[s] = x
        if len(self.orphan):
            yp[self.orphan] = self.Coo.solve(r[self.p][self.orphan] - self.Con @ yp)
        z[self.p] = yp
        return z
