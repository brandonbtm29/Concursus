"""A unit that does not fit the setting it stands in is refused, and nothing that could be right is."""
import copy
import os
import subprocess
import sys

import pytest

from concursus import dimensions, schema, units
from concursus.dimensions import Names, check, problem
from concursus.examples import EXAMPLES, example
from concursus.expr import ExprError, evaluate
from concursus.model import Model
from concursus.physics import PHYSICS
from concursus.sweep import sweep
from concursus.validate import shape_of, validate

PLATE = {"geometry": {"template": "rectangle", "params": {"W": "20[mm]", "H": "10[mm]"}}, "materials": {"all": "water"},
         "parameters": {"P": "100[W]", "A": "4[cm^2]", "T0": "20[degC]", "w": "25[mm]", "n": 5, "share": "40[percent]"},
         "physics": [{"type": "heat", "boundaries": {"left": {"type": "flux", "q": 0}, "right": {"type": "temperature", "T": 300}}}]}
FLUX, WALL, WIDTH = ("physics", 0, "boundaries", "left", "q"), ("physics", 0, "boundaries", "right", "T"), ("geometry", "params", "W")


def put(path, value, spec=PLATE):
    spec = copy.deepcopy(spec)
    at = spec
    for k in path[:-1]:
        at = at.setdefault(k, {}) if isinstance(at, dict) else at[k]
    at[path[-1]] = value
    return spec


def faults(spec):
    return [(p.level, p.path, p.message) for p in validate(spec)]


BEAM = {**PLATE, "materials": {"all": {"base": "water", "mu_a": 100}}, "physics": [{"type": "beam", "I0": 100, "direction": [1, 0]}]}
SPECIES = {"geometry": {"template": "line", "params": {"L": "1[cm]"}}, "materials": {"all": "air"},
           "parameters": {"Tw": "40[degC]", "D": "1e-9[m^2/s]", "v": "1[cm/s]", "d": "2[mm]", "k1": "0.1[1/s]", "dH": "-20[kJ/kg]"},
           "physics": [{"type": "species", "species": {"c": {"D": "D"}}, "velocity": "none",
                        "boundaries": {"left": {"type": "concentration", "c": 1}, "right": {"type": "concentration", "c": 0}}}]}
LEFT = ("physics", 0, "boundaries", "left")


# ---------------------------------------------------------------- what fits, or may fit, passes without a word

