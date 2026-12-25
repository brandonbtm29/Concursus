"""What the desktop window needs from the solver side: progress, Stop with a partial result, validation
with the path of each fault, settings lists, and the plot additions."""
import copy
import json
import os

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pytest

from concursus import Model, plots, schema, solve
from concursus.examples import EXAMPLES, example
from concursus.expr import ExprError
from concursus.physics import PHYSICS
from concursus.physics.base import PARAM_KINDS
from concursus.results import Result
from concursus.solver import Cancelled
from concursus.validate import Problem, validate, validate_text

ROD = {"geometry": {"template": "line", "params": {"L": 0.1}},
       "materials": {"domain": {"k": 1, "rho": 1000, "cp": 1000}},
       "physics": [{"type": "heat", "initial": {"T": 300},
                    "boundaries": {"left": {"type": "temperature", "T": 400}}}],
       "study": {"type": "transient", "t_end": 600, "n_out": 12},
       "outputs": {"T_mid": {"kind": "point", "expr": "T", "at": [0.05]}}}
BOX = {"geometry": {"template": "box", "params": {"Lx": 1, "Ly": 1, "Lz": 1}}, "mesh": {"h": 0.5},
       "materials": {"domain": {"k": 1, "rho": 1, "cp": 1}},
       "physics": [{"type": "heat", "initial": {"T": 300}, "boundaries": {"left": {"type": "temperature", "T": 400}}}],
       "study": {"type": "transient", "t_end": 0.2, "n_out": 3}}


@pytest.fixture(scope="module", autouse=True)
def window_tests_can_follow():
    """These tests draw without a screen. A window test later in the same run switches matplotlib to Qt, which
    it refuses once drawing has started unless a Qt application exists, so one is made here when Qt is installed."""
    yield
    try:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6 import QtWidgets
        window_tests_can_follow.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    except Exception:                                           # noqa: BLE001
        pass


def run(spec, stop=None):
    calls = []
    return solve(Model(spec), progress=lambda f, text: calls.append((f, text)), stop=stop), calls


def in_order(calls):
    fractions = [f for f, _ in calls]
    assert all(0.0 <= f <= 1.0 for f in fractions)
    assert all(b >= a for a, b in zip(fractions, fractions[1:])), "the fraction went backwards"
    assert fractions[-1] == 1.0
    assert all(isinstance(text, str) and text for _, text in calls)


@pytest.fixture(scope="module")
def rod():
    return run(ROD)


@pytest.fixture(scope="module")
def sink():
    spec = example("heat_sink")
    spec.pop("plots")
    return run(spec)


@pytest.fixture(scope="module")
def box():
    return solve(Model(BOX))


# ---------------------------------------------------------------- progress

def test_progress_of_a_stationary_example(sink):
    _, calls = sink
    in_order(calls)
    assert any(text.startswith("iteration") for _, text in calls)


def test_progress_of_a_transient_run(rod):
    result, calls = rod
    in_order(calls)
    assert len(result.times) == 13 and not result.stopped
    assert any(text.endswith("of 600 s") and text.startswith("t = ") for _, text in calls)
    assert len(calls) < 400, "progress should not be reported for every tiny step"


def test_steps_share_the_range_and_a_ramp_is_counted():
    spec = {"geometry": {"template": "line", "params": {"L": 0.1}},
            "materials": {"domain": {"k": 1, "rho": 1000, "cp": 1000}}, "parameters": {"Th": 400},
            "physics": [{"type": "heat", "boundaries": {"left": {"type": "temperature", "T": "Th"},
                                                         "right": {"type": "temperature", "T": 300}}},
                        {"type": "species", "species": {"c": {"D": 1e-5}}, "velocity": "none", "initial": {"c": 0},
                         "boundaries": {"left": {"type": "concentration", "c": 1}}}],
            "study": {"steps": [{"type": "stationary", "physics": ["heat"], "ramp": {"Th": [320, 360]}},
                                {"type": "transient", "physics": ["species"], "t_end": 100, "n_out": 5}]}}
    model = Model(spec)
    calls = []
    solve(model, progress=lambda f, text: calls.append((f, text)))
    in_order(calls)
    assert all(f <= 0.5 for f, text in calls if text.startswith("step 1 of 2"))
    assert all(f >= 0.5 for f, text in calls if text.startswith("step 2 of 2"))
    assert any("ramp step 3 of 3" in text for _, text in calls)
    assert model.parameters["Th"] == 400


# ---------------------------------------------------------------- Stop

