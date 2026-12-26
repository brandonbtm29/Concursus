"""Porous particles in a column, and isotherms fitted to batch data."""
import json
import math

import numpy as np
import pytest

from concursus import Model, solve
from concursus import isofit as I
from concursus.cli import main
from concursus.expr import ExprError
from concursus.isotherms import FORMS
from concursus.isotherms import loading as on_list
from concursus.yamlio import load

BED = {"type": "porous_bed", "eps": 0.4, "D_L": 1e-6, "R_p": 2.5e-4, "rho_p": 800, "eps_p": 0.5, "D_p": 5e-10, "k_f": 5e-5,
       "isotherm": "linear", "KH": 0.01}
TIMES = [150.0, 300.0, 500.0]


def column(c_in, **extra):
    return solve({"geometry": {"template": "line", "params": {"L": 0.05}}, "mesh": {"h": 1e-3},
                  "physics": [{**BED, "velocity": [1e-3], **extra, "boundaries": {"left": {"type": "inflow", "c_in": c_in}}}],
                  "study": {"type": "transient", "times": TIMES, "tol": 1e-4}})


def test_a_loaded_column_washes_out_as_the_mirror_of_breakthrough():
    up, down = column(1.0), column(0.0, cp_start=1.0, initial={"c": 1.0})
    assert down.at(0).value("held_c", 0.02) == pytest.approx(0.4 + 0.6 * (0.5 + 800 * 0.01))
    for i in (1, 2, 3):
        assert down.at(i).value("c", 0.05) == pytest.approx(1 - up.at(i).value("c", 0.05), abs=1e-3)
    assert abs(down.balance()["c"]["gap"]) < 1e-4


def test_a_bed_in_two_dimensions_with_even_flow_is_the_one_dimensional_bed():
    flat = solve({"geometry": {"template": "cylinder_axi", "params": {"R": 4e-3, "L": 0.05}}, "mesh": {"h": 2.5e-3},
                  "physics": [{**BED, "velocity": ["0", "1e-3"], "boundaries": {"inlet": {"type": "inflow", "c_in": 1.0}}}],
                  "study": {"type": "transient", "times": TIMES[:2], "tol": 3e-4}})
    line = column(1.0)
    for i in (1, 2):
        for z in (0.025, 0.05):
            assert flat.at(i).value("c", [1e-3, z]) == pytest.approx(line.at(i).value("c", z), abs=3e-3)
            assert flat.value("q_c", [1e-3, z]) == pytest.approx(line.value("q_c", z), abs=3e-5)
    assert abs(flat.balance()["c"]["gap"]) < 1e-4


def test_asking_for_the_iterative_solver_still_solves_porous_particles(monkeypatch):
    plain = column(1.0).at(2).value("c", 0.05)
    monkeypatch.setenv("CONCURSUS_LINEAR", "iterative")
    r = column(1.0)
    assert r.at(2).value("c", 0.05) == pytest.approx(plain, rel=1e-9) and not r.system.iterative


def test_pictures_nobody_asked_for_leave_out_the_points_along_the_radius():
    m = Model({"geometry": {"template": "line", "params": {"L": 0.05}}, "physics": [{**BED, "velocity": [1e-3]}]})
    assert m.shown_fields() == ["c", "q_c", "cp_c"]


def test_particles_must_name_a_domain_of_the_bed():
    with pytest.raises(ExprError, match="particles_in"):
        Model({"geometry": {"template": "line", "params": {"L": 0.05}}, "physics": [{**BED, "particles_in": "sand"}]})


# ---- fitting
C = np.array([0.5, 2, 5, 15, 50, 150, 400.0])
NOISE = np.array([1.03, 0.98, 1.02, 0.96, 1.01, 1.04, 0.97])


def loading(name, c, p):
    return on_list(name, c, [p[k] for k in FORMS[name].params])


def write(path, q, head="Ce [ug/L],q [mg/g]"):
    path.write_text(head + "\n" + "\n".join(f"{a:.8g},{b:.8g}" for a, b in zip(C, q)) + "\n")
    return str(path)


@pytest.mark.parametrize("name, p", [("langmuir", {"qm": 40.0, "b": 0.03}), ("freundlich", {"Kf": 5.0, "nf": 0.45})])
def test_the_isotherm_that_made_the_data_is_found_with_its_constants(tmp_path, name, p):
    rep = I.fit(I.read(write(tmp_path / "d.csv", loading(name, C, p) * NOISE)))
    assert rep.best.name == name
    for k, v in p.items():
        low, high = rep.best.interval[k]
        assert low < v < high and high / low < 1.5