@pytest.mark.parametrize("path, value", [
    (WIDTH, 0.02), (WIDTH, "0.02"), (WIDTH, "2[cm]"), (WIDTH, "w"), (WIDTH, "2*w"), (WIDTH, "w + 5[mm]"), (WIDTH, "w + 0.005"),
    (WIDTH, "n*1[mm]"), (WIDTH, "n/250"), (WIDTH, "sqrt(4[mm^2])"), (WIDTH, "(8[mm^3])^(1/3)"), (WIDTH, "2[m/s]*3[ms]"),
    (WIDTH, "max(w, 5[mm])"), (WIDTH, "pi*w/2"), (WIDTH, "20[mm]*A/(4[cm^2])"),
    (FLUX, 100), (FLUX, "5[W/cm^2]"), (FLUX, "P/A"), (FLUX, "n*P/(3[m^2])"), (FLUX, "100*x"),
    (FLUX, "1e6[W/m^3]*x"), (FLUX, "10[W/(m^2*K)]*(T0 - T)"), (FLUX, "10*(T0 - T)"), (FLUX, "mat.k*(T0 - T)/w"), (FLUX, "n"),
    (FLUX, "5[W/m^2]*exp(-t/3[s])*sin(pi*y/H)"), (FLUX, "5[W/m^2]*exp(-t/3)"), (FLUX, "if(t < 3[s], 5[W/m^2], 0)"),
    (FLUX, "5[W/m^2]*pw(t, 0, 0, 3[s], 1)"), (FLUX, "0.9*sigma_sb*(T0^4 - T^4)"), (FLUX, "-mat.k*d(T, x)"),
    (FLUX, "mat.rho*mat.cp*1[mm]*dt(T)"), (FLUX, "share*5[W/m^2]"), (FLUX, "3[mW]/(2[mm])^2"),
    (WALL, 25), (WALL, "25[degC]"), (WALL, "T0"), (WALL, "T0 + 5[K]"), (WALL, "T0 + 5"), (WALL, "(T0 + 40[degC])/2"),
    (WALL, "0.5*T0 + 0.5*40[degC]"), (WALL, "300 + 5*x/w"), (WALL, "T0*(1 + 0.1*y/H)"), (WALL, "T0 + (40[degC] - T0)*y/H"),
    (WALL, "max(T0, 30[degC])"), (WALL, "293.15[K] + 10*sin(2*pi*t/1[day])"), (WALL, "T0 + 5[K]*exp(-x/w)"),
    (("mesh",), {"h": "1[mm]", "refine": {"left": "0.1[mm]"}}), (("mesh",), {"h": "W/20"}), (("thickness",), "1[cm]"),
    (("study",), {"type": "transient", "t_end": "2[h]", "dt_max": "5[min]", "tol": 1e-4}),
    (("physics", 0, "Q"), "5[W/L]"), (("physics", 0, "Q"), "P/(W*H*1[m])"), (("physics", 0, "initial"), {"T": "T0"}),
    (("sweeps",), {"a": {"parameters": {"w": ["1[cm]", "20[mm]", 0.03], "W": "1[mm]:2[cm]:5", "T0": "20,30", "n": [1, "2[kg]"]}}}),
    (("outputs",), {"rise": {"kind": "max", "expr": "T - T0"}, "far": {"kind": "point", "expr": "T/1[K]", "at": ["1[mm]", 0]}}),
    (("materials",), {"all": {"base": "water", "k": "0.6[W/(m K)]*(1 + 0.002*(T - 293))", "rho": "1[g/cm^3]", "mine": "5[kg]"}}),
])
def test_what_fits_or_may_fit_is_let_through(path, value):
    spec = put(path, value)
    assert faults(spec) == []
    Model(spec)


@pytest.mark.parametrize("spec, path, value", [
    (PLATE, WIDTH, "w^(1/3)*w^(1/3)*w^(1/3)"),                                       # powers of a third do not add up to 1 exactly
    (SPECIES, LEFT, {"type": "transfer", "k": "v^(1/3)*D^(2/3)/(d*L)^(1/3)", "c_ext": 1}),
    (SPECIES, LEFT, {"type": "transfer", "k": "v^0.33*D^0.67/(d*L)^0.33", "c_ext": 1}),
    (BEAM, ("physics", 0, "direction"), ["x - 10[mm]", "y - w"]), (BEAM, ("physics", 0, "direction"), ["3[mm]", "-20[mm]"]),
    (PLATE, ("sweeps",), {"a": {"parameters": {"n": ["1[1/s]", 5]}}}),
    (put(FLUX, "n"), ("sweeps",), {"a": {"parameters": {"n": "1[W/cm^2]:5[W/cm^2]:3"}}}),
    (PLATE, ("sweeps",), {"a": {"parameters": {"physics.0.Q": "1[W/L],2[W/L]"}}}),
    (put(FLUX, "n"), ("study",), {"type": "stationary", "ramp": {"n": ["1[W/m^2]", "50[W/cm^2]"]}}),
])
def test_more_that_fits_is_let_through(spec, path, value):
    spec = put(path, value, spec)
    assert [f for f in faults(spec) if f[0] == "error" or "takes" in f[2] or " is in " in f[2]] == []
    Model(spec)


