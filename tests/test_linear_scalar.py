"""The generic block preconditioner on blocks that are not symmetric: convection, and two fields in one block."""
import numpy as np
import pytest
import scipy.sparse as sp

from concursus import Model, linear, solve
from concursus.solver import Log

pytest.importorskip("pyamg")


def pipe(**solver):
    """Heat carried along a pipe by a developed flow (the Graetz problem): per element the flow carries
    about 20 times more than conduction."""
    return {"geometry": {"template": "cylinder_axi", "params": {"R": 0.005, "L": 0.1}}, "mesh": {"h": 0.001},
            "parameters": {"U": 0.004, "R0": 0.005}, "materials": {"domain": {"k": 0.6, "rho": 1000, "cp": 4180}},
            "T_ref": 300, "solver": solver,
            "physics": [{"type": "heat", "velocity": ["0", "2*U*(1-(r/R0)^2)"], "boundaries": {
                "inlet": {"type": "temperature", "T": 300}, "wall": {"type": "temperature", "T": 350}}}]}


def run(spec):
    log = Log()
    return solve(Model(spec), log=log), "\n".join(log.lines)


def test_convection_needs_no_fallback():
    a, _ = run(pipe(linear="direct"))
    b, text = run(pipe(linear="iterative"))
    assert "two-level multigrid for convection" in text and "direct solver instead" not in text
    assert np.linalg.norm(a.system.x - b.system.x) <= 1e-6 * np.linalg.norm(a.system.x)


def test_conduction_keeps_the_symmetric_method():
    spec = pipe(linear="iterative")
    del spec["physics"][0]["velocity"]
    text = run(spec)[1]
    assert "two-level multigrid" in text and "for convection" not in text and "direct solver instead" not in text


class Fields:
    """What a block asks of a system: two fields of n unknowns, all of them free and at vertices."""

    def __init__(self, n):
        self.slices = [slice(0, n), slice(n, 2 * n)]
        self.free_mask = self.vertex_mask = np.ones(2 * n, bool)


def transport(n, speed, storage):
    """Convection on a line of n points, differences biased upstream, with storage."""
    return sp.diags([-1.2 * speed, speed + storage, 0.2 * speed], [-1, 0, 1], (n, n)).tocsr()


def test_two_fields_with_convection():
    """A carried field and a field without diffusion that follows it by a local rate law, as in a packed
    bed. The second field holds as much as the first: with 100 times more the method fails today."""
    n, eye = 600, sp.identity(600)
    A = sp.bmat([[transport(n, 1.0, 0.1), 0.2 * eye], [-0.3 * eye, 0.6 * eye]]).tocsr()
    P = linear.TwoLevel(Fields(n), [0, 1], A)
    assert P.flow and "convection" in P.label
    r = np.random.default_rng(0).standard_normal(2 * n)
    x = np.zeros_like(r)
    its, res = linear.fgmres(lambda v: A @ v, P.apply, r / np.linalg.norm(r), x, 1e-8, 60)
    assert res <= 1e-8 and its <= 25
    P.update(sp.bmat([[transport(n, 1e-3, 1.0), 0.2 * eye], [0.2 * eye, 0.6 * eye]]).tocsr())      # now close to symmetric
    assert not P.flow and "convection" not in P.label
    assert np.linalg.norm(A @ P.apply(r)) > 0
