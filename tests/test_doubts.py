"""Answers that cannot be right are reported, and electric heating starts by itself."""
import copy

import numpy as np
import pytest

from concursus import SolveError, solve
from concursus.solver import Log, _doubts

STRIP = {"geometry": {"template": "line", "params": {"L": "200[mm]", "area": "1[mm^2]"}}, "parameters": {"V_app": "2[V]"},
         "materials": {"domain": {"sigma": "9.1e5/(1 + 1.7e-4*(T - 293.15))", "k": 11.3, "rho": 8400, "cp": 450}},
         "physics": [{"type": "currents", "boundaries": {"left": {"type": "potential", "V": "V_app"},
                                                         "right": {"type": "ground"}}},
                     {"type": "heat", "Q": "Q_joule - 30*4.4e-3/1e-6*(T - 293.15)",
                      "boundaries": {"left": {"type": "temperature", "T": "20[degC]"},
                                     "right": {"type": "temperature", "T": "20[degC]"}}}],
         "outputs": {"I": {"kind": "inflow", "expr": "V", "on": "left"}, "T_max": {"kind": "max", "expr": "T"}}}
STUDIES = {"cold": {"type": "stationary"},
           "ramp": {"type": "stationary", "ramp": {"V_app": [0.1, 0.2, 0.4, 0.8, 1.4]}},
           "currents first": {"steps": [{"type": "stationary", "physics": ["currents"]}, {"type": "stationary"}]}}
BAR = {"geometry": {"template": "line", "params": {"L": 0.1}}, "materials": {"domain": {"k": 1, "rho": 1, "cp": 1}}}


def bar(**heat):
    return {**BAR, "physics": [{"type": "heat", **heat}]}


@pytest.mark.parametrize("study", STUDIES)
def test_strip_heated_by_its_own_current(study):
    """Whatever the way there, the answer is the one that satisfies the equations at sensible temperatures."""
    from scipy.integrate import solve_bvp
    r = solve({**copy.deepcopy(STRIP), "study": STUDIES[study]})
    out = r.outputs()
    # an independent solution: J is constant along the strip, and the voltage over it gives J
    def rhs(x, y, p):
        rho = (1 + 1.7e-4 * (y[0] - 293.15)) / 9.1e5
        return np.array([y[1], -(p[0] ** 2 * 1e14 * rho - 1.32e5 * (y[0] - 293.15)) / 11.3, p[0] * 1e7 * rho])
    x = np.linspace(0, 0.2, 400)
    guess = np.array([293.15 + 600 * np.sin(np.pi * x / 0.2), 0 * x, 10 * x])
    s = solve_bvp(rhs, lambda a, b, p: np.array([a[0] - 293.15, b[0] - 293.15, a[2], b[2] - 2]), x, guess, p=[0.8],
                  tol=1e-7, max_nodes=100000)
    assert s.success
    assert out["I"] == pytest.approx(s.p[0] * 10, rel=1e-4)
    assert out["T_max"] == pytest.approx(s.sol(np.linspace(0, 0.2, 2001))[0].max(), rel=1e-4)
    assert not r.warnings
    assert all(abs(b["gap"]) < 1e-6 for b in r.balance().values())


def test_below_absolute_zero_is_reported():
    r = solve(bar(Q="-1e6", boundaries={"left": {"type": "temperature", "T": 300}}))
    assert len(r.warnings) == 1 and "below absolute zero" in r.warnings[0]


def test_open_balance_is_reported():
    r = solve(bar(Q="1000", boundaries={"left": {"type": "convection", "h": 10, "T_ext": 300}}))
    assert not r.warnings
    r.system.x[:] *= 1.05           # no longer a solution
    log = Log()
    _doubts(r, log)
    assert len(log.warnings) == 1 and "balance of T" in log.warnings[0]


@pytest.mark.parametrize("bc", [{"type": "temperature", "T": 300}, {"type": "convection", "h": 10, "T_ext": 300}])
def test_nothing_happening_is_no_doubt(bc):
    """At one temperature every flow is rounding, so the balance is open by any share of nothing."""
    assert not solve(bar(boundaries={"left": bc})).warnings


def test_missing_condition_is_named():
    with pytest.raises(SolveError, match="nothing fixes the level of T.*convection"):
        solve(bar(Q="5"))
    with pytest.raises(SolveError, match="nothing fixes the level of f,"):
        solve({**BAR, "physics": [{"type": "pde", "S": "1"}]})
    no_ground = copy.deepcopy(STRIP)
    no_ground["physics"][0]["boundaries"] = {"left": {"type": "current", "J": 1e6}}
    with pytest.raises(SolveError, match="nothing fixes the level of V,"):
        solve(no_ground)