@pytest.mark.parametrize("name, value, template, path, use", [
    ("H", "500[W/(m^2*K)]", "rectangle", LEFT, {"type": "convection", "h": "H", "T_ext": "20[degC]"}),
    ("P", "2[W]", "serpentine", ("physics", 0, "boundaries", "inlet"), {"type": "flux", "q": "P/A"}),
    ("H", "350[J/g]", "rectangle", ("physics", 0, "Q"), "1000[kg/m^3]*H*0.1[1/s]"),
])
def test_a_parameter_may_have_the_name_of_a_dimension(name, value, template, path, use):
    spec = {"geometry": {"template": template}, "materials": {"all": "water"}, "parameters": {name: value, "A": "4[cm^2]"},
            "physics": [{"type": "heat", "boundaries": {}}]}
    spec = put(path, use, spec)
    assert [f for f in faults(spec) if f[0] == "error" or " is in " in f[2]] == []
    Model(spec)
    dimensions.refuse_sweep(spec, {name: [value, value.replace("[", "0[")]})


def test_a_solved_field_may_have_the_name_of_a_dimension():
    spec = {"geometry": {"template": "channel_cylinder"}, "materials": {"all": "water"},
            "parameters": {"r1": "0.1[1/s]*D + 1e-6[mol/(m^3*s)]"},
            "physics": [{"type": "species", "species": {"D": {"D": "1e-9[m^2/s]", "R": "-r1"}},
                         "boundaries": {"inlet": {"type": "concentration", "c": 1}}}]}
    assert faults(spec) == []
    Model(spec)


def test_a_formula_takes_an_earlier_output_before_anything_else():
    spec = put(("outputs",), {"W": {"kind": "inflow", "expr": "T", "on": "left"}, "P": {"kind": "inflow", "expr": "T", "on": "right"},
                              "loss": {"kind": "formula", "expr": "W - 5[W]"}, "both": {"kind": "formula", "expr": "P/A - 5[W/m^2]"}})
    assert faults(spec) == []
    spec["outputs"]["bad"] = {"kind": "formula", "expr": "w + 5[s]"}
    assert [f[0] for f in faults(spec)] == ["error"]


def test_every_example_has_fitting_units():
    for name in EXAMPLES:
        spec = example(name)
        assert check(spec, Model(spec)) == [], name


# ---------------------------------------------------------------- what cannot be right is refused everywhere

@pytest.mark.parametrize("path, value, words", [
    (WIDTH, "25[kg]", "25[kg] is a mass. Width takes a length in m."),
    (WIDTH, "P", "P = 100[W] is a power. Width takes a length in m."),
    (WIDTH, "w*w", "This works out as an area (m^2). Width takes a length in m."),
    (WIDTH, "5[mm] + 3[s]", "This adds a time (3[s]) to a length (5[mm])."),
    (WIDTH, "5[deg]", "5[deg] is an angle"),
    (WIDTH, "max(w, 5[s])", "chooses between a length (w = 25[mm]) and a time (5[s])"),
    (("thickness",), "20[kg]", "20[kg] is a mass. Thickness takes a length in m."),
    (("mesh",), {"h": "1[kg]"}, "Largest element size takes a length in m."),
    (("mesh",), {"refine": {"left": "1[s]"}}, "Element size takes a length in m."),
    (("T_ref",), "20[W]", "Reference temperature is in K."),
    (("study",), {"type": "transient", "t_end": "5[m]"}, "5[m] is a length. End time is in s."),
    (("study",), {"type": "stationary", "ramp": {"P": ["1[W]", "5[kg]"]}}, "5[kg] is a mass. P takes a power in W."),
    (FLUX, "P", "P = 100[W] is a power. Inward heat flux is in W/m^2."),
    (FLUX, "5[W/m]", "is a power per length"),
    (FLUX, "5[W/m^2] + P", "This adds a power (P = 100[W]) to a heat flux (5[W/m^2])."),
    (FLUX, "5[W/m^2] + share", "This adds a plain number (share = 40[percent]) to a heat flux (5[W/m^2])."),
    (FLUX, "5[J/cm^2]", "5[J/cm^2] is an energy per area"),
    (WALL, "25[C]", "Write 25[degC] for degrees."),
    (WALL, "T0 + 5[degC]", "Write a step in K: 20[degC] + 5[K]"),
    (WALL, "40[degC] - T0", "This is the difference between two temperatures"),
    (("physics", 0, "k"), "0.6[W/m*K]", "Write [W/(m*K)]"),
    (("physics", 0, "Q"), "5[W]", "5[W] is a power. Heat source is in W/m^3."),
    (("physics", 0, "per_domain"), {"domain": {"Q": "5[W]"}}, "5[W] is a power. Heat source is in W/m^3."),
    (("physics", 0, "initial"), {"T": "5[kg]"}, "5[kg] is a mass. Temperature is in K."),
    (("materials",), {"all": {"base": "water", "rho": "1[g/cm^2]"}}, "Density is in kg/m^3."),
    (("outputs",), {"b": {"kind": "point", "expr": "T", "at": ["1[mm]", "5[s]"]}}, "5[s] is a time. Point takes a length in m."),
    (("parameters", "bad"), "5[mm] - 3[s]", "This takes a time (3[s]) away from a length (5[mm])."),
])
def test_a_unit_that_cannot_fit_is_refused(path, value, words):
    spec = put(path, value)
    found = faults(spec)
    assert [level for level, _, _ in found] == ["error"], found
    assert words in found[0][2]
    with pytest.raises(ExprError, match="^" + ".".join(map(str, found[0][1])).replace(".", r"\.") + ": "):
        Model(spec)


