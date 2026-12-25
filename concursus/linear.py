"""The linear solver behind every Newton step: which one is used, and the iterative one itself.

``direct`` is a sparse factorisation of the whole Jacobian. It is exact and robust, but in 3D its
memory and time grow much faster than the number of unknowns. ``iterative`` is flexible GMRES with a
field-split preconditioner: the unknowns are split into blocks, one per physics, each block gets its
own preconditioner from the registry ``BLOCKS``, and the coupling between blocks is handled by block
Gauss-Seidel. ``auto`` (the default) uses the direct solver except for large 3D models.

Writing a block preconditioner. It is a class with

    __init__(self, system, fields, A)   fields: indices into system.fields of the block's fields
                                        A: the block of the Jacobian (scipy CSR) on its free unknowns,
                                        field after field in the order of ``fields``
    update(self, A)                     the same block with new values: build again
    apply(self, r)                      an approximation of A^-1 r, as a new array
    label                               a few words for the log

``rows(system, fields)`` and ``vertices(system, fields)`` say which rows of A belong to which field
and which of them are vertex unknowns. Register a class with ``register("flow", MyClass)``: the key
is a physics type (heat, flow, solid ...), a field group (velocity, displacement, T ...) or
"default". It may raise an exception when it cannot handle a block; that counts as a failed solve.
"""
from __future__ import annotations

import itertools
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np

from .expr import ExprError

MODES = ("auto", "direct", "iterative")
ENV = "CONCURSUS_LINEAR"        # overrides the model file, e.g. to run the whole test suite iteratively
AUTO_UNKNOWNS = 150_000         # provisional: "auto" goes iterative above this many unknowns in 3D (at 8 GB)
FLOW_UNKNOWNS = 50_000          # the same for models with flow, whose direct solve costs far more per unknown
AUTO_DIRECT = ("beam",)         # physics that "auto" leaves on the direct solver: slower iteratively, as measured so far
NEGLIGIBLE = 1e-8               # a residual this small against the whole load need not be reduced further
ROUGH = 1e-2                    # tolerance of a solve that is only used to compare sizes (Newton's damping test)
RESTART = 30                    # GMRES vectors kept: memory is 2 * RESTART * unknowns * 8 bytes


@dataclass
class Settings:
    linear: str = "auto"
    tol: float = 1e-8           # every field's residual is reduced by this factor in each linear solve
    maxit: int = 300            # GMRES iterations allowed for one solve
    memory: float = 8.0         # GB the linear solver may use: moves the size where "auto" changes over

    @property
    def limit(self):
        """Unknowns up to which the direct solver is used in 3D (its memory grows like size^(4/3))."""
        return int(AUTO_UNKNOWNS * (self.memory / 8.0) ** 0.75)


def settings(spec) -> Settings:
    """The ``solver:`` section of a model file, checked."""
    spec = {} if spec is None else spec
    if not isinstance(spec, dict):
        raise ExprError("solver should be a mapping, for example solver: {linear: iterative}")
    known = Settings.__dataclass_fields__
    extra = set(spec) - set(known)
    if extra:
        raise ExprError(f"solver: unknown setting {', '.join(sorted(extra))} (use {', '.join(known)})")
    s = Settings(str(spec.get("linear", "auto")))
    try:
        s.tol, s.maxit = float(spec.get("tol", s.tol)), int(spec.get("maxit", s.maxit))
        s.memory = float(spec.get("memory", s.memory))
    except (TypeError, ValueError):
        raise ExprError("solver: tol, maxit and memory (in GB) must be plain numbers") from None
    if s.linear not in MODES:
        raise ExprError(f"solver: no linear solver '{s.linear}' (use {', '.join(MODES)})")
    if not 0 < s.tol <= 1e-3 or s.maxit < 1 or s.memory <= 0:
        raise ExprError("solver: tol must be between 0 and 1e-3, maxit at least 1 and memory positive")
    return s


def mode(s: Settings):
    """The mode asked for: the environment variable wins over the model file."""
    m = os.environ.get(ENV, "").strip() or s.linear
    if m not in MODES:
        raise ExprError(f"{ENV}={m} is not a linear solver (use {', '.join(MODES)})")
    return m


def has_pyamg():
    try:
        import pyamg  # noqa: F401
        return True
    except ImportError:
        return False