def test_stop_midway_keeps_what_was_stored(tmp_path):
    seen = []
    with pytest.raises(Cancelled) as caught:
        solve(Model(ROD), progress=lambda f, text: seen.append(f), stop=lambda: bool(seen) and seen[-1] >= 0.5)
    part = caught.value.result
    assert part is not None and part.stopped
    assert 2 <= len(part.times) < 13 and part.times[-1] < 600
    assert len(part.states) == len(part.times) and len(part.history["t"]) >= len(part.times)
    part.save(tmp_path / "stopped")
    info = json.loads((tmp_path / "stopped" / "summary.json").read_text())
    assert info["stopped"] is True and info["study"] == "transient" and len(info["outputs"]["T_mid"]) == len(part.times)
    again = Result.load(tmp_path / "stopped")
    assert again.stopped and again.times == part.times
    assert 300 < again.value("T", [0.0]) <= 400.0 + 1e-9
    for spec in ({"expr": "T"}, {"expr": "T", "time": 1}, {"kind": "history"}, {"kind": "point", "expr": "T", "at": [0.01]}):
        assert plots.make(again, spec).axes[0].lines


def test_stop_before_anything_is_stored(sink, tmp_path):
    spec = example("heat_sink")
    with pytest.raises(Cancelled) as caught:
        solve(Model(spec), stop=lambda: True)
    assert caught.value.result is None
    with pytest.raises(Cancelled) as caught:                 # a transient has its starting state by then
        solve(Model(ROD), stop=lambda: True)
    assert caught.value.result.times == [0.0] and caught.value.result.stopped
    done, _ = sink
    done.save(tmp_path / "done")
    assert json.loads((tmp_path / "done" / "summary.json").read_text())["stopped"] is False
    assert Result.load(tmp_path / "done").stopped is False


# ---------------------------------------------------------------- validation

@pytest.mark.parametrize("name", list(EXAMPLES))
def test_examples_have_no_errors(name):
    problems = validate(example(name))
    assert not [p for p in problems if p.level == "error"], problems
    assert all(isinstance(p, Problem) and p.level in ("error", "warning") for p in problems)


def change(name, fn):
    spec = example(name)
    fn(spec)
    return spec


BROKEN = {
    "unknown boundary name": (lambda: change("heat_sink", lambda s: s["physics"][0]["boundaries"].update(
        nowhere={"type": "temperature", "T": 300})), ("physics", 0, "boundaries", "nowhere")),
    "missing boundary value": (lambda: change("heat_sink", lambda s: s["physics"][0]["boundaries"]["surface"].pop("T_ext")),
                               ("physics", 0, "boundaries", "surface", "T_ext")),
    "missing value in a list of conditions": (lambda: change("t_mixer_reaction", lambda s: s["physics"][1]["boundaries"][
        "inlet1"][1].pop("c_in")), ("physics", 1, "boundaries", "inlet1", 1, "c_in")),
    "bad expression in a parameter": (lambda: change("heat_sink", lambda s: s["parameters"].update(P_chip="20*(")),
                                      ("parameters", "P_chip")),
    "unknown name in a parameter": (lambda: change("heat_sink", lambda s: s["parameters"].update(h_air="2*h_ar")),
                                    ("parameters", "h_air")),
    "unknown physics type": (lambda: change("heat_sink", lambda s: s["physics"][0].update(type="heet")),
                             ("physics", 0, "type")),
    "unknown template": (lambda: change("heat_sink", lambda s: s["geometry"].update(template="heat_sinc")),
                         ("geometry", "template")),
    "unknown dimension": (lambda: change("heat_sink", lambda s: s["geometry"]["params"].update(Wq="1[mm]")),
                          ("geometry", "params", "Wq")),
    "unknown plot kind": (lambda: change("heat_sink", lambda s: s["plots"].append({"kind": "contour", "expr": "T"})),
                          ("plots", 1, "kind")),
    "unknown material": (lambda: change("heat_sink", lambda s: s["materials"].update(chip="silicone")),
                         ("materials", "chip")),
    "paired sweep with unequal lengths": (lambda: change("heat_sink", lambda s: s.update(sweeps={"fins": {
        "parameters": {"P_chip": "10:20:3", "n": "4,6"}, "combine": "paired"}})), ("sweeps", "fins", "parameters")),
    "swept name that does not exist": (lambda: change("heat_sink", lambda s: s.update(sweeps={"fins": {
        "parameters": {"P_chp": "10:20:3"}}})), ("sweeps", "fins", "parameters", "P_chp")),
    "unknown section": (lambda: change("heat_sink", lambda s: s.update(studi={"type": "transient"})), ("studi",)),
    "unknown physics setting": (lambda: change("heat_sink", lambda s: s["physics"][0].update(QQ=1)), ("physics", 0, "QQ")),
    "unknown name in a physics setting": (lambda: change("heat_sink", lambda s: s["physics"][0]["per_domain"]["chip"].update(
        Q="P_chip/(Wc*Hc*dpth)")), ("physics", 0, "per_domain", "chip", "Q")),
    "unknown condition type": (lambda: change("heat_sink", lambda s: s["physics"][0]["boundaries"]["surface"].update(
        type="convect")), ("physics", 0, "boundaries", "surface", "type")),
    "unknown domain": (lambda: change("pipe_insulation", lambda s: s["physics"][0].update(domains=["fluidd"])),
                       ("physics", 0, "domains", 0)),
    "domain without a material": (lambda: change("heat_sink", lambda s: s["materials"].pop("chip")), ("materials", "chip")),
    "unknown study type": (lambda: change("packed_column", lambda s: s["study"]["steps"][1].update(type="transent")),
                           ("study", "steps", 1, "type")),
    "step with physics that is not there": (lambda: change("packed_column", lambda s: s["study"]["steps"][0].update(
        physics=["flo"])), ("study", "steps", 0, "physics", 0)),
    "unknown mesh region": (lambda: change("heat_sink", lambda s: s.update(mesh={"refine": {"chipp": "1[mm]"}})),
                            ("mesh", "refine", "chipp")),
    "unknown output kind": (lambda: change("heat_sink", lambda s: s["outputs"]["T_fin_tip"].update(kind="lowest")),
                            ("outputs", "T_fin_tip", "kind")),
    "output on a region that is not there": (lambda: change("heat_sink", lambda s: s["outputs"]["T_chip_max"].update(
        on="chipp")), ("outputs", "T_chip_max", "on")),
    "unknown name in an output": (lambda: change("heat_sink", lambda s: s["outputs"]["T_chip_max"].update(expr="TT")),
                                  ("outputs", "T_chip_max", "expr")),
    "starting value of a field that is not solved": (lambda: change("packed_column", lambda s: s["physics"][1][
        "initial"].update(cc=0)), ("physics", 1, "initial", "cc")),
}