@pytest.mark.parametrize("path, value, words", [
    (WIDTH, "2*25[kg]", "This works out as a mass (kg) if the plain numbers in it have no unit"),
    (FLUX, "P/0.25", "This works out as a power (W) if the plain numbers in it have no unit"),
    (FLUX, "1e6[W/m^2]*x", "This works out as a power per length (W/m)"),
    (FLUX, "5[W/(m^2*K)]*(T + 5[kg])", "This adds a mass (5[kg]) to a temperature (T)."),
    (FLUX, "5[W/m^2]*exp(-t/3[mm])", "exp(...) takes a pure number"),
    (("outputs",), {"a": {"kind": "average", "expr": "T + 5[kg]"}}, "This adds a mass (5[kg]) to a temperature (T)."),
])
def test_a_unit_that_most_likely_does_not_fit_gives_a_warning(path, value, words):
    found = [f for f in faults(put(path, value)) if words in f[2]]
    assert [f[0] for f in found] == ["warning"]
    Model(put(path, value))


@pytest.mark.parametrize("path, value, level, words", [
    (("physics", 0, "Q"), "P/(W*H*1)", "warning", "a heat flux"),                   # the 1 may be a depth of 1 m
    (FLUX, "P*exp(-3.2 - T/300)", "warning", "a power"),
    (("physics", 0, "Q"), "1/5[mm]", "error", "a value per length"),
    (FLUX, "5[W/m^2]*10^(5[kg])", "error", "An exponent takes a pure number"),
    (FLUX, "5[W/m^2]*exp(-5[kg])", "error", "exp(...) takes a pure number"),
    (FLUX, "5[W/m^2]*blackbody_below(5[um])", "error", "blackbody_below(...)"),
    (FLUX, "5[W/m^2]*(log(2[bar]) - log(1[bar]))", "warning", "log(...) takes a pure number"),    # right all the same
    (("materials", "all"), {"base": "water", "rho": "990[kg/m^3] + 5[mol/m^3]"}, "error", "This adds a concentration"),
])
def test_what_is_wrong_for_sure_and_what_may_be_right(path, value, level, words):
    spec = put(path, value)
    found = faults(spec)
    assert found and all(f[0] == level for f in found) and words in found[0][2]
    if level == "warning":
        Model(spec)
    else:
        with pytest.raises(ExprError):
            Model(spec)


