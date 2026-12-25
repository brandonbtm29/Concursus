"""Defects reported from outside the verification suite, each pinned by a small test."""
import numpy as np
import pytest

from concursus import Model, SolveError, solve


def test_totals_on_a_boundary_shared_by_two_domains():
    spec = {"geometry": {"template": "bilayer_beam", "params": {"L": "20[mm]", "h1": "4[mm]", "h2": "6[mm]"}},
            "materials": {"all": {"k": 10, "rho": 1000, "cp": 100}},
            "physics": [{"type": "heat", "boundaries": {"left": {"type": "temperature", "T": 300},
                                                        "right": {"type": "flux", "q": 1000}}}]}
    r = solve(Model(spec))
    b = r.balance()["T"]
    assert b["flows"]["right"] == pytest.approx(10.0, rel=1e-9)      # 1000 W/m2 on 10 mm, per metre of depth
    assert abs(b["gap"]) < 1e-9
    assert r.inflow("T", "right") == pytest.approx(10.0, rel=1e-9)


def test_a_field_that_does_not_move_in_the_first_iteration_is_still_solved():
    # The heat source is quadratic in a field that starts at exactly zero, so the first Newton step
    # solves that field and leaves T alone. The solve must go on until T is solved as well.
    spec = {"geometry": {"template": "line", "params": {"L": 1.0}},
            "materials": {"all": {"k": 1.0, "rho": 1.0, "cp": 1.0}},
            "physics": [{"type": "pde", "field": "a", "S": 2.0,
                         "boundaries": {"left": {"type": "value", "f": 0.0}, "right": {"type": "value", "f": 0.0}}},
                        {"type": "heat", "Q": "12*a^2", "initial": {"T": 0.0},
                         "boundaries": {"left": {"type": "temperature", "T": 0.0},
                                        "right": {"type": "temperature", "T": 0.0}}}]}
    r = solve(Model(spec))
    # a = x (1 - x), so -T'' = 12 x^2 (1 - x)^2
    x = np.linspace(0.05, 0.95, 7)
    assert np.allclose(r.value("T", x), 0.2 * x - x ** 4 + 1.2 * x ** 5 - 0.4 * x ** 6, atol=1e-5)


def test_points_in_1d_accept_a_flat_list():
    spec = {"geometry": {"template": "line", "params": {"L": 2.0}}, "materials": {"all": {"k": 1.0}},
            "physics": [{"type": "heat", "boundaries": {"left": {"type": "temperature", "T": 0.0},
                                                        "right": {"type": "temperature", "T": 2.0}}}]}
    r = solve(Model(spec))
    assert np.allclose(r.value("T", [0.5, 1.0, 1.5]), [0.5, 1.0, 1.5], atol=1e-9)
    assert r.value("T", 0.5) == pytest.approx(0.5)
    assert r.value("T", [0.5]) == pytest.approx(0.5)


def test_refining_a_1d_mesh_at_a_boundary():
    base = {"geometry": {"template": "line", "params": {"L": 1.0}}, "mesh": {"h": 0.1}}
    coarse = Model(base).mesh.ne
    fine = Model({**base, "mesh": {"h": 0.1, "refine": {"left": 0.001}}})
    xs = sorted(v.point[0] for v in fine.mesh.vertices)
    assert fine.mesh.ne > coarse
    assert xs[1] - xs[0] == pytest.approx(0.001, rel=1e-6)
    assert max(np.diff(xs)) <= 0.1 + 1e-12 and xs[-1] == pytest.approx(1.0)
    assert np.all(np.diff(xs)[1:15] / np.diff(xs)[:14] < 1.31)


def test_a_matrix_that_cannot_be_factorised_is_a_plain_error():
    spec = {"geometry": {"template": "line", "params": {"L": 1.0}}, "materials": {"all": {"k": "sqrt(T)"}},
            "physics": [{"type": "heat", "Q": 1.0, "initial": {"T": 0.0},
                         "boundaries": {"left": {"type": "temperature", "T": 0.0},
                                        "right": {"type": "temperature", "T": 0.0}}}]}
    with pytest.raises(SolveError):                             # a clean message, not a solver traceback
        solve(Model(spec))
