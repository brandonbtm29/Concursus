"""The solid block of the iterative solver: against the direct solver in 3D and in the plane, with rollers
and symmetry planes, with a solid on part of the mesh, and the rigid body modes themselves."""
import numpy as np
import pytest

from concursus import Model, solve
from concursus.linear_solid import rigid_body_modes
from concursus.solver import Log

pytest.importorskip("pyamg")
ALU = {"E": 70e9, "nu": 0.3}


def box(boundaries, order=2, **solid):
    return {"geometry": {"template": "box", "params": {"Lx": 0.1, "Ly": 0.02, "Lz": 0.02}}, "mesh": {"h": 0.006},
            "order": order, "materials": {"domain": ALU},
            "physics": [{"type": "solid", "boundaries": boundaries, **solid}]}


def cantilever_3d(order=2):
    return box({"left": {"type": "fixed"}, "right": {"type": "traction", "f": ["0", "0", "-1e6"]}}, order)


def cantilever_2d():
    return {"geometry": {"template": "rectangle", "params": {"W": 0.2, "H": 0.01}}, "mesh": {"h": 0.004}, "order": 2,
            "materials": {"domain": ALU},
            "physics": [{"type": "solid", "plane": "stress", "boundaries": {
                "left": {"type": "fixed"}, "right": {"type": "traction", "f": ["0", "-1e4"]}}}]}


def run(spec, linear):
    log = Log()
    return solve(Model({**spec, "solver": {"linear": linear}}), log=log), "\n".join(log.lines)


def same(spec, tol=1e-6, label="rigid body modes"):
    """The iterative run used the solid block, never fell back, and every component agrees with the direct run."""
    a, _ = run(spec, "direct")
    b, log = run(spec, "iterative")
    assert label in log and b.system.fallbacks == 0 and "direct solver instead" not in log
    u = [(f.name, sl) for f, sl in zip(a.system.fields, a.system.slices) if f.group == "displacement"]
    size = max(np.abs(a.system.x[sl]).max() for _, sl in u)         # a component may be zero: use the largest one
    for name, sl in u:
        assert np.abs(a.system.x[sl] - b.system.x[sl]).max() <= tol * size, name
    return b


def test_cantilever_3d_agrees_with_direct():
    b = same(cantilever_3d())
    assert b.system.inv.count["iterations"] <= 40       # about 25 in the study; the general method needs far more


def test_cantilever_3d_linear_elements():
    same(cantilever_3d(order=1))


def test_cantilever_2d_agrees_with_direct():
    same(cantilever_2d())


def test_rollers_3d():
    """Three symmetry planes: nodes with one, two or three components fixed, and none fully clamped by one condition."""
    same(box({"left": {"type": "roller"}, "front": {"type": "roller"}, "bottom": {"type": "roller"},
              "right": {"type": "traction", "f": ["1e6", "0", "-2e5"]}}, force=["0", "1e7", "-2e7"]))


def test_symmetry_planes_2d():
    """A quarter of a plate with a hole, held by its two symmetry lines only."""
    same({"geometry": {"template": "plate_hole", "params": {"W": 0.05, "H": 0.05, "R": 0.01}}, "mesh": {"h": 0.005},
          "order": 2, "materials": {"domain": ALU},
          "physics": [{"type": "solid", "plane": "stress", "boundaries": {
              "sym_x": {"type": "roller"}, "sym_y": {"type": "roller"}, "right": {"type": "traction", "f": ["1e6", "0"]}}}]})


def test_solid_on_part_of_the_mesh():
    """Heat in both layers, the solid only in the top one: vertices of the bottom layer have no displacement."""
    same({"geometry": {"template": "bilayer_beam", "params": {"L": 0.05, "h1": 0.002, "h2": 0.004}}, "mesh": {"h": 0.001},
          "order": 2, "materials": {"bottom_layer": "copper", "top_layer": "aluminum"},
          "physics": [{"type": "heat", "boundaries": {"left": {"type": "temperature", "T": 293.15},
                                                      "right": {"type": "temperature", "T": 353.15}}},
                      {"type": "solid", "domains": ["top_layer"], "alpha": "mat.alpha",
                       "boundaries": {"left": {"type": "fixed"}}}]})


def test_axisymmetric_uses_the_general_method():
    spec = {"geometry": {"template": "hollow_cylinder", "params": {"Ri": 0.05, "Ro": 0.1, "H": 0.02}}, "mesh": {"h": 0.005},
            "materials": {"domain": ALU},
            "physics": [{"type": "solid", "boundaries": {"inner": {"type": "pressure", "p": 1e6},
                                                         "bottom": {"type": "roller"}, "top": {"type": "roller"}}}]}
    _, log = run(spec, "iterative")
    assert "two-level multigrid" in log and "rigid body" not in log


@pytest.mark.parametrize("dim", [2, 3])
def test_rigid_body_modes_do_not_strain(dim):
    """Every mode keeps the distance between any two nodes, to first order: (u_a - u_b) . (x_a - x_b) = 0."""
    X = np.random.default_rng(0).random((7, dim)) * [3.0, 1.0, 0.2][:dim]
    B = rigid_body_modes(X).reshape(7, dim, -1)
    assert B.shape[2] == (3 if dim == 2 else 6) and np.linalg.matrix_rank(B.reshape(7 * dim, -1)) == B.shape[2]
    stretch = np.einsum("abcm,abc->abm", B[:, None] - B[None], X[:, None] - X[None])
    assert np.abs(stretch).max() < 1e-12