def test_data_far_below_saturation_set_no_capacity_and_say_so(tmp_path):
    q = loading("langmuir", C / 1e4, {"qm": 40.0, "b": 0.03}) * NOISE
    rep = I.fit(I.read(write(tmp_path / "d.csv", q)), ["linear", "langmuir", "freundlich"])
    assert next(f for f in rep.fits if f.name == "langmuir").interval["qm"][1] is None
    assert rep.best.name == "linear" and "ruled out" in I.as_text(rep) + "ruled out" * (len(rep.as_good) > 1)


def test_samples_of_two_adsorbents_mixed_together_are_flagged(tmp_path):
    q = loading("langmuir", C, {"qm": 40.0, "b": 0.03}) * np.array([1, 9, 1, 9, 1, 9, 1])
    assert "No isotherm here follows these data" in I.as_text(I.fit(I.read(write(tmp_path / "d.csv", q)), ["linear", "langmuir"]))


def test_jars_that_all_started_alike_do_not_choose_an_isotherm():
    """Five draws from the same kind of jar rank the straight line first because it has one constant. Nothing in
    them speaks against the others, and here one of the others made the data."""
    q = np.array([0.043, 0.041, 0.045, 0.042, 0.044])
    dose, Ce = 10.0, (q / 0.06) ** (1 / 0.6)            # Freundlich, exponent 0.6
    rep = I.fit(I.Data(Ce * np.array([1.05, 0.96, 1.02, 0.95, 1.03]), q, Ce + dose * q, np.full(5, dose)))
    assert rep.best.name == "linear" and rep.best.weight > 0.99
    assert {"langmuir", "freundlich"} <= {f.name for f in rep.possible}
    text = " ".join(I.verdict(rep))
    assert "Not ruled out either" in text and "none of the others comes close" not in text
    assert "span only a factor of" in text and "other starting concentrations" in text


def test_a_wide_range_still_rules_out_the_straight_line():
    c = np.geomspace(0.02, 20, 9)
    q = loading("langmuir", c, {"qm": 2.0, "b": 0.8}) * np.array([1.03, 0.98, 1.01, 0.97, 1.02, 0.99, 1.03, 0.98, 1.0])
    rep = I.fit(I.Data(c, q))
    assert "linear" not in {f.name for f in rep.possible} and "langmuir" in {f.name for f in rep.possible}
    assert "span only" not in " ".join(I.verdict(rep))


def test_jars_are_fitted_through_their_mass_balance(tmp_path):
    p, C0, dose = {"qm": 25.0, "b": 0.6}, np.array([1, 2, 5, 10, 20, 40.0]), 0.25
    d = I.Data(np.ones(6), np.ones(6), C0, np.full(6, dose))
    Ce = I.predict_ce("langmuir", list(p.values()), d)
    assert C0 - Ce == pytest.approx(dose * loading("langmuir", Ce, p), rel=1e-8)
    text = "C0 (mg/L),Ce (mg/L),V (mL),m (mg)\n" + "\n".join(f"{a},{b:.10g},40,10" for a, b in zip(C0, Ce))
    (tmp_path / "jars.csv").write_text(text)
    f = next(f for f in I.fit(I.read(tmp_path / "jars.csv"), ["langmuir", "linear"], intervals=False).fits if f.name == "langmuir")
    # 40 mL and 10 mg are 0.25 g/L, so q comes out in mg/g
    assert f.params["qm"] == pytest.approx(25.0, rel=1e-5) and f.params["b"] == pytest.approx(0.6, rel=1e-5)


@pytest.mark.parametrize("name", list(FORMS))
def test_a_fit_goes_into_a_model_with_its_units(name):
    """The curve must be the same in the units of the data and in those of the model, in g and in mol."""
    p = {"KH": 3.0, "qm": 40.0, "b": 0.03, "Kf": 5.0, "nf": 0.45, "m": 0.7, "qm2": 90.0, "b2": 0.001}
    p = {k: p[k] for k in FORMS[name].params}
    d = I.Data(C, loading(name, C, p), c_unit="ug/L", q_unit="mg/g")
    for M in (None, 250.0):
        fc, fq, _ = I.to_model(d, M)
        values = I.model_values(name, p, fc, fq)
        c, q = C * 1e-3 / (M or 1), loading(name, C, p) / (M or 1)          # g/m3 and g/kg, or mol/m3 and mol/kg
        assert loading(name, c, values) == pytest.approx(q, rel=1e-9)