def choose(s: Settings, dim, unknowns, say=None, share=1.0):
    """'direct' or 'iterative' for a system of this size. ``share`` moves the size where auto changes over."""
    m = mode(s)
    if m == "direct" or (m == "auto" and (dim < 3 or unknowns <= share * s.limit)):
        return "direct"
    if has_pyamg():
        return "iterative"
    if m == "iterative":
        raise ExprError("the iterative solver needs the pyamg package: pip install pyamg")
    if say:
        say(f"  {unknowns} unknowns in 3D would use the iterative solver, but pyamg is not installed "
            "(pip install pyamg): staying with the direct solver")
    return "direct"


# ---- what a block preconditioner may ask about its rows
def rows(system, fields):
    """One slice of the block's rows per field, in the order of ``fields``."""
    out, k = [], 0
    for i in fields:
        n = int(system.free_mask[system.slices[i]].sum())
        out.append(slice(k, k + n))
        k += n
    return out


def vertices(system, fields):
    """True for the rows of a block that are vertex unknowns. Inside each field the basis is
    hierarchical: the vertex functions are the linear elements, edge and higher functions follow."""
    return np.concatenate([system.vertex_mask[system.slices[i]][system.free_mask[system.slices[i]]] for i in fields])


# ---- block preconditioners
class TwoLevel:
    """Algebraic multigrid (PyAMG) on the vertex unknowns, which are the linear elements inside the
    block, with Gauss-Seidel sweeps before and after.
    A block that is close to symmetric (conduction, diffusion, potentials)
    gets smoothed aggregation and sweeps over the whole block.
    A block with a large nonsymmetric part (convection) gets AIR instead, the multigrid made for
    transport, one field after the other, and the sweeps leave the vertex unknowns alone: the rows of
    the higher functions have small diagonals next to their vertex couplings there, and a sweep over
    everything diverges."""
    label = "two-level multigrid"
    skew = 1.0          # a block counts as convection when its nonsymmetric part A - A.T is larger than this times A

    def __init__(self, system, fields, A):
        vert = vertices(system, fields)
        self.v, self.e = np.flatnonzero(vert), np.flatnonzero(~vert)
        self.starts = np.cumsum([vert[sl].sum() for sl in rows(system, fields)])[:-1]     # of the fields inside v
        self.update(A)

    def update(self, A):
        import pyamg
        self.sign = -1.0 if A.diagonal().max() < 0 else 1.0     # a negative definite block is solved as its negative
        A = (A if self.sign > 0 else -A).tocsr()
        A.sort_indices()
        v, e = self.v, self.e
        self.flow = bool(len(v)) and np.linalg.norm((A - A.T).data) > self.skew * np.linalg.norm(A.data)
        self.label = TwoLevel.label + (" for convection" if self.flow else "")
        self.A = self.coarse = None
        if self.flow:
            Avv = A[v][:, v].tocsr()
            parts = [p for p in np.split(np.arange(len(v)), self.starts) if len(p)]
            self.coarse = [(p, Avv[p], pyamg.air_solver(Avv[p][:, p].tocsr(), max_coarse=500).aspreconditioner(cycle="V"))
                           for p in parts]
            self.high = [m.tocsr() for m in (A[e][:, e], A[e][:, v], A[v][:, e])]
            self.high[0].sort_indices()
        else:
            self.A = A
            if len(v):
                self.coarse = pyamg.smoothed_aggregation_solver(A[v][:, v].tocsr(), max_coarse=500).aspreconditioner(cycle="V")

    def apply(self, r):
        from pyamg.relaxation.relaxation import gauss_seidel
        r = self.sign * r
        x = np.zeros_like(r)
        if not self.flow:
            gauss_seidel(self.A, x, r, sweep="forward")
            if self.coarse is not None:
                x[self.v] += self.coarse.matvec((r - self.A @ x)[self.v])
            gauss_seidel(self.A, x, r, sweep="backward")
            return x
        (Aee, Aev, Ave), xe, xv = self.high, np.zeros(len(self.e)), np.zeros(len(self.v))
        if len(xe):
            gauss_seidel(Aee, xe, r[self.e], sweep="symmetric")
        rv = r[self.v] - Ave @ xe
        for k, (p, row, cycle) in enumerate(self.coarse):       # block Gauss-Seidel between the fields
            xv[p] = cycle.matvec(rv[p] - row @ xv if k else rv[p])
        if len(xe):
            gauss_seidel(Aee, xe, r[self.e] - Aev @ xv, sweep="symmetric")
        x[self.v], x[self.e] = xv, xe
        return x