def test_a_count_takes_no_unit():
    spec = {"geometry": {"template": "finned_heat_sink", "params": {"n": "8[kg]"}}}
    assert ("geometry", "params", "n") in [p for p, _, level in check(spec) if level == "error"]


def test_a_property_that_differs_between_materials_is_checked():
    spec = {"geometry": {"template": "bilayer_beam"}, "materials": {"bottom_layer": {"D": "1e-9[m/s]"}, "top_layer": {"D": "2e-9[m/s]"}},
            "physics": [{"type": "species", "species": {"A": {"D": "mat.D"}}, "boundaries": {"left": {"type": "concentration", "c": 1}}}]}
    with pytest.raises(ExprError, match="mat.D is a speed"):
        Model(spec)


def test_a_wrong_unit_never_reaches_the_mesher(monkeypatch):
    """25[kg] for a width was read as 25 m, and meshing that at a size of a millimetre took all memory."""
    from concursus import model
    monkeypatch.setattr(model, "build_geometry", lambda *a: pytest.fail("the shape was built"))
    with pytest.raises(ExprError, match="takes a length"):
        Model(put(WIDTH, "25[kg]"))
    assert shape_of(put(WIDTH, "25[kg]")) is None


def test_check_and_run_refuse_it(tmp_path, capsys):
    from concursus.cli import main
    path = tmp_path / "m.yaml"
    path.write_text("geometry: {template: rectangle}\nthickness: 20[kg]\nphysics:\n- type: heat\n  boundaries:\n"
                    "    left: {type: temperature, T: 300}\n")
    for command in ("check", "run"):
        with pytest.raises(SystemExit) as stop:
            raise SystemExit(main([command, str(path)]))
        assert stop.value.code not in (0, None)
        said = capsys.readouterr()
        assert "20[kg] is a mass" in said.out + said.err


def test_a_sweep_is_refused_before_its_first_run():
    for name, values in (("W", "1[cm]:2[s]:3"), ("w", ["1[mm]", "5[kg]"]), ("mesh.h", "1[mm],2[kg]")):
        spec = put(("mesh",), {"h": "5[mm]"})
        with pytest.raises(ExprError, match=f"{name}: .* takes a length in m"):
            sweep(spec, {name: values}, on_run=lambda run: pytest.fail("a run was started"))


@pytest.mark.parametrize("values", [{"n": "1[kg]:5[kg]:3"}, {"n": ["1[kg]", "2[kg]"]}, {"physics.0.Q": "1[W]:5[W]:3"},
                                    {"warm": "1[kg],2[kg]"}, {"n": [1, 2, "3[kg]"], "w": ["1[mm]", "2[mm]"]}])
def test_swept_values_are_checked_where_they_are_used(values):
    """The value that stands there now is a plain number, or there is none, so only the setting tells what is meant."""
    spec = put(FLUX, "n", put(WALL, "warm", put(("parameters", "warm"), "2*150[K]")))
    assert not [f for f in faults(spec) if f[0] == "error"]
    with pytest.raises(ExprError, match="does not fit"):
        dimensions.refuse_sweep(spec, values)
    spec["sweeps"] = {"a": {"parameters": values}}
    assert [f[1][0] for f in faults(spec) if f[0] == "error"] == ["sweeps"]


def test_a_ramp_with_a_wrong_unit_is_refused():
    spec = put(("study",), {"type": "stationary", "ramp": {"n": ["1[kg]", "50[kg]"]}}, put(FLUX, "n"))
    with pytest.raises(ExprError, match="study.ramp.n.0.*is a mass"):
        Model(spec)


def test_a_swept_temperature_step_may_be_written_as_a_difference():
    spec = put(WALL, "T0 + dT", put(("parameters", "dT"), "10[K]"))
    dimensions.refuse_sweep(spec, {"dT": ["25[degC] - 20[degC]", "40[K]"]})
    spec["parameters"]["dT"] = "60[degC] - T0"
    dimensions.refuse_sweep(spec, {"dT": ["30[degC] - T0", "40[K]"]})
    with pytest.raises(ExprError, match="absolute zero"):
        dimensions.refuse_sweep(spec, {"dT": ["30[degC]"]})
    with pytest.raises(ExprError, match="difference between two"):
        dimensions.refuse_sweep(spec, {"T0": ["30[degC] - 20[degC]"]})