def test_cli_fits_and_writes_into_a_model(tmp_path, capsys):
    data = write(tmp_path / "d.csv", loading("freundlich", C, {"Kf": 5.0, "nf": 0.45}) * NOISE)
    model = tmp_path / "m.yaml"
    assert not main(["new", "adsorption_column", "-o", str(model)])
    before = load(model.read_text())
    capsys.readouterr()
    assert not main(["isotherm", data, "--forms", "langmuir,freundlich", "--into", str(model), "--molar-mass", "200", "--json",
                     "-o", str(tmp_path / "out")])
    info = json.loads(capsys.readouterr().out)
    assert info["fits"][0]["isotherm"] == "freundlich"
    after = load(model.read_text())
    bed = after["physics"][0]
    assert bed["isotherm"] == "freundlich" and "qm" not in bed
    kf = info["fits"][0]["parameters"]["Kf"]["value"]
    assert bed["Kf"] == pytest.approx(kf * (200 * 1000) ** bed["nf"] / 200, rel=1e-6)
    for d in (before, after):
        for k in ("isotherm", "qm", "b", "Kf", "nf"):
            d["physics"][0].pop(k, None)
    assert before == after
    assert {p.name for p in (tmp_path / "out").iterdir()} == {"isotherms.json", "isotherms.csv", "isotherms.png"}


@pytest.mark.parametrize("text, says", [("a,b\n1,2\n2,3\n3,4\n", "columns Ce and q"), ("Ce,q\n1,2\n2,3\n", "at least three")])
def test_tables_it_cannot_use_are_refused_in_words(tmp_path, capsys, text, says):
    (tmp_path / "d.csv").write_text(text)
    assert main(["isotherm", str(tmp_path / "d.csv")])
    assert says in capsys.readouterr().err


def test_the_example_column_holds_what_its_isotherm_says():
    from concursus.examples import example
    spec = example("adsorption_column")
    spec.pop("plots", None)
    spec["mesh"] = {"h": "1[mm]"}
    out = solve(spec).outputs()
    assert out["loading"] == pytest.approx(out["capacity_at_feed"], rel=1e-3) == pytest.approx(0.4 * 4 / 5, rel=1e-3)
    assert out["EBCT_min"] == pytest.approx(math.pi * 25 * 50 / 1000 / 2)


def test_the_example_jar_takes_up_what_the_liquid_loses():
    from concursus.examples import example
    spec = example("adsorption_jar")
    spec.pop("plots", None)
    out = solve(spec).outputs()
    pores = 0.6 * out["c_left"] / 800                               # held in the pore liquid, not adsorbed
    assert out["loading"] + pores == pytest.approx(out["loading_from_the_liquid"], rel=2e-3)
    assert 0.05 < out["left_over"] < 0.5


@pytest.mark.parametrize("isotherm", [{"isotherm": "freundlich", "Kf": 0.02, "nf": 0.3},
                                      {"isotherm": "sips", "qm": 0.02, "b": 1.0, "m": 0.4}])
def test_a_jar_gives_the_same_curve_in_any_unit(isotherm):
    """The rounding of a steep isotherm near zero has to follow what the jar starts with: without a feed it was
    fixed at 1e-6 mol/m3, more than all there is in a jar at trace level."""
    left = []
    for unit in (1.0, 1e-8):
        spec = {"geometry": {"template": "line", "params": {"L": 0.01}}, "mesh": {"h": 0.01},
                "physics": [{"type": "porous_bed", "velocity": "none", "eps": 0.9999, "R_p": 3e-5, "rho_p": 800, "eps_p": 0.6,
                             "D_p": 1e-9, "k_f": 2e-5, "initial": {"c": unit}, **isotherm}],
                "study": {"type": "transient", "t_end": 7200}}
        bed = spec["physics"][0]
        if "Kf" in bed:
            bed["Kf"] = 10 * unit ** (1 - bed["nf"])
        else:
            bed.update(qm=10 * unit, b=1 / unit)
        left.append(solve(spec).value("c", 0.005) / unit)
    assert left[0] == pytest.approx(left[1], rel=1e-4) and left[0] < 0.9
