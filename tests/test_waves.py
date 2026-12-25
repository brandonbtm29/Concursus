"""Waves in flat layers: an outside program, set-up mistakes, mesh sizes and what the rest of the program sees."""
import copy
import math

import numpy as np
import pytest

from concursus.expr import ExprError
from concursus.model import Model
from concursus.solver import solve
from concursus.validate import validate
from concursus.verification.waves import matrices, stack

LAM = 633e-9


def slab(wave=None, left=None, right=None, **top):
    return stack([1.5 + 0.05j], [400e-9], {"wavelength": LAM, **(wave or {})}, left, right, **top)


def refused(spec, words):
    with pytest.raises(ExprError, match=words):
        Model(spec)
    assert any(p.level == "error" for p in validate(spec))


# tmm 0.2.0 (S. J. Byrnes), coh_tmm and absorp_in_each_layer: water, four layers, glass, 40 degrees, 633 nm
OUTSIDE = {"TE": (0.10161448116340431, 0.33855154511476465, (0.169240388879216, 0.0, 0.07175464510537588, 0.3188389397372389)),
           "TM": (0.13611823995573297, 0.3346171332600019, (0.14227539162612912, 0.0, 0.05158652254977103, 0.3354027126083649))}


@pytest.mark.parametrize("pol", ["TE", "TM"])
def test_a_stack_agrees_with_an_outside_program(pol):
    n, d, a = [2.1 + 0.05j, 1.45, 0.13 + 3.98j, 1.6 + 0.2j], [90e-9, 240e-9, 12e-9, 150e-9], math.radians(40)
    r = solve(stack(n, d, {"wavelength": LAM, "angle": "40[deg]", "polarisation": pol}, {"n": 1.33}, {"n": 1.52}))
    R, T, layers = OUTSIDE[pol]
    came = 1000 * math.cos(a)
    assert r.average("wave_out", "left") == pytest.approx(R, abs=1e-8)
    assert r.average("wave_out", "right") == pytest.approx(T, abs=1e-8)
    assert [r.integral("Q_wave", f"layer{i}") / came for i in (1, 2, 3, 4)] == pytest.approx(layers, abs=1e-8)
    mine = matrices(1.33, n, d, 1.52, LAM, a, pol)             # the reference the verification cases use
    assert (mine[0], mine[1], *mine[2]) == pytest.approx((R, T, *layers), abs=1e-12)
    # what flows in at the front and out at the back is what the ends report
    assert r.value("S_wave", 1e-12) / came == pytest.approx(1 - R, abs=1e-5)
    assert r.value("S_wave", sum(d) - 1e-12) / came == pytest.approx(T, abs=1e-5)


def test_mistakes_are_refused():
    refused({**slab(), "geometry": {"template": "rectangle"}, "materials": {"all": {"n": 1.5, "kappa": 0}}}, "1D models only")
    refused(slab({"frequency": 1e14}), "either a frequency or a wavelength")
    refused(slab({"wavelength": ""}), "either a frequency or a wavelength")
    refused(slab({"wavelength": "-1"}), "above zero")
    refused(slab({"wavelength": "T*1e-9"}), "must be a number")
    refused(slab({"angle": 40}), "in radians")
    refused(slab({"polarisation": "circular"}), "TE or TM")
    refused(slab({"tag": "no good"}), "as a name")
    refused(slab(right={"n": 0}), "above zero")
    s = slab()
    s["physics"][0]["boundaries"]["left"] = {"type": "open"}
    refused(s, "no wave comes in")
    s = slab({"angle": 0.3}, right={"type": "incident", "n": 1.5})
    refused(s, "same refractive index")
    s = stack([1.5, 1.6], [1e-7, 1e-7], {"wavelength": LAM})
    s["physics"][0]["boundaries"]["interface1"] = {"type": "open"}
    refused(s, "not an end of the stack")
    s = slab()
    s["physics"].append(copy.deepcopy(s["physics"][0]))
    refused(s, "different names")


