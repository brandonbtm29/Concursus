"""The light beam: what it refuses, what it warns about, and how it behaves in a run."""
import json
import math
import re
import subprocess
import sys

import pytest

from concursus import Model, solve
from concursus.expr import ExprError
from concursus.solver import Log

LINE = {"template": "line", "params": {"L": 0.004}}
AXI = {"template": "cylinder_axi", "params": {"R": 0.004, "L": 0.006}}
WALL = {"template": "layered_wall", "params": {"L1": 0.001, "L2": 0.001, "L3": 0.001}}


def slab(beam=None, **top):
    return {"geometry": LINE, "mesh": {"h": 1e-4}, "materials": {"domain": {"mu_a": 300.0}},
            "physics": [{"type": "beam", "I0": 1000.0, "direction": 1, **(beam or {})}], **top}


def refused(spec, *words, run=False):
    with pytest.raises(ExprError) as err:
        solve(spec) if run else Model(spec)
    text = str(err.value)
    assert "Traceback" not in text and len(text) < 400
    for w in words:
        assert w in text, text


def test_direction_must_be_given_and_not_zero():
    spec = slab()
    del spec["physics"][0]["direction"]
    refused(spec, "direction")
    refused(slab({"direction": 0}), "direction is zero")
    refused({"geometry": {"template": "rectangle"}, "materials": {"domain": {"mu_a": 1.0}},
             "physics": [{"type": "beam", "direction": [0, "0*H"]}]}, "direction is zero")


def test_axisymmetric_directions():
    axi = lambda d: {"geometry": AXI, "materials": {"domain": {"mu_a": 300.0}},
                     "physics": [{"type": "beam", "direction": d}]}
    refused(axi([1, 0]), "axis")                    # light leaving the axis
    refused(axi([-1, -1]), "axis")                  # light crossing the axis
    refused(axi([0, -1, 1]), "two components")
    Model(axi([0, -1]))                             # along the axis
    Model(axi(["r", "z + 0.01"]))                   # spreading from a point on the axis below the model


def test_bad_settings_are_refused():
    refused(slab({"reflectance": 1.5}), "reflectance")
    refused(slab({"reflectance": -0.1}), "reflectance")
    refused(slab({"beam": "uv lamp"}), "beam name")
    refused(slab({"boundaries": {"left": {"type": "mirror"}}}), "mirror")
    refused(slab({"absorption": -200.0}), "negative", run=True)
    spec = slab()
    spec["materials"] = {"domain": {"k": 1.0}}
    refused(spec, "mu_a", run=True)                 # no absorption coefficient anywhere


def test_condition_inside_the_beam_is_refused():
    spec = {"geometry": WALL, "materials": {"all": {"mu_a": 200.0}},
            "physics": [{"type": "beam", "direction": 1,
                         "boundaries": {"interface1": {"type": "attenuated", "tau": 2}}}]}
    refused(spec, "interface1", "inside", run=True)


def test_hidden_names_are_warned_about():
    assert not Model(slab()).warnings()
    w = Model(slab(parameters={"I": 5.0})).warnings()
    assert len(w) == 1 and "'I'" in w[0]
    spec = slab()
    spec["physics"].append({"type": "species", "species": {"I": {"D": 1e-9}}})
    assert any("'I'" in x for x in Model(spec).warnings())
    spec = slab({"beam": "uv"}, parameters={"I": 5.0})          # a named beam's irradiance is I_uv: no clash
    assert not Model(spec).warnings()


