"""The choice of linear solver: direct, iterative, and what happens when the iterative one fails."""
import numpy as np
import pytest

from concursus import Model, linear, solve
from concursus.expr import ExprError
from concursus.solver import Log, SolveError

pytest.importorskip("pyamg")


def heat_3d(**solver):
    return {"geometry": {"template": "box", "params": {"Lx": 0.02, "Ly": 0.01, "Lz": 0.01}}, "mesh": {"h": 0.003},
            "materials": {"domain": {"k": "10*(1 + 0.002*(T - 300))", "rho": 1, "cp": 1}}, "solver": solver,
            "physics": [{"type": "heat", "Q": 1e5, "boundaries": {
                "left": {"type": "temperature", "T": 300}, "right": {"type": "convection", "h": 50, "T_ext": 320}}}]}


def run(spec):
    log = Log()
    return solve(Model(spec), log=log), "\n".join(log.lines)


def test_iterative_agrees_with_direct():
    a, la = run(heat_3d(linear="direct"))
    b, lb = run(heat_3d(linear="iterative"))
    assert "iterative linear solver" in lb and "linear iterations" in lb and "iterative" not in la
    assert np.linalg.norm(a.system.x - b.system.x) <= 1e-6 * np.linalg.norm(a.system.x)
    assert abs(b.balance()["T"]["gap"]) < 1e-8


def test_auto_is_direct_for_small_models():
    _, text = run(heat_3d())
    assert "iterative" not in text


def test_environment_overrides_the_file(monkeypatch):
    monkeypatch.setenv(linear.ENV, "iterative")
    assert "iterative linear solver" in run(heat_3d(linear="direct"))[1]
    monkeypatch.setenv(linear.ENV, "fastest")
    with pytest.raises(ExprError, match="fastest"):
        run(heat_3d())


def test_unknown_settings_are_rejected():
    for bad in ({"linear": "magic"}, {"speed": 3}, {"tol": "small"}, {"tol": 0.5}):
        with pytest.raises(ExprError, match="solver"):
            Model(heat_3d(**bad))


def test_missing_pyamg(monkeypatch):
    monkeypatch.setattr(linear, "has_pyamg", lambda: False)
    with pytest.raises(ExprError, match="pip install"):
        run(heat_3d(linear="iterative"))
    said = []
    assert linear.choose(linear.settings({"memory": 1e-3}), 3, 5000, said.append) == "direct" and "pyamg" in said[0]


def test_falls_back_to_direct(monkeypatch):
    """A preconditioner that is useless makes GMRES stall: a small model is then solved directly."""
    class Useless:
        label = "nothing"

        def __init__(self, system, fields, A):
            pass

        def apply(self, r):
            return 1e-3 * r

    monkeypatch.setitem(linear.BLOCKS, "heat", Useless)
    a, _ = run(heat_3d(linear="direct"))
    b, text = run(heat_3d(linear="iterative", maxit=20))
    assert "using the direct solver instead" in text
    assert np.linalg.norm(a.system.x - b.system.x) <= 1e-9 * np.linalg.norm(a.system.x)
    # a model too large for the direct solver stops with the reason instead
    with pytest.raises(SolveError, match="did not converge"):
        run(heat_3d(linear="iterative", maxit=20, memory=1e-6))


def test_singular_system_fails_as_with_direct():
    """No fixed temperature anywhere: the iterative solver gives up, and the direct one reports as before."""
    def message(mode):
        spec = heat_3d(linear=mode)
        spec["physics"][0]["boundaries"] = {}
        spec["materials"] = {"domain": {"k": 10, "rho": 1, "cp": 1}}
        with pytest.raises(SolveError) as err:
            run(spec)
        return str(err.value)
    assert message("iterative") == message("direct")


def test_coupled_fields_are_split():
    """Heat straining a solid: two blocks, heat first, each with its own preconditioner."""
    def spec(mode):
        return {"geometry": {"template": "box", "params": {"Lx": 0.02, "Ly": 0.01, "Lz": 0.01}}, "mesh": {"h": 0.004},
                "materials": {"domain": "aluminum"}, "solver": {"linear": mode},
                "physics": [{"type": "solid", "alpha": "mat.alpha", "boundaries": {"left": {"type": "fixed"}}},
                            {"type": "heat", "boundaries": {"left": {"type": "temperature", "T": 293.15},
                                                            "right": {"type": "temperature", "T": 343.15}}}]}
    a, _ = run(spec("direct"))
    b, text = run(spec("iterative"))
    assert "T by" in text and text.index("T by") < text.index("ux, uy, uz by")
    for sl in a.system.slices:
        assert np.linalg.norm(a.system.x[sl] - b.system.x[sl]) <= 1e-6 * np.linalg.norm(a.system.x[sl])


def test_auto_goes_iterative_for_large_heat_and_flow_but_not_for_a_beam(monkeypatch):
    usual = linear.AUTO_UNKNOWNS, linear.FLOW_UNKNOWNS
    monkeypatch.setattr(linear, "AUTO_UNKNOWNS", 100)
    monkeypatch.setattr(linear, "FLOW_UNKNOWNS", 30)
    assert "iterative linear solver" in run(heat_3d())[1]
    flow = {"geometry": {"template": "box", "params": {"Lx": 0.02, "Ly": 0.01, "Lz": 0.01}}, "mesh": {"h": 0.005},
            "materials": {"domain": {"rho": 1000, "mu": 1e-3}},
            "physics": [{"type": "flow", "inertia": False, "boundaries": {
                "left": {"type": "pressure", "p": 1e-3}, "right": {"type": "pressure"},
                **{b: {"type": "wall"} for b in ("front", "back", "top", "bottom")}}}]}
    beam = {"geometry": {"template": "box", "params": {"Lx": 1, "Ly": 1, "Lz": 1}}, "mesh": {"h": 0.4},
            "materials": {"domain": {"k": 1, "mu_a": 1}},
            "physics": [{"type": "beam", "direction": [0, 0, -1]},
                        {"type": "heat", "Q": "Q_light", "boundaries": {"bottom": {"type": "temperature", "T": 300}}}]}
    assert "iterative linear solver" in run(flow)[1]
    text = run(beam)[1]
    assert "the direct solver is kept" in text and "iterative linear solver" not in text
    # the size for flow is a third of the one for everything else, and both follow the memory setting
    monkeypatch.setattr(linear, "AUTO_UNKNOWNS", usual[0])
    few, share = linear.settings({"memory": 8}), usual[1] / usual[0]
    assert linear.choose(few, 3, 60_000, share=share) == "iterative" and linear.choose(few, 3, 60_000) == "direct"
    assert linear.choose(few, 2, 60_000, share=share) == "direct"
    out, text = run(beam | {"solver": {"linear": "iterative"}})
    assert "using the direct solver instead" not in text