class DirectBlock:
    """STAND-IN, not a scalable method: a direct factorisation of the block (SuperLU). It keeps the
    field split usable for blocks without a preconditioner of their own, such as the saddle-point
    block of a flow, at the memory cost of a direct solve of that block."""
    label = "a direct solve of the block (stand-in)"

    def __init__(self, system, fields, A):
        self.update(A)

    def update(self, A):
        from scipy.sparse.linalg import splu
        self.lu = splu(A.tocsc())

    def apply(self, r):
        return self.lu.solve(r)


def default_block(system, fields, A):
    """The two-level method where the diagonal has one sign and no zeros, else the stand-in."""
    d = A.diagonal()
    return (TwoLevel if d.min() > 0 or d.max() < 0 else DirectBlock)(system, fields, A)


def _later(module, name):
    """A block preconditioner that lives in its own module, imported when first needed."""
    def factory(system, fields, A):
        from importlib import import_module
        return getattr(import_module(module, __package__), name)(system, fields, A)
    return factory


BLOCKS = {"default": default_block, "flow": _later(".linear_flow", "FlowBlock"),
          "solid": _later(".linear_solid", "SolidBlock"),
          # the optical depth of a beam is carried along rays with no diffusion at all: multigrid stalls on it
          "beam": DirectBlock}


def register(key, factory):
    """Use ``factory`` for the blocks of a physics type or field group (or "default")."""
    BLOCKS[key] = factory


def block_factory(system, fields):
    ph = system.fields[fields[0]].physics
    groups = {system.fields[i].group for i in fields}
    keys = [getattr(ph, "type", None)] + (list(groups) if len(groups) == 1 else [])
    return next((BLOCKS[k] for k in keys if k in BLOCKS), BLOCKS["default"])


# ---- several cores
THREADS = min(8, os.cpu_count() or 1)


def in_threads(work, items):
    """[work(i) for i in items] on several cores. It pays where numpy or scipy do the work, since they
    let other threads run meanwhile."""
    if THREADS < 2:
        return [work(i) for i in items]
    global _pool
    if _pool is None:
        _pool = ThreadPoolExecutor(THREADS)
    return list(_pool.map(work, items))


_pool = None


def product(A):
    """The function v -> A @ v, on several cores when the matrix is large. It shares the memory of A."""
    if THREADS < 2 or A.nnz < 2_000_000:
        return lambda v: A @ v
    cut = np.unique(np.searchsorted(A.indptr, np.linspace(0, A.nnz, THREADS + 1)).clip(0, A.shape[0]))
    cut[0], cut[-1] = 0, A.shape[0]
    parts = []
    for a, b in zip(cut[:-1], cut[1:]):
        i, j = A.indptr[a], A.indptr[b]
        parts.append(type(A)((A.data[i:j], A.indices[i:j], A.indptr[a:b + 1] - i), shape=(b - a, A.shape[1])))
    return lambda v: np.concatenate(in_threads(lambda P: P @ v, parts))


# ---- the Krylov method
def fgmres(matvec, prec, b, x, tol, maxit, restart=RESTART):
    """Flexible GMRES for A x = b, started from ``x`` (changed in place). Stops when the residual norm
    is below ``tol``, at ``maxit`` iterations, or when a whole cycle gains less than 10 %.
    Returns the iterations used and the true residual norm."""
    its, n = 0, len(b)
    r = b - matvec(x) if x.any() else b.copy()
    beta = float(np.linalg.norm(r))
    m = min(restart, maxit)
    V, Z = np.empty((m + 1, n)), np.empty((m, n))
    while beta > tol and its < maxit and np.isfinite(beta):
        H, g, cs, sn = np.zeros((m + 1, m)), np.zeros(m + 1), np.zeros(m), np.zeros(m)
        g[0], V[0], k = beta, r / beta, 0
        for j in range(min(m, maxit - its)):
            Z[j] = prec(V[j])
            w = matvec(Z[j])
            for _ in range(2):                          # classical Gram-Schmidt, done twice
                h = V[:j + 1] @ w
                w -= h @ V[:j + 1]
                H[:j + 1, j] += h
            H[j + 1, j] = np.linalg.norm(w)
            for i in range(j):                          # the earlier rotations, then a new one
                H[i, j], H[i + 1, j] = cs[i] * H[i, j] + sn[i] * H[i + 1, j], -sn[i] * H[i, j] + cs[i] * H[i + 1, j]
            d = np.hypot(H[j, j], H[j + 1, j])
            if not np.isfinite(d) or d == 0.0:
                return its, np.inf
            cs[j], sn[j] = H[j, j] / d, H[j + 1, j] / d
            H[j, j], g[j + 1], g[j] = d, -sn[j] * g[j], cs[j] * g[j]
            its, k = its + 1, j + 1
            if abs(g[k]) <= tol or H[k, j] <= 1e-14 * d:
                break
            V[k] = w / H[k, j]
        y = np.linalg.solve(np.triu(H[:k, :k]), g[:k])
        x += y @ Z[:k]
        r = b - matvec(x)
        before, beta = beta, float(np.linalg.norm(r))
        if beta > 0.9 * before:                         # stalled
            break
    return its, beta


