"""A unit belongs to the quantity right before it, whatever stands around it."""
import pytest

from concursus.expr import ExprError, evaluate


@pytest.mark.parametrize("text, value", [
    ("1/5[mm]", 200.0), ("1[m]/2[mm]", 500.0), ("6/x[mm]", 2000.0), ("2[kJ/mol]/(8[J/mol])", 250.0), ("(2[mm])^2", 4e-6),
    ("2[mm^2]", 2e-6), ("(1 + 1)[mm]", 2e-3), ("10^2[mm]", 0.1), ("x^2 [mm]", 9e-3), ("1e-3[m]", 1e-3), (".5[mm]", 5e-4),
    ("-5[mm]", -5e-3), ("sqrt(4)[mm]/2", 1e-3), ("min(1[mm], 2[mm])", 1e-3), ("2*3 [mL/min]", 1e-7), ("25[degC] + 1[K]", 299.15),
    ("x*0.4[1/s]", 1.2)])
def test_units_bind_to_their_quantity(text, value):
    assert evaluate(text, {"x": 3.0}.__getitem__) == pytest.approx(value, rel=1e-12)


@pytest.mark.parametrize("text", ["2[mm]^2", "x[mm]**2", "[mm]", "5 + [mm]", "x[degC]"])
def test_unclear_units_are_refused(text):
    with pytest.raises(ExprError):
        evaluate(text, {"x": 3.0}.__getitem__)


def test_a_unit_after_a_negative_power_or_a_dotted_name():
    names = {"a": 4.0, "mat.k": 3.0}
    def value(text):
        return evaluate(text, lambda n: names[n])
    assert value("2^-1[mm]") == pytest.approx(0.5e-3)
    assert value("10**-2[m]") == pytest.approx(0.01)
    assert value("a^-1[mm]") == pytest.approx(0.25e-3)
    assert value("mat.k[mm]") == pytest.approx(3e-3)
    assert value("1/mat.k[mm]") == pytest.approx(1 / 3e-3)