def test_a_result_with_a_wrong_unit_can_still_be_read(tmp_path):
    """Older versions ran such a model, and its folder has to open."""
    from concursus.results import Result
    from concursus.solver import solve
    spec = put(("mesh",), {"h": "5[mm]"})
    solve(Model(put(("thickness",), "20[kg]", spec), check_units=False)).save(tmp_path / "old")
    assert Result.load(tmp_path / "old").value("T", [0.01, 0.005]) == pytest.approx(300)


# ---------------------------------------------------------------- frequencies, amounts, temperature steps

def test_a_frequency_is_not_an_angular_speed():
    assert problem("2.45[GHz]", "Hz") is None and problem("50[1/s]", "Hz") is None and problem("50", "Hz") is None
    for text in ("60[rpm]", "314[rad/s]"):
        level, message = problem(text, "Hz")
        assert level == "error" and "angular speed" in message


def test_an_angular_speed_divided_by_two_pi_is_a_frequency():
    spec = put(("physics",), [{"type": "electrostatics", "eps_r": 80, "loss": 10, "frequency": "speed/(2*pi)", "boundaries": {
        "left": {"type": "potential", "V": 10}, "right": {"type": "ground"}}}], put(("parameters", "speed"), "3000[rpm]"))
    assert faults(spec) == []
    spec["physics"][0]["frequency"] = "speed"
    assert [f[0] for f in faults(spec)] == ["error"]


def test_a_model_that_counts_kilograms_gets_one_warning():
    laws = ["-k1*c", "-0.1[L/(mg*s)]*c^2", "-k1*c*exp(-c/5[mg/L])", "-k1*c/(1 + c/3[g/L])"]
    for law in laws:
        spec = put((*LEFT, "c"), "5[mg/L]", put(("physics", 0, "species", "c", "R"), law, SPECIES))
        spec["physics"].append({"type": "heat", "Q": "dH*k1*c", "boundaries": {"left": {"type": "temperature", "T": 300}}})
        assert [(f[0], f[1]) for f in faults(spec)] == [("warning", (*LEFT, "c"))], law
    spec = put((*LEFT, "c"), "5[mmol/L]", spec)                     # in mol the heat per kilogram lacks a molar mass
    assert ("warning", ("physics", 1, "Q")) in [(f[0], f[1]) for f in faults(spec)]


def test_an_activation_energy_per_kilogram_is_refused():
    solid = [{"type": "solid", "relax_g": [0.3], "relax_tau": [5], "shift": "arrhenius", "Ea": "50[kJ/kg]",
              "boundaries": {"left": {"type": "fixed"}}}]
    with pytest.raises(ExprError, match="an energy per amount"):
        Model(put(("study",), {"type": "transient", "t_end": 1}, put(("physics",), solid)))


def test_the_rate_of_a_local_equation_can_be_in_anything():
    spec = put(("study",), {"type": "transient", "t_end": 5}, put(("physics",), [
        {"type": "state", "field": "nB", "rate": "0.5[mol/(m^3*s)]*exp(-nB/3[mol/m^3])", "initial": {"nB": 0}},
        {"type": "heat", "Q": "80[kJ/mol]*rate_nB", "boundaries": {"left": {"type": "temperature", "T": 300}}}]))
    assert faults(spec) == []


@pytest.mark.parametrize("unit", ["m/0", "km^999", "10^400*m"])
def test_a_unit_that_cannot_be_worked_out_is_one_fault_among_others(unit):
    spec = put(WALL, "5[kg]", put(FLUX, f"5[{unit}]"))
    assert {f[1] for f in faults(spec)} == {FLUX, WALL}
    with pytest.raises(ExprError):
        Model(put(WIDTH, f"5[{unit}]"))


