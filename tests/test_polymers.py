"""Viscoelastic and nearly incompressible solids, and the command that fits their constants."""
import json

import numpy as np
import pytest

from concursus import relaxfit as R
from concursus.cli import main
from concursus.expr import ExprError
from concursus.model import Model
from concursus.solver import SolveError, solve
from concursus.yamlio import load

TIMES = np.logspace(-8, 8, 49)
SHARES = np.exp(-(np.log10(TIMES) / 3.5) ** 2)
TRUE = R.Prony(2e9, 0.99 * SHARES / SHARES.sum(), TIMES)
TR, C1, C2 = 333.15, 12.0, 60.0
SQUARE = {"geometry": {"template": "rectangle", "params": {"W": 1, "H": 1}}, "mesh": {"h": 0.5}}
PULL = {"left": {"type": "roller"}, "bottom": {"type": "roller"}, "right": {"type": "displacement", "u": ["0.01", ""]}}


def log_a(T):
    return -C1 * (T - TR) / (C2 + T - TR)


def table(path, kind, noise=0.01, temperatures=np.arange(313.15, 374, 7.5), M="E", seed=1):
    rng, rows = np.random.default_rng(seed), []
    for T in temperatures:
        x = np.logspace(-1, 2, 13)
        y = TRUE.at(kind, x * 2 * np.pi * 10 ** log_a(T) if kind == "frequency" else x / 10 ** log_a(T))
        y = y * (1 + noise * rng.standard_normal(y.shape)) / 1e6
        rows += [",".join(f"{v:.8g}" for v in (a, *b, T - 273.15)) for a, b in zip(x, y)]
    head = f"f [Hz],{M}' [MPa],{M}'' [MPa],T [degC]" if kind == "frequency" else f"t [s],{M} [MPa],T [degC]"
    path.write_text("\n".join([head, *rows]) + "\n")
    return str(path)


@pytest.mark.parametrize("kind", ["frequency", "time"])
def test_the_material_behind_the_data_is_found(tmp_path, kind):
    f = R.fit(R.read(table(tmp_path / "d.csv", kind)), ref=TR)
    assert f.shift.form == "wlf"
    assert f.error.max() < 0.015
    near = f.shift.T > 330
    assert np.abs(f.shift.log_aT - log_a(f.shift.T))[near].max() < 0.05
    # the coldest shift can be uncertain, and then says so
    assert (np.abs(f.shift.log_aT - log_a(f.shift.T)) < 4 * f.shift.sd + 0.05).all()
    t = np.logspace(-4, 4, 30)
    assert np.abs(f.prony.relaxation(t) / TRUE.relaxation(t) - 1).max() < 0.05


def test_storage_and_loss_that_cannot_belong_together_are_reported(tmp_path):
    w = np.logspace(-3, 3, 40)
    s, l = TRUE.dynamic(w)
    f = R.fit(R.Data("frequency", "E", w, np.stack([s, 2 * l], -1)))
    assert any("contradict each other" in v for v in R.verdict(f))
    good = R.fit(R.Data("frequency", "E", w, np.stack([s, l], -1)))
    assert not any("contradict" in v or "poor" in v for v in R.verdict(good))
    assert R.fit(R.Data("frequency", "E", w, np.stack([s, 2 * l], -1)), use="storage").error[0] < 0.02


@pytest.mark.parametrize("nu", [0.0, 0.35, 0.499, 0.5])
def test_shear_from_tension_keeps_the_bulk_modulus(nu):
    """9 K G/(3 K + G) has to give the tensile data back, at every frequency."""
    g = R.to_shear(TRUE, nu)
    w = np.logspace(-9, 9, 37)
    G = (lambda sl: sl[0] + 1j * sl[1])(g.dynamic(w))
    E = 3 * G if nu == 0.5 else (lambda K: 9 * K * G / (3 * K + G))(TRUE.M0 / (3 * (1 - 2 * nu)))
    s, l = TRUE.dynamic(w)
    assert np.abs(E / (s + 1j * l) - 1).max() < 1e-9


def test_a_fit_goes_into_a_model_that_gives_the_data_back(tmp_path):
    data = tmp_path / "d.csv"
    t = np.logspace(-1, 3, 25)
    P = R.Prony(1e9, np.array([0.4, 0.3]), np.array([1.0, 100.0]))
    data.write_text("t [s],E [MPa]\n" + "\n".join(f"{a:.8g},{b / 1e6:.8g}" for a, b in zip(t, P.relaxation(t))))
    model = tmp_path / "m.yaml"
    model.write_text("""geometry: {template: rectangle, params: {W: 1, H: 1}}
mesh: {h: 0.5}
physics:
  - type: solid    # the sample
    plane: stress
    shift: wlf
    C1: 5
    boundaries:
      left: {type: roller}
      bottom: {type: roller}
      right: {type: displacement, u: ["0.01", ""]}
study: {type: transient, times: [1, 30, 1000], tol: 1e-5}
""")
    assert not main(["relaxation", str(data), "--nu", "0.38", "--into", str(model), "-o", str(tmp_path / "out")])
    text = model.read_text()
    assert "# the sample" in text and load(text)["physics"][0]["nu"] == 0.38
    assert {p.name for p in (tmp_path / "out").iterdir()} == {"relaxation.json", "relaxation.csv", "relaxation_curve.csv",
                                                              "relaxation.png"}
    assert load(text)["physics"][0]["C1"] == 5          # data at one temperature leave the shift alone
    r = solve({**load(text), "T_ref": 293.15})
    for i, at in enumerate((1.0, 30.0, 1000.0)):
        assert r.at(i + 1).value("sxx", [0.5, 0.5]) == pytest.approx(0.01 * float(P.relaxation(at)), rel=0.01)


