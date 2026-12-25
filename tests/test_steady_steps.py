"""A steady flow that Newton cannot reach at once: inertia and buoyancy are raised in steps."""
import csv
import json

import numpy as np
import pytest

from concursus import campaign, solver
from concursus.cli import main
from concursus.model import Model
from concursus.results import Result
from concursus.solver import NotConverged, solve

WALL = {"type": "wall"}


def lid(Re, **study):
    """A square box of fluid driven by its lid."""
    return {"geometry": {"template": "rectangle", "params": {"W": 1, "H": 1}}, "mesh": {"h": 0.05}, "parameters": {"Re": Re},
            "materials": {"domain": {"rho": "Re", "mu": 1.0}},
            "physics": [{"type": "flow", "boundaries": {"left": WALL, "right": WALL, "bottom": WALL,
                                                        "top": {"type": "velocity", "u": 1}}}],
            "study": {"type": "stationary", **study}}


def hot_wall(force="g*(T-0.5)", **flow):
    return {"geometry": {"template": "rectangle", "params": {"W": 1, "H": 1}}, "mesh": {"h": 0.08}, "parameters": {"g": 1.4e5},
            "materials": {"domain": {"rho": 1.0, "mu": 1.0, "k": 1.0, "cp": 0.7}},
            "physics": [{"type": "flow", "force": [0, force], **flow,
                         "boundaries": {b: WALL for b in ("left", "right", "bottom", "top")}},
                        {"type": "heat", "boundaries": {"left": {"type": "temperature", "T": 1},
                                                        "right": {"type": "temperature", "T": 0}}}]}


def run(spec, **kw):
    log = []
    return solve(Model(spec), log=log.append, **kw), log


def shares(log):
    return [float(text.split("=")[1].rstrip(" %")) for text in log if text.startswith((" inertia", " buoyancy"))]


def test_a_flow_that_fails_at_once_is_reached_in_steps():
    told = []
    r, log = run(lid(5000), progress=lambda f, text: told.append((f, text)))
    up = shares(log)
    assert up[0] == 0 and up[-1] == 100 and len(up) > 3
    assert any("raising the inertia of the flow in steps" in text for text in log)
    assert len(r.warnings) == 1 and "finer mesh" in r.warnings[0] and "Warning: " + r.warnings[0] in log
    assert r.system.ease.Get() == 1 and r.system.push.Get() == 1
    assert [f for f, _ in told] == sorted(f for f, _ in told)
    # the same flow as when the speed is raised by hand
    by_hand, log = run(lid(5000, ramp={"Re": [100, 500, 1000, 2000, 3000, 4000]}))
    assert np.linalg.norm(r.system.x - by_hand.system.x) < 1e-6 * np.linalg.norm(r.system.x)


def test_an_easy_flow_takes_no_steps():
    r, log = run(lid(100))
    assert not shares(log) and not r.warnings


def test_buoyancy_is_raised_with_the_inertia():
    r, log = run(hot_wall())
    assert shares(log)[-1] == 100 and any(text.startswith(" inertia+buoyancy = ") for text in log)
    assert r.balance()["T"]["gap"] < 1e-3
    assert r.system.push.Get() == 1
    assert r.system.buoyant and r.system.inertial


def test_only_a_force_that_follows_a_field_is_raised():
    def flow(spec):
        return next(p for p in Model(spec).physics if p.type == "flow")
    assert flow(hot_wall()).buoyant
    assert not flow(hot_wall("-9.81*g")).buoyant and not flow(lid(1)).buoyant
    spec = hot_wall("lift")
    spec["parameters"]["lift"] = "g*(T-0.5)"
    assert flow(spec).buoyant


def test_a_flow_out_of_reach_says_how_far_it_came():
    spec = lid(2000)
    spec["geometry"]["params"]["W"], spec["mesh"]["h"] = 5, 0.12
    spec["physics"][0]["boundaries"].update(left={"type": "velocity", "u": "6*y*(1-y)*(1+2*sin(9*y))"},
                                            right={"type": "pressure"}, top=WALL)
    log = []
    with pytest.raises(NotConverged, match=r"found with up to [\d.]+ % of its inertia.*finer mesh"):
        solve(Model(spec), log=log.append)
    assert 0 < max(shares(log)) <= 100


