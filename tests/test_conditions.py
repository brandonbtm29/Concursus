"""Conditions in expressions, and conditions on boundaries that share a name."""
import math

import pytest

from concursus import solve
from concursus.expr import ExprError, numeric


def test_a_comparison_used_as_a_number_is_one_or_zero():
    assert numeric("180*(2 < 5)") == 180
    assert numeric("180*(5 < 2)") == 0
    assert numeric("3*(1 < 2 and 5 > 4) + (2 > 3)") == 3
    assert numeric("where(1 < 2 and 3 < 2, 5, 7)") == 7
    with pytest.raises(ExprError):
        numeric("2*(1 < 2 < 3)")


@pytest.mark.parametrize("q", ["180*(r < 5e-3)*(t < 200)", "180*(t < 200 and r < 5e-3)",
                               "where(r < 5e-3 and t < 200, 180, 0)", "180*step(5e-3 - r)*step(200 - t)"])
def test_a_flux_given_with_comparisons(q):
    """Heat that enters a disc through the middle of its underside for 200 s, all of it kept."""
    r = solve({"geometry": {"dim": 2, "axisymmetric": True, "shapes": [
                   {"kind": "rectangle", "x": 0, "y": 0, "w": 5e-3, "h": 2e-3, "domain": "a"},
                   {"kind": "rectangle", "x": 5e-3, "y": 0, "w": 5e-3, "h": 2e-3, "domain": "b"}]},
               "mesh": {"h": 1e-3}, "T_ref": 300, "materials": {"all": {"k": 0.5, "rho": 1000, "cp": 1000}},
               "physics": [{"type": "heat", "boundaries": {"bottom": {"type": "flux", "q": q}}}],
               "study": {"type": "transient", "times": [100, 200, 300], "tol": 1e-4, "dt_max": 10}})
    for i, seconds in ((1, 100), (3, 200)):
        r.at(i)
        assert r.integral("1e6*(T-300)") == pytest.approx(180 * math.pi * 5e-3**2 * seconds, rel=1e-3 if i == 1 else 0.05)


def test_light_enters_through_an_interface_shared_with_other_domains():
    """Every inner boundary nobody named is called 'interface'. Here one part of it is the lit side of the resin and
    another part lies between two domains the beam is not in, which must not hide the first."""
    def run(boundaries):
        return solve({"geometry": {"dim": 2, "shapes": [
                          {"kind": "rectangle", "x": 0, "y": -1e-3, "w": 2e-3, "h": 1e-3, "domain": "glass"},
                          {"kind": "rectangle", "x": 0, "y": 0, "w": 1e-3, "h": 1e-3, "domain": "resin"},
                          {"kind": "rectangle", "x": 1e-3, "y": 0, "w": 1e-3, "h": 1e-3, "domain": "rubber"}]},
                      "mesh": {"h": 2.5e-4}, "T_ref": 300, "materials": {"all": {"k": 0.3}},
                      "physics": [{"type": "beam", "domains": ["resin"], "I0": 100, "direction": [0, 1],
                                   "absorption": 500, "heats": True, "boundaries": boundaries},
                                  {"type": "heat", "boundaries": {"bottom": {"type": "temperature", "T": 300}}}]})
    lit = run({"interface": {"type": "open"}})
    assert lit.value("I", [5e-4, 1e-3]) == pytest.approx(100 * math.exp(-0.5), rel=1e-4)
    b = lit.balance()
    assert b["tau"]["flows"]["interface"] == pytest.approx(0.1, rel=1e-6)
    assert -b["T"]["flows"]["bottom"] == pytest.approx(0.1 * (1 - math.exp(-0.5)), rel=1e-4)
    assert run({}).value("I", [5e-4, 5e-4]) == pytest.approx(0, abs=1e-9)          # a neighbour casts a shadow


@pytest.mark.parametrize("q, value", [("if(n <= 4, 1, 2)", 1), ("if(n >= 4, 1, 2)", 1), ("if(n < 4, 1, 2)", 2), ("n <= 4", 1),
                                      ("if(x <= 2 and n <= 4, 1, 2)", 1), ("if(n > 4 and x < 2, 1, 2)", 2),
                                      ("where(-1, 1, 2)", 2), ("if((x < 2)*(n < 5), 5, 7)", 5)])
def test_equal_numbers_and_plain_conditions(q, value):
    """The same answer for a plain number and on a mesh, also when the two sides are equal."""
    if "x" not in q:
        assert numeric(q, {"n": 4.0}) == value
    r = solve({"geometry": {"template": "line", "params": {"L": 1.0}}, "parameters": {"n": 4},
               "materials": {"all": {"k": 1.0}},
               "physics": [{"type": "heat", "boundaries": {"left": {"type": "temperature", "T": q},
                                                           "right": {"type": "temperature", "T": q}}}]})
    assert r.value("T", 0.5) == pytest.approx(value, abs=1e-9)