@pytest.mark.parametrize("case", list(BROKEN))
def test_a_fault_is_found_at_its_path(case):
    build, path = BROKEN[case]
    errors = [p for p in validate(build()) if p.level == "error"]
    assert path in [p.path for p in errors], errors
    assert len(errors) == 1, f"one fault should give one error, not {errors}"
    message = errors[0].message
    assert message.lstrip("'")[0].isupper() and message[-1] in ".?" and "\n" not in message and "Traceback" not in message


def test_every_fault_is_collected_and_the_model_agrees():
    spec = example("heat_sink")
    spec["physics"][0]["boundaries"]["nowhere"] = {"type": "flux", "q": 1}
    spec["physics"][0]["boundaries"]["surface"] = {"type": "convection"}
    spec["materials"]["chip"] = "silicone"
    spec["plots"].append({"kind": "contour"})
    spec["mesh"] = {"hmax": 1}
    problems = validate(spec)
    paths = {p.path for p in problems if p.level == "error"}
    assert {("physics", 0, "boundaries", "nowhere"), ("physics", 0, "boundaries", "surface", "h"),
            ("physics", 0, "boundaries", "surface", "T_ext"), ("materials", "chip"), ("plots", 1, "kind")} <= paths
    assert [p.path for p in problems if p.level == "warning"] == [("mesh", "hmax")]
    with pytest.raises(ExprError):
        Model(spec)


def test_warnings_of_the_model_are_passed_on():
    spec = {"geometry": {"template": "rectangle"}, "materials": {"domain": {"E": 1e9, "nu": 0.3}},
            "physics": [{"type": "solid"}]}
    problems = validate(spec)
    assert [(p.path, p.level) for p in problems] == [(("physics", 0), "warning")]
    assert "nothing holds the part" in problems[0].message


def test_validate_never_raises_and_never_meshes(monkeypatch):
    import concursus.model as M
    monkeypatch.setattr(M, "generate_mesh", lambda *a, **k: pytest.fail("validate built a mesh"))
    junk = [None, 5, -1.5, "x", "", [], {}, [1], {"a": 1}, True, "3*(", {"type": "zzz"}]

    def paths(node, at=()):
        yield at
        for k, v in (node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ()):
            yield from paths(v, at + (k,))
    for name in ("busbar", "packed_column", "t_mixer_reaction"):
        base = example(name)
        for path in list(paths(base))[1:]:
            for value in junk:
                spec = copy.deepcopy(base)
                node = spec
                for k in path[:-1]:
                    node = node[k]
                node[path[-1]] = value
                problems = validate(spec)
                assert all(isinstance(p.path, tuple) and p.message for p in problems)
    assert validate("not a model")[0].path == () and validate(None)[0].level == "error"