def test_a_new_shift_replaces_the_old_one(tmp_path):
    model = tmp_path / "m.yaml"
    model.write_text("physics:\n  - {type: solid, shift: custom, aT: 2}\n")
    assert not main(["relaxation", table(tmp_path / "d.csv", "frequency"), "--nu", "0.4", "--ref", "60[degC]", "--into", str(model)])
    solid = load(model.read_text())["physics"][0]
    assert solid["shift"] == "wlf" and "aT" not in solid
    assert solid["C1"] == pytest.approx(12, rel=0.03) and solid["T_shift"] == pytest.approx(TR)


def test_shifts_that_follow_no_formula_become_straight_lines(tmp_path):
    s = R.Shift(np.array([300.0, 310.0, 320.0, 330.0]), np.array([2.0, 0.0, -4.0, -4.5]), 310.0, np.zeros(4))
    from concursus.expr import numeric
    aT = s.settings()["aT"]
    for T, want in ((300.0, 2.0), (315.0, -2.0), (330.0, -4.5), (340.0, -5.0)):
        assert numeric(aT, {"T": T}) == pytest.approx(10 ** want, rel=1e-4)


@pytest.mark.parametrize("head, row, words", [
    ("t,E [MPa]", "1,2", "needs its unit"), ("t [s],q [MPa]", "1,2", "needs the columns"),
    ("f [Hz],E' [MPa]", "1,2", "needs the columns")])
def test_tables_that_cannot_be_read_say_what_is_missing(tmp_path, head, row, words):
    (tmp_path / "d.csv").write_text("\n".join([head] + [row] * 5))
    with pytest.raises(ExprError, match=words):
        R.read(tmp_path / "d.csv")


def test_rows_without_numbers_are_left_out_and_named(tmp_path):
    (tmp_path / "d.csv").write_text("t [s],G [kPa]\n1,5\n2,4\nx,1\n3,3.5\n4,-1\n5,3\n")
    d = R.read(tmp_path / "d.csv")
    assert len(d) == 4 and len(d.skipped) == 2 and d.modulus == "G" and d.y[0, 0] == 5e3


# ---------------------------------------------------------------- the solid itself
def solid(**more):
    study = more.pop("study", {"type": "stationary"})
    mat = more.pop("mat", {"E": 1e9, "nu": 0.35})
    return {**SQUARE, "materials": {"domain": mat}, "study": study,
            "physics": [{"type": "solid", "boundaries": PULL, **more}]}


@pytest.mark.parametrize("more, words", [
    ({"relax_g": [0.3, 0.2], "relax_tau": [1]}, "relax_g has 2 values"),
    ({"large": True, "incompressible": True}, "cannot be combined"),
    ({"relax_g": [0.3], "relax_tau": [1], "study": {"type": "modes", "n": 2}}, "without relaxation")])
def test_what_does_not_go_together_stops(more, words):
    with pytest.raises((ExprError, SolveError), match=words):
        solve(solid(**more))


def test_the_check_warns_about_doubtful_materials():
    def said(**more):
        return " ".join(Model(solid(**more)).warnings())
    transient = {"type": "transient", "times": [1]}
    assert "relax_g" in said(relax_g=[0.7, 0.6], relax_tau=[1, 2], study=transient)
    assert "incompressible" in said(mat={"E": 1e6, "nu": 0.499})
    assert "incompressible" not in said(mat={"E": 1e6, "nu": 0.499}, incompressible=True)