def test_when_the_flow_terms_are_not_the_reason_newton_gets_its_time(monkeypatch):
    calls = []

    def newton(system, log=None, hurry=False, **kw):
        calls.append((system.ease.Get(), hurry))
        if len(calls) < 3:
            raise NotConverged("Newton steps are getting very short.")
        return 7
    monkeypatch.setattr(solver, "newton", newton)
    _, log = run(lid(100))
    assert calls == [(1, True), (0, True), (1, False)]
    assert any("back to short steps" in text for text in log)


def test_other_physics_fail_as_before(monkeypatch):
    def newton(system, log=None, hurry=False, **kw):
        assert not hurry
        raise NotConverged("no luck")
    monkeypatch.setattr(solver, "newton", newton)
    spec = hot_wall()
    del spec["physics"][0]
    with pytest.raises(NotConverged, match="no luck"):
        run(spec)


def test_the_flow_preconditioner_follows_the_share_of_the_inertia():
    from concursus.linear_flow import FlowBlock
    r, _ = run({**lid(200), "solver": {"linear": "direct"}})

    def streamline(rho, share):
        r.model.parameters["Re"] = rho
        r.system.ease.Set(share)
        fields = list(range(len(r.system.fields)))
        r.system.form.AssembleLinearization(r.system.gf.vec)
        block = FlowBlock(r.system, fields, r.system._csr())
        return block._scalar("streamline"), block._peclet()
    (a, pa), (b, pb) = streamline(2000, 0.1), streamline(200, 1.0)
    assert pa == pytest.approx(pb) and abs(a - b).max() < 1e-12 * abs(b).max()


def test_the_window_reads_the_steps():
    parse_line = pytest.importorskip("concursus.gui.dock", exc_type=ImportError).parse_line
    assert parse_line(" inertia = 43.6 %") == ("ramp", "inertia", "43.6 %")
    assert parse_line(" inertia+buoyancy = 100 %") == ("ramp", "inertia+buoyancy", "100 %")


def test_the_warning_reaches_every_way_of_reading_a_run(tmp_path, capsys):
    """An agent reads JSON and never sees the log, so the doubt has to be in the answer itself."""
    def ask(*words):
        capsys.readouterr()
        assert main([str(w) for w in words]) in (0, None)
        return capsys.readouterr().out

    model, out = tmp_path / "lid.yaml", tmp_path / "out"
    Model({**lid(5000), "mesh": {"h": 0.08}, "outputs": {"u_max": {"kind": "max", "expr": "u", "on": "domain"}}}).save(model)
    ran = json.loads(ask("run", model, "-o", out, "--no-plots", "--json"))
    assert ran["status"] == "done" and len(ran["warnings"]) == 1 and "finer mesh" in ran["warnings"][0]
    assert Result.load(out).warnings == ran["warnings"]
    assert json.loads(ask("query", out, "--outputs", "--json"))["warnings"] == ran["warnings"]
    assert "Warning: The flow did not converge at once" in ask("query", out, "--outputs")

    ask("run", model, "--keep", "--json")
    assert json.loads(ask("runs", model, "--json"))[0]["warnings"] == ran["warnings"]
    assert campaign.table(model)[0]["warning"] == ran["warnings"][0]
    assert "warning: The flow" in ask("runs", model)

    rows = json.loads(ask("sweep", model, "--param", "Re=100,5000", "-o", tmp_path / "s", "--json"))["rows"]
    assert "warning" not in rows[0] and rows[1]["warning"] == ran["warnings"][0]
    with open(tmp_path / "s" / "sweep.csv", newline="") as f:
        kept = list(csv.DictReader(f))
    assert kept[0]["warning"] == "" and kept[1]["warning"] == ran["warnings"][0]
    fine = json.loads(ask("refine", model, "--levels", 2, "--json"))
    assert fine["levels"][0]["warning"] == ran["warnings"][0] and list(fine["summary"]) == ["u_max"]


def test_an_easy_run_says_nothing(tmp_path, capsys):
    model = tmp_path / "lid.yaml"
    Model(lid(100)).save(model)
    main(["run", str(model), "-o", str(tmp_path / "out"), "--no-plots", "--json"])
    assert json.loads(capsys.readouterr().out)["warnings"] == []