def test_index_and_permittivity_say_the_same():
    n = 1.5 + 0.05j
    a = solve(slab())
    s = slab({"n": "", "kappa": ""})
    s["materials"]["layer1"] = {"eps_r": (n * n).real, "eps_loss": (n * n).imag}
    b = solve(s)
    c = solve(slab({"n": 3.0, "per_domain": {"layer1": {"n": 1.5, "kappa": 0.05}}}))
    s["materials"] = {"layer1": {"eps_r": 9, "eps_loss": 9}}
    s["physics"][0]["per_domain"] = {"layer1": {"n": 1.5, "kappa": 0.05}}
    for r in (b, c, solve(s)):
        assert r.integral("Q_wave") == pytest.approx(a.integral("Q_wave"), rel=1e-9)


def test_two_waves_add_their_heat_and_keep_their_names():
    s = slab({"tag": "s", "angle": 0.5}, left={"I0": 500})
    other = copy.deepcopy(s["physics"][0])
    other.update(tag="p", polarisation="TM")
    s["physics"] += [other, {"type": "heat", "Q": "Q_wave_s + Q_wave_p", "boundaries": {
        "left": {"type": "temperature", "T": 300}, "right": {"type": "temperature", "T": 300}}}]
    s["materials"]["layer1"]["k"] = 0.2
    r = solve(s)
    came = 500 * math.cos(0.5)
    want = sum(matrices(1.0, [1.5 + 0.05j], [400e-9], 1.0, LAM, 0.5, p)[2][0] * came for p in ("TE", "TM"))
    assert -(r.inflow("T", "left") + r.inflow("T", "right")) == pytest.approx(want, rel=1e-7)
    assert {"E_re_s", "H_re_p", "wave_out_s", "S_wave_p"} <= set(r.model.derived_names())


@pytest.mark.parametrize("pol", ["TE", "TM"])
@pytest.mark.parametrize("phase", ["0", "70[deg]", "180[deg]"])
def test_two_sides_in_and_out_of_step(pol, phase):
    r = solve(slab({"polarisation": pol, "angle": 0.4}, right={"type": "incident", "I0": 1000, "phase": phase}))
    gone = r.integral("Q_wave") / (2000 * math.cos(0.4))
    assert r.average("wave_out", "left") + r.average("wave_out", "right") + gone == pytest.approx(1, abs=1e-7)
    if phase == "0":            # in step, the slope of E vanishes in the middle: that is what a symmetry plane says
        half = slab({"polarisation": pol, "angle": 0.4}, right={"type": "symmetry"})
        half["geometry"]["params"]["L1"] = 200e-9
        assert 2 * solve(half).integral("Q_wave") == pytest.approx(r.integral("Q_wave"), rel=1e-7)
    if phase == "180[deg]":     # out of step, E along the layers vanishes there: a metal wall
        half = slab({"polarisation": pol, "angle": 0.4}, right={"type": "conductor"})
        half["geometry"]["params"]["L1"] = 200e-9
        assert 2 * solve(half).integral("Q_wave") == pytest.approx(r.integral("Q_wave"), rel=1e-7)


def test_the_phase_is_that_of_the_incoming_field():
    # a wave from the right that lags by a quarter: the same as moving the slab's middle, so compare with the sum of two runs
    n, d = 1.5 + 0.05j, 400e-9
    r = solve(slab(right={"type": "incident", "I0": 250, "phase": "90[deg]"}))
    a, b = solve(slab()), solve(slab(left={"I0": 250}))
    x = 130e-9
    e = complex(a.value("E_re", x), a.value("E_im", x)) + 1j * complex(b.value("E_re", d - x), b.value("E_im", d - x))
    assert complex(r.value("E_re", x), r.value("E_im", x)) == pytest.approx(e, rel=1e-7)
    assert n.imag > 0