def test_a_model_file_is_read_as_utf8_whatever_the_system_uses(tmp_path):
    file = tmp_path / "m.yaml"
    file.write_text('geometry: {template: rectangle}\nmesh: {h: "500[\u00b5m]"}\nT_ref: "20[\u00b0C]"\n', encoding="utf-8")
    code = ("import sys, locale; from concursus.model import Model, load_spec; m = Model.load(sys.argv[1]); m.save(sys.argv[2]); "
            "assert load_spec(sys.argv[2])['mesh']['h'] == '500[\\u00b5m]'")
    env = {**os.environ, "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0", "LC_ALL": "C"}
    subprocess.run([sys.executable, "-c", code, str(file), str(tmp_path / "copy.yaml")], check=True, env=env,
                   cwd=os.path.dirname(os.path.dirname(dimensions.__file__)))


def test_a_temperature_step_does_not_count_from_absolute_zero():
    c2 = next(p for p in PHYSICS["solid"].params if p.name == "C2")
    assert c2.measure == "difference"
    assert problem("51.6[K]", "K", difference=True) is None and problem("51.6", "K", difference=True) is None
    level, message = problem("51.6[degC]", "K", difference=True)
    assert level == "error" and "51.6[K]" in message


def test_amounts_may_be_counted_in_kilograms_but_not_mixed():
    bed = {"geometry": {"template": "line"}, "physics": [{"type": "packed_bed", "velocity": ["1[mm/s]"], "qm": 0.1, "b": 2,
           "boundaries": {"left": {"type": "inflow", "c_in": "5[mg/L]"}}}]}
    found = [f for f in faults(bed) if "counts mass" in f[2]]
    assert [f[0] for f in found] == ["warning"] and "molar mass" in found[0][2]
    Model(bed)
    bed["physics"][0]["boundaries"]["left"]["c_in"] = "5[mg/L]/0.18[kg/mol]"
    assert not [f for f in faults(bed) if "mass" in f[2]]
    bed["physics"][0].update(qm="2[mmol/g]")
    bed["physics"][0]["boundaries"]["left"]["c_in"] = "5[mg/L]"
    found = [f for f in faults(bed) if "counts mass" in f[2]]
    assert [f[0] for f in found] == ["error"] and "physics.0.qm counts moles with 2[mmol/g]" in found[0][2]


def test_subtracting_a_temperature_in_degrees_can_be_read():
    names = {"T": 300.0}.__getitem__
    for text, value in (("30[degC]-20[degC]", 10), ("T -20[degC]", 6.85), ("(T)-20[degC]", 6.85), ("-20[degC]", 253.15),
                        ("2*-20[degC]", 506.3), ("max(1, -20[degC])", 253.15), ("30[°C] - 5[K]", 298.15),
                        ("if(T > 0 and -20[degC] < T, 1, 0)", 1), ("if(T > 0 and -20[degC] > T, 1, 0)", 0)):
        assert evaluate(text, names) == pytest.approx(value)


def test_units_are_read_and_spelled_however_they_are_typed():
    for text, spelled in (("W / m^2", "W/m^2"), ("W/( m K )", "W/(m*K)"), ("N * m", "N*m"), ("m ^ 2", "m^2"), ("kg m^-3", "kg*m^-3"),
                          ("m\u00b2 / s", "m^2/s"), ("m*1e3", "m*1e3"), ("mol / (m3 s)", "mol/(m^3*s)")):
        assert units.shown(text) == spelled and units.read(spelled) == units.read(text)
    assert units.read("m^-(1/2)") == units.read("m^-0.5")
    assert units.offered("mol/m3", "mg/L")[-1] == "mg/L" and units.offered("W/(m2 K)", "W/(m2 K)").count("W/(m^2*K)") == 1


# ---------------------------------------------------------------- the settings themselves