def test_mesh_resolution_warning():
    coarse = slab()
    coarse["materials"] = {"domain": {"mu_a": 1.0e5}}           # absorbed within 10 um, elements of 100 um
    w = Model(coarse).warnings()
    assert len(w) == 1 and "smallest element" in w[0] and "1e-05" in w[0]
    block = {"geometry": {"template": "rectangle", "params": {"W": 0.004, "H": 0.004}}, "mesh": {"h": 5e-4},
             "materials": {"domain": {"mu_a": 1.0e5}}, "physics": [{"type": "beam", "direction": [0, -1]}]}
    assert len(Model(block).warnings()) == 1
    block["mesh"]["refine"] = {"top": 2e-5}                     # refined where the light enters
    assert not Model(block).warnings()
    by_expression = slab({"absorption": "1e5*(1 + 0*x)"})       # not a plain number: no warning is attempted
    assert not Model(by_expression).warnings()
    in_parameters = slab({"absorption": "mu_big"}, parameters={"mu_big": "1e3[1/cm]"})
    assert len(Model(in_parameters).warnings()) == 1            # a parameter is a plain number
    one_layer = {"geometry": WALL, "mesh": {"h": 1e-4}, "materials": {"all": {"mu_a": 200.0}},
                 "physics": [{"type": "beam", "direction": 1, "per_domain": {"layer2": {"scattering": 5e4}}}]}
    w = Model(one_layer).warnings()
    assert len(w) == 1 and "'layer2'" in w[0]


def transient(with_beam, **study):
    phys = [{"type": "heat", "Q": "Q_light" if with_beam else "300*1000*exp(-300*x)",
             "boundaries": {"right": {"type": "temperature", "T": 300}}}]
    if with_beam:
        phys.insert(0, {"type": "beam", "I0": 1000.0, "direction": 1})
    return {"geometry": LINE, "mesh": {"h": 1e-4}, "T_ref": 300,
            "materials": {"domain": {"mu_a": 300.0, "k": 1.0, "rho": 1000.0, "cp": 1000.0}}, "physics": phys,
            "study": {"type": "transient", "t_end": 5.0, "n_out": 5, **study}}


def steps(log):
    m = re.search(r"(\d+) time steps, (\d+) repeated", "\n".join(log.lines))
    return int(m.group(1)), int(m.group(2))


def test_light_is_right_in_the_first_stored_state():
    log = Log()
    r = solve(transient(True), log=log)
    r.at(0)
    assert r.times[0] == 0.0
    assert abs(r.value("I", 0.002) / (1000 * math.exp(-0.6)) - 1) < 1e-9
    assert abs(r.value("T", 0.002) - 300) < 1e-12               # and nothing has warmed yet
    assert any("starting values" in line for line in log.lines)


def test_light_does_not_cost_time_steps():
    """The beam has no time derivative, so a run with it steps exactly like the same run with the
    heat source written out."""
    with_beam, without = Log(), Log()
    a = solve(transient(True), log=with_beam)
    b = solve(transient(False), log=without)
    assert steps(with_beam) == steps(without)
    assert steps(with_beam)[1] == 0
    assert abs(a.value("T", 0.0) - b.value("T", 0.0)) < 1e-9


def test_changing_light_does_not_steer_the_time_step():
    """Light that changes in time is solved again at every step and has no time error of its own, so the
    step is still chosen from the temperature alone: about as many steps as with the source written out."""
    mu = "300*(1 + 0.9*sin(4*t))"
    counts = []
    for with_beam in (True, False):
        spec = transient(with_beam)
        if with_beam:
            spec["physics"][0]["absorption"] = mu
        else:
            spec["physics"][0]["Q"] = f"({mu})*1000*exp(-({mu})*x)"
        log = Log()
        solve(spec, log=log)
        counts.append(steps(log)[0])
    assert counts[0] <= 1.5 * counts[1]


