"""More defects reported from outside the verification suite."""
import numpy as np
import pytest

from concursus import ExprError, Model, solve
from concursus import plots


def test_sizes_that_would_crash_the_cad_kernel_are_refused():
    with pytest.raises(ExprError):
        Model({"geometry": {"template": "pipe_bend", "params": {"R": 0}}}).geometry
    with pytest.raises(ExprError):
        Model({"geometry": {"shapes": [{"kind": "rectangle", "w": -1.0, "h": 1.0}]}}).geometry


def test_a_condition_on_constants_picks_the_right_branch():
    spec = {"geometry": {"template": "line", "params": {"L": 1.0}}, "materials": {"all": {"k": 1.0}},
            "physics": [{"type": "heat", "Q": "if(2<1, 100, 0)",
                         "boundaries": {"left": {"type": "temperature", "T": "if(2<1, 100, 200)"},
                                        "right": {"type": "temperature", "T": "if(1<2, 200, 100)"}}}]}
    r = solve(Model(spec))
    assert np.allclose(r.value("T", [0.25, 0.5, 0.75]), 200.0)


def test_time_zero_is_written_in_seconds():
    assert plots._fmt_time(0) == "0 s"
    assert plots._fmt_time(90) == "90 s"


def test_deform_may_name_the_plotted_quantity():
    import matplotlib
    matplotlib.use("Agg")
    spec = {"geometry": {"template": "rectangle"}, "materials": {"all": {"E": 1e9, "nu": 0.3, "rho": 1000}},
            "physics": [{"type": "solid", "boundaries": {"left": {"type": "fixed"},
                                                         "right": {"type": "displacement", "u": [1e-4, 0]}}}]}
    r = solve(Model(spec))
    fig = plots.make(r, {"expr": "ux", "kind": "field", "deform": ["ux", "uy"]})
    assert fig.axes