def test_validate_text_gives_the_line_of_a_syntax_error():
    spec, problems = validate_text("name: x\n geometry: [")
    assert spec is None and len(problems) == 1 and problems[0].path == () and problems[0].line == 1
    assert validate_text("")[0] is None and validate_text("- a\n- b")[0] is None
    spec, problems = validate_text(EXAMPLES["heat_sink"]["file"].read_text())
    assert spec["name"].startswith("Finned") and not problems


def test_an_unknown_material_is_a_plain_error():
    with pytest.raises(ExprError) as caught:
        Model({"geometry": {"template": "rectangle"}, "materials": {"domain": "coper"}, "physics": [{"type": "heat"}]})
    assert "coper" in str(caught.value) and "copper" in str(caught.value) and "water" in str(caught.value)


def test_sweeps_is_a_section_the_solver_ignores():
    spec = example("heat_sink")
    spec["sweeps"] = {"fins": {"parameters": {"n": "4,6,8", "Hf": "10[mm]:30[mm]:3"}, "combine": "all", "keep": True}}
    assert not validate(spec)
    assert Model(spec).spec["sweeps"]["fins"]["combine"] == "all"


# ---------------------------------------------------------------- plots

def test_profile_time_picks_one_stored_time(rod):
    result, _ = rod
    spread = plots.make(result, {"expr": "T"}).axes[0].lines
    assert len(spread) == 8
    one = plots.make(result, {"expr": "T", "time": 3}).axes[0]
    assert len(one.lines) == 1 and "t = 2.5 min" in one.get_title()
    expected = result.at(3).line("T", [0.0], [0.1], 300)[1]
    assert np.allclose(one.lines[0].get_ydata(), expected)
    assert not np.allclose(one.lines[0].get_ydata(), result.at(-1).line("T", [0.0], [0.1], 300)[1])
    some = plots.make(result, {"expr": "T", "times": [0, 3, 12]}).axes[0].lines
    assert len(some) == 3 and np.allclose(some[1].get_ydata(), expected)
    assert len(plots.make(result, {"expr": "T", "time": -1}).axes[0].lines) == 1
    with pytest.raises(ExprError):
        plots.make(result, {"expr": "T", "time": 40})


def test_field_range_covers_all_stored_times(rod, sink):
    result, _ = rod
    result.at(4)
    lo, hi = plots.field_range(result, "T")
    assert result.index == 4, "the current state must be put back"
    each = [(result.at(i).minimum("T"), result.at(i).maximum("T")) for i in range(len(result.times))]
    assert lo == min(a for a, _ in each) and hi == max(b for _, b in each)
    assert hi == pytest.approx(400) and lo == pytest.approx(300, abs=1)
    steady, _ = sink
    assert plots.field_range(steady, "T") == (steady.minimum("T"), steady.maximum("T"))
    lo, hi = plots.field_range(steady, "T", "chip")
    assert lo > steady.minimum("T") and hi == steady.maximum("T")


def test_colour_limits_title_and_show(sink, box):
    steady, _ = sink
    ax = plots.make(steady, {"expr": "T", "vmin": 300, "vmax": "100[degC]", "title": "My view", "show": False}).axes[0]
    assert ax.collections[0].get_clim() == pytest.approx((300, 373.15)) and ax.get_title() == "My view"
    lo, hi = plots.field_range(box, "T")
    assert hi == pytest.approx(400) and lo < 301
    cut = plots.make(box, {"expr": "T", "kind": "slice", "time": 1, "vmin": lo, "vmax": hi}).axes[0]
    assert cut.collections[0].get_clim() == pytest.approx((lo, hi))
    free = plots.make(box, {"expr": "T", "kind": "slice", "time": 1}).axes[0]
    assert free.collections[0].get_clim() != pytest.approx((lo, hi))
    skin = plots.make(box, {"expr": "T", "kind": "surface", "time": 1, "vmin": lo, "vmax": 450, "title": "Skin"})
    assert skin.axes[1].get_ylim() == pytest.approx((lo, 450)) and skin.axes[0].get_title() == "Skin"