def test_describe_lists_the_settings():
    p = subprocess.run([sys.executable, "-m", "concursus", "describe", "beam", "--json"], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    info = json.loads(p.stdout)
    names = {s["name"] for s in info["settings"]}
    assert {"I0", "direction", "absorption", "scattering", "reflectance", "heat_fraction", "wavelength", "beam"} <= names
    assert {b["type"] for b in info["boundary_conditions"]} == {"open", "blocked", "attenuated", "opaque"}
    assert "beam_slab" in info["verified_by"]


def test_saved_result_reloads(tmp_path):
    from concursus.results import Result
    spec = {"geometry": {"dim": 2, "shapes": [
                {"kind": "rectangle", "x": -0.01, "y": 0, "w": 0.02, "h": 0.02, "domain": "plate"},
                {"kind": "circle", "x": 0, "y": 0.01, "r": 0.003, "domain": "disc", "boundary": "hole"}]},
            "mesh": {"h": 1e-3}, "materials": {"plate": {"mu_a": 60.0}, "disc": {"mu_a": 0.0}},
            "physics": [{"type": "beam", "domains": ["plate"], "I0": 1000.0, "direction": [0, -1],
                         "wavelength": "405[nm]"}]}
    r = solve(spec)
    r.save(tmp_path / "out")
    q = Result.load(tmp_path / "out")
    for expr, at in (("I", [0.006, 0.004]), ("I", [0.0, 0.004]), ("shade", [0.0, 0.004]), ("photon_flux", [0.006, 0.015])):
        assert q.value(expr, at) == pytest.approx(r.value(expr, at), rel=1e-12, abs=1e-12)
    assert r.value("I", [0.0, 0.004]) == 0.0                    # behind the disc, which the beam was not given
    a, b = r.balance()["tau"], q.balance()["tau"]
    assert b["gap"] == pytest.approx(a["gap"], abs=1e-12)
    assert b["flows"]["top"] == pytest.approx(a["flows"]["top"], rel=1e-12)
    assert a["flows"]["top"] == pytest.approx(20.0, rel=1e-6)   # 1000 W/m2 over 20 mm


# ---- heats: true and opaque surfaces
def heated(beam=None, heat=None, **top):
    spec = slab({"heats": True, **(beam or {})}, **top)
    spec["materials"] = {"domain": {"mu_a": 300.0, "mu_s": 100.0, "k": 0.2, "rho": 1000.0, "cp": 1000.0}}
    spec["physics"].append({"type": "heat", "boundaries": {"right": {"type": "temperature", "T": 300}}, **(heat or {})})
    return spec


def test_direct_heating_refuses_what_it_cannot_do():
    refused(heated(heat={"Q": "2*Q_light"}), "twice", run=True)
    refused(heated({"heat_fraction": "0.5 + 0.1*x/0.004"}), "constant heat_fraction", run=True)
    refused(heated({"scattering": "1e5*x"}), "constant absorption and scattering", run=True)
    refused(slab({"heats": True}), "heat transfer", run=True)
    refused(slab({"boundaries": {"right": {"type": "opaque"}}}), "heats: true")
    refused(heated({"per_domain": {"domain": {"I0": 5.0}}}), "same I0", run=True)
    solve(heated({"absorption": "300*(1 + 0.01*(T-300))"}, T_ref=300))      # absorption alone may vary


def test_direct_heating_with_light_already_solved():
    """The beam still heats in a study step that solves heat only."""
    steps = {"study": {"steps": [{"type": "stationary", "physics": ["beam"]}, {"type": "stationary", "physics": ["heat"]}]}}
    both, split = solve(heated(T_ref=300)), solve(heated(T_ref=300, **steps))
    assert split.value("T", 0.0) == pytest.approx(both.value("T", 0.0), rel=1e-9) and both.value("T", 0.0) > 301


def test_direct_heating_warns_about_depth_not_loss():
    spec = heated()
    spec["materials"]["domain"]["mu_a"] = 1e6
    text = " ".join(Model(spec).warnings())
    assert "all counted" in text and "under-counted" not in text


def test_direct_heating_survives_saving(tmp_path):
    from concursus.results import Result
    r = solve(heated(T_ref=300))
    r.save(tmp_path / "run")
    back = Result.load(tmp_path / "run")
    assert back.value("T", 0.0) == pytest.approx(r.value("T", 0.0)) and abs(back.balance()["T"]["gap"]) < 1e-8


def test_rf_heating_warnings():
    def rf(f, loss, L=0.02):
        return Model({"geometry": {"template": "layered_wall", "params": {"L1": L / 2, "L2": L / 4, "L3": L / 4}},
                      "materials": {"all": {"eps_r": 3.0, "eps_loss": loss}},
                      "physics": [{"type": "electrostatics", "frequency": f, "boundaries": {
                          "left": {"type": "ground"}, "right": {"type": "potential", "V": 1}}}]})
    assert not rf(27e6, 0.05).warnings()
    assert "wavelength" in " ".join(rf(2.45e9, 0.05).warnings())
    assert "loss factor" in " ".join(rf(27e6, 1.5).warnings())
    assert "Q_dielectric" in rf(27e6, 0.05).derived_names()