def every_param():
    for t, cls in PHYSICS.items():
        yield from ((f"{t}.{p.name}", p) for p in cls.params)
        yield from ((f"{t}/{b.name}.{p.name}", p) for b in cls.bcs for p in b.params)
    for name in ("TOP", "GEOMETRY", "MESH", "MATERIAL"):
        yield from ((f"{name}.{p.name}", p) for p in getattr(schema, name))
    for kind in schema.STUDY_TYPES:
        yield from ((f"study.{p.name}", p) for p in schema.study_params(kind))
    for template in schema.TEMPLATES:
        yield from ((f"{template}.{p.name}", p) for p in schema.geometry_params(template))


def test_every_setting_has_a_unit_that_can_be_checked():
    for name, p in every_param():
        assert p.measure in ("", "any", "difference"), name
        if units.dimension(p.unit) is None:
            assert p.name == "Kf", f"{name} is in {p.unit!r}, which cannot be read"
        elif p.kind in ("expr", "vector") and p.measure != "any":
            reader = Names({"parameters": {}})
            for value in p.default if isinstance(p.default, (list, tuple)) else [p.default]:
                assert problem(value, p.unit, reader, p.measure == "difference") is None, name


def test_every_solved_and_derived_quantity_has_a_unit_that_can_be_read():
    for name in EXAMPLES:
        model = Model(example(name))
        for quantity, words in model.derived_names().items():
            if words.endswith(")"):
                unit = words.rpartition(" (")[2][:-1]
                assert units.dimension(unit) is not None or " " in unit, f"{name}: {quantity} is in {unit!r}"


def test_the_check_takes_any_nonsense():
    for junk in (None, 5, "x", [], [None], {"a": None}, {"a": [1, {"b": None}]}, {"left": 5}, [[1]]):
        for path in (("geometry",), ("geometry", "params"), ("parameters",), ("materials",), ("mesh",), ("study",), ("study", "steps"),
                     ("physics",), ("physics", 0), ("physics", 0, "boundaries"), ("physics", 0, "boundaries", "left"), FLUX,
                     ("physics", 0, "initial"), ("physics", 0, "per_domain"), ("outputs",), ("plots",), ("sweeps",), ("sweeps", "a")):
            spec = put(path, junk)
            assert isinstance(check(spec), list)
            assert not any("could not be checked fully" in p.message and p.path == ("units",) for p in validate(spec))


def test_the_check_is_quick():
    """It runs on every keystroke in the window and once for every model of a fit."""
    import time
    spec = example("adsorption_column") if "adsorption_column" in EXAMPLES else example(next(iter(EXAMPLES)))
    model = Model(spec)
    t = time.perf_counter()
    for _ in range(10):
        dimensions.check(spec, model)
    assert time.perf_counter() - t < 1


def test_a_sweep_over_a_temperature_step_does_not_count_from_absolute_zero():
    """It ran at 313 K in place of 40 K, while the same value was refused beside the setting itself."""
    spec = {"geometry": {"template": "rectangle", "params": {"W": "10[mm]", "H": "10[mm]"}},
            "physics": [{"type": "solid", "E": "1[GPa]", "nu": 0.3, "relax_g": [0.3], "relax_tau": ["5[s]"], "shift": "wlf",
                         "C1": 17.4, "C2": "51.6[K]", "T_shift": "100[degC]"}]}
    assert dimensions.is_difference(spec, "physics.0.C2") and not dimensions.is_difference(spec, "physics.0.T_shift")

    def swept(name, values):
        return [f for f in faults({**spec, "sweeps": {"s1": {"parameters": {name: values}}}}) if f[0] == "error"]
    assert swept("physics.0.C2", "40[degC]:60[degC]:3") and swept("physics.0.C2", "40[degC], 60[degC]")
    assert not swept("physics.0.C2", "40[K]:60[K]:3") and not swept("physics.0.C2", "40:60:3")
    assert not swept("physics.0.T_shift", "90[degC]:110[degC]:3")
