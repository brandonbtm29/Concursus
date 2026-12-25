"""Block preconditioner for solid mechanics: the displacement components in 3D and in the plane.

One application is a two-level cycle on the block of all displacement components together:

    a forward Gauss-Seidel sweep over the block,
    one multigrid cycle (PyAMG, smoothed aggregation) on the vertex unknowns,
    a backward Gauss-Seidel sweep over the block.

The vertex unknowns are the linear elements inside the block. The multigrid takes them node by node,
the components of a node as one small block, and is given the rigid body modes of the part (three
translations and three rotations in 3D, two and one in the plane) from the vertex positions. Its coarse
levels can then rotate a piece of the part without straining it, which is what bending needs. A
multigrid per component cannot: on a slender cantilever with 272 000 unknowns it took 212 iterations
where this method takes 27.

A node can have some components fixed and others free (roller, symmetry plane). It keeps its whole
small block: the fixed components are decoupled and their rigid body modes are zero. Nodes without any
free component (clamped faces, domains without the solid) are left out.

Measured with conjugate gradients in the study: 23 to 27 iterations to 1e-8 at order 2 from 12 000 to
1.5 million unknowns, for a cube and for cantilevers 5, 20 and 50 times longer than thick, and about 43
at order 3. Known limits: a Poisson ratio close to 0.5 (79 iterations at 0.49, 245 at 0.499), and thin
plates meshed with one flat element through the thickness, where the linear elements are a poor
model of bending whatever solves them (the direct solver is the right tool there). Axisymmetric and 1D
models get the general two-level method.
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp

from .linear import default_block, vertices

MAX_COARSE = 100            # unknowns on the coarsest multigrid level, which is solved exactly


def SolidBlock(system, fields, A):
    """The preconditioner for the displacement block of one solid. The general method is used for
    axisymmetric and 1D models and for a block whose diagonal has both signs or zeros."""
    d = A.diagonal()
    if system.model.axisymmetric or system.mesh.dim < 2 or len(fields) != system.mesh.dim \
            or not (d.min() > 0 or d.max() < 0):
        return default_block(system, fields, A)
    return _Solid(system, fields, A)


def rigid_body_modes(X):
    """Translations and rotations of the nodes at X (n by dim), node after node: n * dim rows, 3 or 6 columns."""
    n, dim = X.shape
    X = X - X.mean(axis=0)
    X = X / (np.abs(X).max() or 1.0)                # translations and rotations of similar size
    B = np.zeros((n, dim, 3 if dim == 2 else 6))
    for c in range(dim):
        B[:, c, c] = 1.0
    for k, (i, j) in enumerate(((0, 1), (1, 2), (2, 0))[:1 if dim == 2 else 3]):
        B[:, i, dim + k], B[:, j, dim + k] = -X[:, j], X[:, i]
    return B.reshape(n * dim, -1)


class _Solid:
    label = "two-level multigrid with rigid body modes"

    def __init__(self, system, fields, A):
        dim, nv, free = len(fields), system.mesh.nv, system.free_mask
        # Unknown k of a field belongs to mesh vertex k (k below the number of vertices). A node is a
        # vertex with at least one free component; component c of node m is coarse unknown dim * m + c.
        has = np.array([free[system.slices[i]][:nv] for i in fields])
        node = has.any(axis=0)
        number = np.cumsum(node) - 1
        self.v = np.flatnonzero(vertices(system, fields))           # rows of the block that are vertex unknowns
        self.c = np.concatenate([dim * number[np.flatnonzero(h)] + c for c, h in enumerate(has)])   # and where they go
        if len(self.c) != len(self.v):
            raise ValueError("unexpected numbering of the vertex unknowns")
        self.dim, self.n = dim, dim * int(node.sum())
        held = np.ones(self.n, bool)
        held[self.c] = False
        self.held = np.flatnonzero(held)                            # fixed components of nodes that are partly free
        X = np.array([v.point for v in system.mesh.vertices], float)
        self.B = rigid_body_modes(X[node][:, :dim])
        self.B[self.held] = 0.0
        self.update(A)

    def update(self, A):
        import pyamg
        d = A.diagonal()
        if not (d.min() > 0 or d.max() < 0):
            raise ValueError("the diagonal of the solid block has both signs or zeros")
        self.sign = 1.0 if d[0] > 0 else -1.0                       # a negative definite block: solve its negative
        self.A = (A if self.sign > 0 else -A).tocsr()
        self.A.sort_indices()
        self.smooth = len(self.v) < self.A.shape[0]                 # order 1: the multigrid already sees every unknown
        # the vertex block node by node, with a decoupled diagonal entry for each fixed component
        V = self.A[self.v][:, self.v].tocoo()
        fill = np.full(len(self.held), np.median(V.diagonal()))
        Ac = sp.coo_matrix((np.concatenate([V.data, fill]), (np.concatenate([self.c[V.row], self.held]),
                                                              np.concatenate([self.c[V.col], self.held]))),
                           shape=(self.n, self.n)).tobsr(blocksize=(self.dim, self.dim))
        sweep = ("block_gauss_seidel", {"sweep": "symmetric"})
        self.coarse = pyamg.smoothed_aggregation_solver(
            Ac, B=self.B, strength=("symmetric", {"theta": 0.0}), max_coarse=MAX_COARSE, keep=False,
            smooth=("energy", {"krylov": "cg", "maxiter": 2, "degree": 1, "weighting": "local"}),
            presmoother=sweep, postsmoother=sweep).aspreconditioner(cycle="V")

    def apply(self, r):
        from pyamg.relaxation.relaxation import gauss_seidel
        r = self.sign * r
        x, rc = np.zeros_like(r), np.zeros(self.n)
        if self.smooth:
            gauss_seidel(self.A, x, r, sweep="forward")
        rc[self.c] = (r - self.A @ x)[self.v] if self.smooth else r[self.v]
        x[self.v] += self.coarse.matvec(rc)[self.c]
        if self.smooth:
            gauss_seidel(self.A, x, r, sweep="backward")
        return x