def test_two_polymers_side_by_side_each_relax_at_their_own_pace():
    """Two strips pulled by the same strain: each carries what it would carry alone."""
    spec = {"geometry": {"template": "bilayer_beam", "params": {"L": 1, "h1": 0.5, "h2": 0.5}}, "mesh": {"h": 0.5},
            "materials": {d: {"E": 1e9, "nu": 0.0} for d in ("bottom_layer", "top_layer")},
            "study": {"type": "transient", "times": [10.0], "tol": 1e-5}}
    held = {"left": {"type": "roller"}, "right": {"type": "displacement", "u": ["0.01", ""]},
            "bottom": {"type": "roller"}}
    r = solve({**spec, "physics": [{"type": "solid", "plane": "stress", "relax_g": [0.5], "relax_tau": [10],
                                    "per_domain": {"top_layer": {"relax_tau": [1000]}}, "boundaries": held}]})
    low, high = r.value("sxx", [0.5, 0.25]), r.value("sxx", [0.5, 0.75])
    # nu = 0: K = E/3 and G = E/2, so the tension is not simply proportional to G
    from concursus.verification.viscoelastic import Poly, _step
    for got, tau in ((low, 10.0), (high, 1000.0)):
        N, D = 0.5e9 * Poly([0.5 / tau, 1.0]), Poly([1 / tau, 1.0])
        K = 1e9 / 3
        assert got == pytest.approx(0.01 * float(_step(9 * K * N, 3 * K * D + N)(10.0)), rel=2e-3)


def test_a_block_that_collapses_says_so():
    r = solve({"geometry": {"template": "box", "params": {"Lx": 1, "Ly": 1, "Lz": 1}}, "mesh": {"h": 1.0},
               "materials": {"domain": {"E": 1e6, "nu": 0.45}}, "parameters": {"d": 0.7},
               "physics": [{"type": "solid", "large": True, "boundaries": {
                   "left": {"type": "roller"}, "front": {"type": "roller"}, "bottom": {"type": "roller"},
                   "right": {"type": "displacement", "u": ["d", "", ""]}}}],
               "study": {"type": "stationary", "ramp": {"d": [0.175, 0.35, 0.525]}}})
    assert any("squeezed" in w for w in r.warnings)


def test_a_part_that_only_moves_stays_free_of_stress():
    r = solve(solid(relax_g=[0.4], relax_tau=[5], study={"type": "transient", "times": [10.0]},
                    boundaries={b: {"type": "displacement", "u": ["0.01*t", "0"]} for b in ("left", "right")}))
    assert abs(r.value("sxx", [0.5, 0.5])) < 1.0


def test_terms_far_faster_than_the_test_do_no_harm_on_curved_edges():
    """Terms that let go within the first step once stopped the run, or cut it into thousands of steps. In the end the
    plate has to be the elastic one with what is left of the stiffness."""
    K, G = 1e9 / (3 * (1 - 2 * 0.38)), 1e9 / (2 * 1.38)
    left = 0.1 * G
    plate = {"geometry": {"template": "plate_hole", "params": {"W": 0.4, "H": 0.4, "R": 0.1}}, "mesh": {"h": 0.1}}
    pull = {"sym_x": {"type": "roller"}, "sym_y": {"type": "roller"}, "right": {"type": "traction", "f": ["1e5", "0"]}}
    r = solve({**plate, "materials": {"domain": {"E": 1e9, "nu": 0.38}},
               "physics": [{"type": "solid", "boundaries": pull, "relax_g": [0.1, 0.2, 0.2, 0.2, 0.2],
                            "relax_tau": [1e-9, 1e-7, 1e-5, 1e-3, 1.0]}],
               "study": {"type": "transient", "times": [1.0, 200.0]}})
    assert r.steps < 300
    e = solve({**plate, "materials": {"domain": {"E": 9 * K * left / (3 * K + left), "nu": (3 * K - 2 * left) / (6 * K + 2 * left)}},
               "physics": [{"type": "solid", "boundaries": pull, "incompressible": True}]})
    for at in ([0.0, 0.1], [0.2, 0.2]):
        assert r.value("ux", [0.4, 0.2]) == pytest.approx(e.value("ux", [0.4, 0.2]), rel=1e-4)
        assert r.value("sxx", at) == pytest.approx(e.value("sxx", at), rel=0.01)


def test_the_lists_of_quantities_leave_out_the_memory():
    m = Model(solid(relax_g=[0.3], relax_tau=[1], study={"type": "transient", "times": [1]}))
    assert not any(q.startswith("relaxed_") for q in m.derived_names())


def test_a_flexed_block_warms_itself():
    """Pulled and held without losing heat: in the end all the work the stress lost has become warmth."""
    G, K, share, gamma = 1e9 / 2.7, 1e9 / 0.9, 0.6, 0.02
    sheared = {s: {"type": "displacement", "u": [f"{gamma}*y", "0"]} for s in ("left", "right", "top", "bottom")}
    r = solve({**SQUARE, "materials": {"domain": {"E": 1e9, "nu": 0.35, "k": 0.2, "rho": 1000, "cp": 1500}},
               "study": {"type": "transient", "times": [200.0], "tol": 1e-5},
               "physics": [{"type": "solid", "boundaries": sheared, "relax_g": [share], "relax_tau": [10]},
                           {"type": "heat", "Q": "Q_visc", "initial": {"T": 293.15}}]})
    assert r.value("T", [0.4, 0.6]) - 293.15 == pytest.approx(share * G * gamma ** 2 / 2 / 1.5e6, rel=2e-3)