def test_a_wave_in_part_of_the_layers():
    # layers 2 and 3 only: the first layer is not part of the wave, and the end inside the model reports what is reflected
    s = stack([1.0, 1.5 + 0.05j, 2.0], [1e-7, 4e-7, 1e-7], {"wavelength": LAM, "domains": ["layer2", "layer3"]})
    s["physics"][0]["boundaries"] = {"interface1": {"type": "incident", "I0": 1000}}
    r = solve(s)
    R, T, layers = matrices(1.0, [1.5 + 0.05j, 2.0], [4e-7, 1e-7], 1.0, LAM)
    assert r.average("wave_out", "interface1") == pytest.approx(R, abs=1e-8)
    assert r.average("wave_out", "right") == pytest.approx(T, abs=1e-8)         # open to air without being asked
    assert r.integral("Q_wave") == pytest.approx(1000 * layers[0], rel=1e-7)
    with pytest.raises(ExprError, match="end of the stack"):
        r.average("wave_out", "interface2")
    assert math.isnan(r.value("wave_out", 3e-7))


def test_the_mesh_follows_the_wavelength():
    silver = 0.06 + 3.6j
    s = stack([1.0, silver, 1.5], [5e-6, 2e-7, 5e-6], {"wavelength": LAM})
    m = Model(s)
    sizes = m.element_sizes()
    assert sizes["layer1"] == pytest.approx(LAM / 12) and sizes["layer2"] == pytest.approx(LAM / abs(silver) / 12)
    x = np.sort([v.point[0] for v in m.mesh.vertices]) * m.geometry.unit
    assert np.diff(x)[x[1:] <= 5e-6 * (1 + 1e-9)].max() <= LAM / 12 * (1 + 1e-9)
    assert not m.warnings()
    coarse = Model({**s, "mesh": {"h": "0.3[um]"}})
    assert any("too coarse" in w for w in coarse.warnings())
    assert Model({**s, "mesh": {"refine": {"layer1": 2e-8}}}).element_sizes()["layer1"] == 2e-8
    assert any("too coarse" in p.message for p in validate({**s, "mesh": {"h": "0.3[um]"}}))
    thick = Model(stack([1.5], [1e-3], {"wavelength": LAM}))
    assert any("nearly clear" in w for w in thick.warnings())
    assert len(Model(stack([1.5], [1.0], {"wavelength": LAM})).mesh.vertices) < 50000


def test_other_models_keep_their_mesh():
    m = Model({"geometry": {"template": "line", "params": {"L": 1}}, "materials": {"domain": {"k": 1}}, "physics": [{"type": "heat"}]})
    assert m.mesh.ne == 100


def test_power_that_changes_with_time_and_feedback():
    f, d = 2.45e9, 0.04
    spec = {"geometry": {"template": "line", "params": {"L": d}},
            "materials": {"domain": {"k": 0.25, "rho": 1000, "cp": 1500, "eps_r": 3.5, "eps_loss": "0.15*exp((T-300)/80)"}},
            "physics": [{"type": "waves", "frequency": f, "boundaries": {
                "left": {"type": "incident", "I0": "4000*min(t/10, 1)"}, "right": {"type": "conductor"}}},
                {"type": "heat", "Q": "Q_wave", "initial": {"T": 300}, "boundaries": {
                    b: {"type": "convection", "h": 200, "T_ext": 300} for b in ("left", "right")}}],
            "study": {"type": "transient", "times": [1, 10, 40000], "tol": 1e-5}}
    r = solve(spec)
    early = r.at(1).integral("Q_wave")
    assert 0 < early < 0.11 * r.at(2).integral("Q_wave")
    late = r.at(3).value("T", 0.01)
    steady = copy.deepcopy(spec)
    steady["study"] = {"type": "stationary"}
    steady["physics"][0]["boundaries"]["left"]["I0"] = 4000
    want = solve(steady)
    assert late == pytest.approx(want.value("T", 0.01), abs=1e-3)
    assert late > 315 and want.balance()["T"]["gap"] < 1e-9
    assert want.integral("Q_wave") == pytest.approx(4000 * (1 - want.average("wave_out", "left")), rel=1e-7)


def test_names_and_order():
    s = slab(parameters={"Q_wave": 1.0})
    assert any("Q_wave" in w for w in Model(s).warnings())
    assert Model(slab()).fields["E_re"].order == 3
    assert Model(slab({"order": 2})).fields["E_re"].order == 2
    assert Model(slab(order=4)).fields["E_re"].order == 4
