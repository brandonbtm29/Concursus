"""Every shipped example must build, and the quick ones must solve and conserve."""
import pytest

from concursus import Model, solve
from concursus.examples import EXAMPLES, example

QUICK = ["heat_sink", "cylinder_flow", "busbar", "bracket_stress", "solenoid", "pin_fin_3d"]


@pytest.mark.parametrize("name", list(EXAMPLES))
def test_builds(name):
    m = Model(example(name))
    assert m.mesh.ne > 0


@pytest.mark.parametrize("name", list(EXAMPLES))
def test_solves(name, request):
    if name not in QUICK and not request.config.getoption("--slow"):
        pytest.skip("run with --slow")
    spec = example(name)
    spec.pop("plots", None)
    res = solve(Model(spec))
    for k, v in res.outputs().items():
        assert v == v, f"output {k} is not a number"
    for field, b in res.balance().items():
        assert abs(b["gap"]) < 0.1, f"balance of {field} is off by {b['gap']:.2g}"


def test_cylinder_benchmark_numbers():
    spec = example("cylinder_flow")
    spec.pop("plots", None)
    out = solve(Model(spec)).outputs()
    assert abs(out["drag_coefficient"] - 5.5795) < 0.01
    assert abs(out["lift_coefficient"] - 0.0106) < 0.0005