class Iterative:
    """The iterative solver for one system: the matrix on the free unknowns, the blocks and their
    preconditioners. ``solve`` returns None when it fails, and the caller decides what happens then."""

    def __init__(self, system, A, opts):
        self.system, self.opts = system, opts
        pos = np.cumsum(system.free_mask) - 1

        def idx(i):
            sl = system.slices[i]
            return pos[sl][system.free_mask[sl]]
        by, groups = {}, {}
        for i, f in enumerate(system.fields):
            if f.name not in system.frozen and len(idx(i)):
                by.setdefault(id(f.physics), []).append(i)
                groups.setdefault(f.group, []).append(idx(i))
        self.blocks = [(fl, np.concatenate([idx(i) for i in fl])) for fl in by.values()]
        self.groups = [np.concatenate(v) for v in groups.values()]
        self.names = list(groups)
        self.prec = self.last = self.reason = None
        self.negligible = False         # after a failed solve: was there anything left worth solving for?
        self.aged, self.stale, self.rate0 = False, False, None
        self.count = dict(solves=0, iterations=0, builds=0, recent=0)
        self.refresh(A)

    # ---- setup
    def release(self):
        """Let go of the matrix, before a new one is made."""
        self.A = self.times = None
        for P in self.prec or ():
            if getattr(P, "cheap", False):
                P.A = P.times = None

    def refresh(self, A, rebuild=False):
        """New matrix values. The block preconditioners are kept for as long as they still work well;
        the coupling between the blocks is always taken from the new matrix."""
        self.A, self.reason, self.times = A, None, product(A)
        try:
            if self.prec is None:
                self._order()
                self.prec = [block_factory(self.system, fl)(self.system, fl, self._block(I)) for fl, I in self.blocks]
                rebuild = False
            else:
                # a block that is cheap to build, compared with a solve, always follows the matrix
                every = rebuild or self.aged
                todo = [every or getattr(P, "cheap", False) for P in self.prec]
                for P, (_, I), now in zip(self.prec, self.blocks, todo):
                    if now:
                        P.update(self._block(I))
                if not all(todo):
                    self.stale = True
                    rebuild = None
            if rebuild is not None:
                self.aged, self.stale, self.rate0 = False, False, None
                self.count["builds"] += 1
            # block Gauss-Seidel: each block sees the result of the blocks before it
            self.C = []
            for k, (_, I) in enumerate(self.blocks):
                J = np.concatenate([b[1] for b in self.blocks[:k]]) if k else None
                C = A[I][:, J].tocsr() if k else None
                self.C.append((C, J) if k and C.count_nonzero() else None)
        except Exception as exc:        # a block that cannot be factorised, for example a singular one
            self.prec, self.reason = None, f"{type(exc).__name__}: {exc}"

    def _block(self, I):
        """The part of the matrix that belongs to one block. A single block is the matrix itself."""
        n = self.A.shape[0]
        if len(I) == n and I[0] == 0 and I[-1] == n - 1 and np.all(np.diff(I) == 1):
            return self.A
        return self.A[I][:, I].tocsr()

    def _order(self):
        """Put the blocks in the order that leaves the least coupling above the diagonal, so that
        one-way couplings (a flow carrying heat, a temperature straining a solid) are exact."""
        nb, A = len(self.blocks), self.A
        if not 1 < nb <= 6:
            return
        size = [np.linalg.norm(A[I][:, I].data) or 1.0 for _, I in self.blocks]
        w = np.zeros((nb, nb))
        for i, j in itertools.permutations(range(nb), 2):
            w[i, j] = np.linalg.norm(A[self.blocks[i][1]][:, self.blocks[j][1]].data) / np.sqrt(size[i] * size[j])
        best = min(itertools.permutations(range(nb)),
                   key=lambda p: sum(w[p[a], p[b]] for a in range(nb) for b in range(a + 1, nb)))
        self.blocks = [self.blocks[i] for i in best]

    def describe(self):
        if self.prec is None:
            return "no preconditioner"
        f = self.system.fields
        return "; ".join(f"{', '.join(f[i].name for i in fl)} by {getattr(P, 'label', type(P).__name__)}"
                         for (fl, _), P in zip(self.blocks, self.prec))

    def _apply(self, r):
        x = np.zeros_like(r)
        for (_, I), P, C in zip(self.blocks, self.prec, self.C):
            x[I] = P.apply(r[I] - C[0] @ x[C[1]] if C else r[I])
        return x

    # ---- solve
    def solve(self, r, rough=False, floor=None, tol=None):
        """A x = r on the free unknowns. Every field group's residual is brought below the largest of:
        ``tol`` times its starting size, its ``floor`` (what Newton regards as rounding), and the
        rounding level of its own equations. A ``rough`` solve uses 1e-2 for tol.
        Returns x, or None with the reason in ``self.reason``."""
        if self.prec is None:
            return None
        tol = ROUGH if rough else tol or self.opts.tol
        floor = floor or {}
        if not r.any():
            return np.zeros_like(r)
        try:
            # start from what Newton's damping test already solved for this residual, else from one
            # application of the preconditioner
            if self.last is not None and np.array_equal(self.last[0], r):
                x = self.last[1].copy()
            else:
                x = self._apply(r)
            # Rounding level of each equation: 1e-13 of the terms that cancel in it. It is what stops the
            # solve for a group whose residual starts at zero, such as mass conservation in a flow.
            absA = type(self.A)((np.abs(self.A.data), self.A.indices, self.A.indptr), shape=self.A.shape)
            state = np.abs(self.system.x[self.system.free_mask])
            rn = [float(np.linalg.norm(r[I])) for I in self.groups]
            self.negligible = False
            relative = {g for P in self.prec for g in getattr(P, "relative", ())}
            restart = max([RESTART] + [getattr(P, "restart", 0) for P in self.prec])

            guess = x.copy()

            def targets():
                terms = absA @ (np.abs(x) + state)
                own = absA @ np.abs(x if x.any() else guess)
                return [max(tol * v, floor.get(g, 0.0), (2e-12 if g in relative else 1e-13) * float(np.linalg.norm(terms[I])),
                            tol * float(np.linalg.norm(own[I])) if g in relative else 0.0)
                        for g, I, v in zip(self.names, self.groups, rn)]

            def left():
                d = r - self.times(x)
                return [float(np.linalg.norm(d[I])) for I in self.groups]
            if any(n and not v <= max(n, t) for v, n, t in zip(left(), rn, targets())):
                x[:] = 0.0                              # a starting guess worse than none
            its, start = 0, None
            for _ in range(8):
                # Rows are scaled per group, so that fields with different units are all solved equally well.
                scale = np.empty_like(r)
                for I, v in zip(self.groups, targets()):
                    scale[I] = v / tol or 1.0
                b = r / scale

                def krylov(maxit):
                    return fgmres(lambda v: self.times(v) / scale, lambda v: self._apply(v * scale), b, x, tol, maxit, restart)
                start = start or float(np.linalg.norm(b - self.times(x) / scale))
                more, res = krylov(restart if self.stale else self.opts.maxit)
                its += more
                if res > tol and self.stale and np.isfinite(res):
                    # preconditioners built for an earlier matrix were not good enough: build them for this one
                    self.refresh(self.A, rebuild=True)
                    if self.prec is None:
                        return None
                    more, res = krylov(self.opts.maxit)
                    its += more
                # the rounding levels came from the starting guess: they must also hold for the answer
                if res > tol or all(v <= 1.001 * t for v, t in zip(left(), targets())):
                    break
            else:
                res = np.inf
        except Exception as exc:
            self.reason = f"{type(exc).__name__}: {exc}"
            return None
        self.count["solves"] += 1
        self.count["iterations"] += its
        self.count["recent"] += its
        if not (res <= tol and np.all(np.isfinite(x))):
            flows = absA @ state
            self.negligible = all(v <= max(NEGLIGIBLE / 1e-12 * floor.get(g, 0.0),
                                           NEGLIGIBLE * float(np.linalg.norm(flows[I])) if g in relative else 0.0)
                                  for g, I, v in zip(self.names, self.groups, rn))
            self.reason = f"{its} iterations left {res:.1e} of the residual, {tol:g} was asked"
            return None
        if not rough and its:
            # iterations per digit gained: when it has doubled, the next matrix gets new preconditioners
            rate = its / max(np.log10(max(start, tol) / max(res, 0.1 * tol)), 1.0)
            self.rate0 = self.rate0 or rate
            self.aged = self.aged or rate > 2 * self.rate0 + 2
        self.last = (r.copy(), x.copy())
        return x