def test_point_plot_follows_a_value_over_time(rod, sink):
    result, _ = rod
    assert "point" in plots.KINDS
    line = plots.make(result, {"kind": "point", "expr": "T", "at": ["50[mm]"]}).axes[0].lines[0]
    assert len(line.get_xdata()) == len(result.times)
    assert np.allclose(line.get_ydata(), [result.at(i).value("T", [0.05]) for i in range(len(result.times))])
    steady, _ = sink
    assert len(plots.make(steady, {"kind": "point", "expr": "T", "at": [0.02, 0.002]}).axes[0].lines[0].get_xdata()) == 1
    with pytest.raises(ExprError):
        plots.make(result, {"kind": "point", "expr": "T"})
    with pytest.raises(ExprError):
        plots.make(result, {"kind": "point", "expr": "T", "at": [5.0]})


# ---------------------------------------------------------------- settings lists

def lists_of_params():
    out = {"top": schema.TOP, "geometry": schema.GEOMETRY, "mesh": schema.MESH, "output": schema.OUTPUT,
           "sweep": schema.SWEEP, "material": schema.MATERIAL, "physics common": schema.PHYSICS_COMMON}
    out.update({f"study {t}": schema.study_params(t) for t in schema.STUDY_TYPES})
    out.update({f"plot {k}": schema.plot_params(k) for k in schema.PLOT_KINDS})
    out.update({f"output {k}": schema.output_params(k) for k in schema.OUTPUT_KINDS})
    return out


def test_every_setting_is_described():
    for where, params in lists_of_params().items():
        names = [p.name for p in params]
        assert len(names) == len(set(names)), f"{where} lists a setting twice"
        for p in params:
            assert p.kind in PARAM_KINDS, (where, p.name, p.kind)
            assert p.label and p.help, (where, p.name)
            assert p.kind != "choice" or p.choices, (where, p.name)
            assert "\u2014" not in p.label + p.help
    for cls in PHYSICS.values():
        for p in [*cls.params, *(q for b in cls.bcs for q in b.params)]:
            assert p.kind in PARAM_KINDS, (cls.type, p.name, p.kind)
    assert tuple(schema.PLOT_KINDS) == plots.KINDS
    assert {"expr", "title", "kind", "show"} <= set(schema.keys(schema.plot_params("field")))
    assert schema.keys(schema.SWEEP) == ["combine", "keep"] and schema.SWEEP[0].choices == ("all", "paired")
    assert set(schema.STUDY_TYPES) == {"stationary", "transient", "modes"}
    assert schema.physics_params("heat")[:len(PHYSICS["heat"].params)] == PHYSICS["heat"].params
    assert schema.bc_types("heat") == PHYSICS["heat"].bcs and schema.physics_params("nothing") == []
    assert [p.name for p in schema.geometry_params("rectangle")] == ["W", "H"] and schema.geometry_params("nothing") == []


@pytest.mark.parametrize("name", list(EXAMPLES))
def test_the_lists_cover_every_key_an_example_uses(name):
    spec = example(name)
    sections = {"geometry", "mesh", "parameters", "materials", "physics", "study", "outputs", "plots", "sweeps"}
    missing = [("top", k) for k in spec if k not in sections and k not in schema.keys(schema.TOP)]

    def need(where, used, params, also=()):
        known = set(schema.keys(params)) | set(also)
        missing.extend((where, k) for k in used if k not in known)
    geo = spec["geometry"]
    need("geometry", geo, schema.GEOMETRY, schema.STRUCTURE["geometry"])
    if "template" in geo:
        need("geometry params", geo.get("params") or {}, schema.geometry_params(geo["template"]))
    for shape in geo.get("shapes", []):
        need("shape", shape, schema.shape_params(shape["kind"], geo.get("dim", 2)))
    need("mesh", spec.get("mesh") or {}, schema.MESH)
    mats = spec.get("materials") or {}
    for m in (mats.values() if isinstance(mats, dict) else ()):
        need("material", m if isinstance(m, dict) else {}, schema.MATERIAL)
    for ps in spec["physics"]:
        need(f"physics {ps['type']}", ps, schema.physics_params(ps["type"]), schema.STRUCTURE["physics"])
        kinds = {b.name: b for b in schema.bc_types(ps["type"])}
        for entry in (ps.get("boundaries") or {}).values():
            for bc in (entry if isinstance(entry, list) else [entry]):
                need(f"{ps['type']} condition {bc['type']}", bc, kinds[bc["type"]].params, ["type"])
    study = spec.get("study") or {}
    for step in study.get("steps") or [study]:
        need("study", step, schema.study_params(step.get("type", "stationary")), schema.STRUCTURE["study"])
    for o in (spec.get("outputs") or {}).values():
        need("output", o, schema.output_params(o.get("kind", "average")))
        need("output", o, schema.OUTPUT)
    for p in spec.get("plots") or []:
        need("plot", p, schema.plot_params(p.get("kind", "auto")))
    assert not missing
