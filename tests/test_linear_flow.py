"""The flow block of the iterative solver against the direct solver in 3D: corner pressures that only the
stabilising term sets, inertia, a closed box, and a flow that carries heat."""
import numpy as np
import pytest

from concursus import Model, solve
from concursus.solver import Log

pytest.importorskip("pyamg")
WALLS = ("front", "back", "top", "bottom")


def duct(linear, heat=False):
    spec = {"geometry": {"template": "box", "params": {"Lx": 0.02, "Ly": 0.01, "Lz": 0.01}}, "mesh": {"h": 0.0025},
            "materials": {"domain": {"rho": 1000, "mu": 1e-3, "k": 0.6, "cp": 4180}}, "solver": {"linear": linear},
            "physics": [{"type": "flow", "inertia": False, "boundaries": {
                # with heat the flow is slow, so that conduction still matters inside an element
                "left": {"type": "pressure", "p": 1e-4 if heat else 1.0}, "right": {"type": "pressure"},
                **{b: {"type": "wall"} for b in WALLS}}}]}
    if heat:
        spec["physics"].append({"type": "heat", "boundaries": {"left": {"type": "temperature", "T": 300},
                                                              "top": {"type": "temperature", "T": 320}}})
    return spec


def bend(linear):
    """Water turning a corner at Reynolds number 50: inertia matters, and the first guess is not the answer."""
    return {"geometry": {"template": "pipe_bend", "params": {"R": "5[mm]", "Rb": "15[mm]", "L1": "5[mm]", "L2": "5[mm]"}},
            "mesh": {"h": 0.0018}, "materials": {"fluid": {"rho": 1000, "mu": 1e-3}}, "solver": {"linear": linear},
            "physics": [{"type": "flow", "boundaries": {"inlet": {"type": "inlet", "U_mean": 0.005}, "outlet": {"type": "pressure"},
                                                        "wall": {"type": "wall"}}}]}


def closed_box(linear):
    """Air in a closed box heated from one side: no open boundary, so one pressure is pinned."""
    walls = {b: {"type": "wall"} for b in WALLS + ("left", "right")}
    return {"geometry": {"template": "box", "params": {"Lx": 0.01, "Ly": 0.01, "Lz": 0.01}}, "mesh": {"h": 0.0025},
            "materials": {"domain": {"rho": 1.2, "mu": 1.8e-5, "k": 0.026, "cp": 1005}}, "solver": {"linear": linear},
            "physics": [{"type": "flow", "force": [0, 0, "9.81*1.2*(T-300)/300"], "boundaries": walls},
                        {"type": "heat", "boundaries": {"left": {"type": "temperature", "T": 295},
                                                        "right": {"type": "temperature", "T": 305}}}]}


def run(spec):
    log = Log()
    return solve(Model(spec), log=log), "\n".join(log.lines)


def same(a, b, log, tol=1e-6):
    """The iterative run used the flow block, never fell back, and every field agrees with the direct run."""
    assert "least-squares commutator" in log and "direct solver instead" not in log
    size = {}
    for f, sl in zip(a.system.fields, a.system.slices):        # a velocity component may be zero: use the group
        size[f.group] = max(size.get(f.group, 0.0), np.abs(a.system.x[sl]).max())
    for f, sl in zip(a.system.fields, a.system.slices):
        gap = np.abs(a.system.x[sl] - b.system.x[sl]).max()         # the largest error, so corners count
        assert gap <= tol * size[f.group], f.name


def test_duct_3d_agrees_with_direct_also_in_corner_pressures():
    a, _ = run(duct("direct"))
    b, log = run(duct("iterative"))
    same(a, b, log)
    assert abs(b.integral("u", "right") - a.integral("u", "right")) <= 1e-8 * abs(a.integral("u", "right"))


def test_bend_with_inertia_agrees_with_direct():
    a, _ = run(bend("direct"))
    b, log = run(bend("iterative"))
    assert "first guess: the flow without inertia" in log
    same(a, b, log)


def test_closed_box_with_convection_agrees_with_direct():
    a, _ = run(closed_box("direct"))
    b, log = run(closed_box("iterative"))
    same(a, b, log)


def test_nothing_left_to_solve_is_not_a_failure(monkeypatch):
    """When a solve stalls on what is already negligible against the load, a large model carries on."""
    from concursus.linear import Iterative
    system = run(duct("iterative"))[0].system
    r = system.residual().copy()
    load = {"velocity": 1.0, "p": 1.0}
    assert np.linalg.norm(r[system.free_mask]) < 1e-9
    monkeypatch.setattr(Iterative, "solve", lambda self, *a: (setattr(self, "negligible", True), setattr(self, "reason", "stalled"))[0])
    system.linear.memory = 1e-9
    assert not system.backsolve(r, floor={g: 1e-12 * v for g, v in load.items()}).any()


def test_flow_carrying_heat_3d():
    a, _ = run(duct("direct", heat=True))
    b, log = run(duct("iterative", heat=True))
    same(a, b, log)
    assert "T by" in log        # the heat block has its own preconditioner beside the flow block
