"""The command line, as a script or an agent would use it."""
import json
import subprocess
import sys
import threading

import pytest


def run(*args, ok=True):
    p = subprocess.run([sys.executable, "-m", "concursus", *args], capture_output=True, text=True)
    if ok:
        assert p.returncode == 0, p.stderr
    return p


def test_list_and_describe():
    assert "heat" in run("list", "physics").stdout
    assert len(json.loads(run("list", "examples", "--json").stdout)) >= 14
    assert "convection" in run("describe", "heat").stdout


def test_new_check_run_query_plot(tmp_path):
    m, out = str(tmp_path / "m.yaml"), str(tmp_path / "out")
    run("new", "heat_sink", "-o", m)
    info = json.loads(run("check", m, "--json").stdout)
    assert info["domains"] == ["sink", "chip"]
    res = json.loads(run("run", m, "-o", out, "--set", "P_chip=10[W]", "--json").stdout)
    assert abs(res["outputs"]["heat_to_air"][-1] - 10) < 1e-6
    q = json.loads(run("query", out, "--max", "T", "--on", "chip", "--json").stdout)
    assert 298 < q["max"] < 400
    png = str(tmp_path / "T.png")
    run("plot", out, "--expr", "T", "-o", png)
    assert (tmp_path / "T.png").stat().st_size > 5000


def test_errors_are_plain(tmp_path):
    f = tmp_path / "bad.yaml"
    f.write_text("geometry: {template: rectangle}\nphysics:\n  - type: heat\n    boundaries:\n      nowhere: {type: temperature, T: 300}\n")
    p = run("check", str(f), ok=False)
    assert p.returncode == 2 and "nowhere" in p.stderr and "Traceback" not in p.stderr


def test_yaml_on_key_is_text(tmp_path):
    from concursus.yamlio import load
    assert load("a: {on: chip}") == {"a": {"on": "chip"}}


def test_crosscheck_one():
    import pytest
    pytest.importorskip("skfem")
    out = json.loads(run("crosscheck", "darcy_variable", "--json").stdout)
    assert out[0]["passed"] and max(c["difference"] for c in out[0]["checks"]) < 1e-3


def test_inflow_on_an_outlet_matches_the_balance():
    """Where a field is not fixed, inflow is the balance's total, not zero."""
    from concursus import Model, solve
    spec = {"geometry": {"template": "line", "params": {"L": 1.0}},
            "physics": [{"type": "species", "species": {"c": {"D": 0.01}}, "velocity": [0.5],
                         "boundaries": {"left": {"type": "concentration", "c": 2.0}}}]}
    r = solve(Model(spec))
    flows = r.balance()["c"]["flows"]
    assert abs(r.inflow("c", "right") - flows["right"]) < 1e-12
    assert abs(r.inflow("c", "right") + 1.0) < 1e-6          # 0.5 m/s times 2 mol/m3 leaves


ROD = """# a rod with one hot end
name: Rod
geometry:
  template: line
  params: {L: 1.0}
parameters:
  k_rod: 2.0      # conductivity of the rod
  T_hot: 400
physics:
  - type: heat
    k: k_rod
    boundaries:
      left: {type: temperature, T: T_hot}
      right: {type: convection, h: 10, T_ext: 300}
outputs:
  T_end: {kind: point, expr: T, at: [1.0]}
"""

SLOW = """name: Slow plate
geometry:
  template: rectangle
  params: {W: 1.0, H: 1.0}
materials: {all: {k: 1.0, rho: 1.0, cp: 1.0}}
physics:
  - type: heat
    initial: {T: 300}
    boundaries:
      left: {type: temperature, T: 400}
study: {type: transient, t_end: 5.0, n_out: 400, dt: 0.0125}
mesh: {h: 0.02}
outputs:
  T_mean: {kind: average, expr: T}
"""


def progress_of(text):
    """The fractions of the @progress lines and the last line of what a command printed."""
    lines = text.strip().splitlines()
    return [float(ln.split()[1]) for ln in lines if ln.startswith("@progress ")], lines[-1]


def test_keep_two_runs_and_list_them(tmp_path):
    m = str(tmp_path / "sink.yaml")
    run("new", "heat_sink", "-o", m)
    assert json.loads(run("runs", m, "--json").stdout) == []
    assert "No runs are kept" in run("runs", m).stdout
    run("run", m, "--keep", "--label", "first try", "--quiet")
    res = json.loads(run("run", m, "--keep", "--set", "P_chip=10[W]", "--json").stdout)
    assert res["run"] == 2 and res["status"] == "done" and abs(res["outputs_last"]["heat_to_air"] - 10) < 1e-6
    runs = json.loads(run("runs", m, "--json").stdout)
    assert [(r["id"], r["label"], r["status"], r["values"]) for r in runs] == [
        (1, "first try", "done", {}), (2, "", "done", {"P_chip": "10[W]"})]
    assert runs[0]["folder"].endswith("0001-first-try") and runs[1]["folder"] == res["folder"]
    assert abs(runs[0]["outputs"]["heat_to_air"] - 20) < 1e-6 and runs[0]["model_hash"] == runs[1]["model_hash"]
    assert not list((tmp_path / "sink.runs" / "0001-first-try").glob("*.png"))    # pictures only when asked for
    q = json.loads(run("query", runs[1]["folder"], "--max", "T", "--on", "chip", "--json").stdout)
    assert 298 < q["max"] < 400                                 # a kept run is a normal result folder
    text = run("runs", m).stdout
    assert "first try" in text and "P_chip = 10[W]" in text and "2 runs in" in text
    rows = json.loads(run("runs", m, "--table", "-o", str(tmp_path / "t.csv"), "--json").stdout)["rows"]
    assert [r["P_chip"] for r in rows] == [None, "10[W]"]
    assert (tmp_path / "t.csv").read_text().splitlines()[0].startswith("id,label,status,P_chip,T_chip_max")
    run("runs", m, "--rename", "2", "half power")
    run("runs", m, "--delete", "1")
    assert [(r["id"], r["label"]) for r in json.loads(run("runs", m, "--json").stdout)] == [(2, "half power")]
    p = run("runs", m, "--delete", "7", ok=False)
    assert p.returncode == 2 and "no run 7" in p.stderr and "Traceback" not in p.stderr
    p = run("run", m, "--keep", "-o", str(tmp_path / "out"), ok=False)
    assert p.returncode == 2 and "leave out -o" in p.stderr


def test_run_keep_progress_lines(tmp_path):
    m = tmp_path / "rod.yaml"
    m.write_text(ROD)
    fractions, last = progress_of(run("run", str(m), "--keep", "--progress", "--label", "with progress").stdout)
    assert len(fractions) >= 2 and fractions == sorted(fractions) and fractions[0] == 0.0 and fractions[-1] == 1.0
    folder = tmp_path / "rod.runs" / "0001-with-progress"
    assert last == f"@run {folder} done" and (folder / "states.npz").exists()
    p = run("run", str(m), "--keep", "--progress", "--set", "k_rod=no_such_name", ok=False)       # a run that fails
    assert p.returncode == 2 and "no_such_name" in p.stderr and "Traceback" not in p.stderr
    assert progress_of(p.stdout)[1] == f"@run {tmp_path / 'rod.runs' / '0002'} failed"
    failed = json.loads(run("runs", str(m), "--json").stdout)[1]
    assert failed["status"] == "failed" and "no_such_name" in failed["error"]
    p = run("run", str(tmp_path / "nothing.yaml"), "--keep", "--progress", ok=False)              # no run at all
    assert p.returncode == 2 and p.stdout.strip().splitlines()[-1] == "@run  failed" and "Traceback" not in p.stderr
    out = tmp_path / "out"
    assert progress_of(run("run", str(m), "-o", str(out), "--progress").stdout)[1] == f"@run {out} done"


def test_sweeps_all_and_paired(tmp_path):
    m = tmp_path / "rod.yaml"
    m.write_text(ROD)
    out = json.loads(run("sweep", str(m), "--param", "k_rod=1,2", "--param", "T_hot=350,400,450", "-o",
                         str(tmp_path / "sw"), "--json").stdout)
    assert [(r["k_rod"], r["T_hot"]) for r in out["rows"]] == [(1, 350), (1, 400), (1, 450), (2, 350), (2, 400), (2, 450)]
    assert out["table"].endswith("sweep.csv") and len((tmp_path / "sw" / "sweep.csv").read_text().splitlines()) == 7
    assert not (tmp_path / "rod.runs").exists()                 # without --keep nothing goes to the campaign
    paired = run("sweep", str(m), "--param", "k_rod=1,2,4", "--param", "T_hot=350,400,450", "--combine", "paired",
                 "--keep", "--progress").stdout
    fractions, last = progress_of(paired)
    kept = [ln for ln in paired.splitlines() if ln.startswith("@run ")]
    assert len(kept) == 3 and all(ln.endswith(" done") for ln in kept) and "0003-k_rod-4-T_hot-450" in kept[2]
    assert fractions == sorted(fractions) and fractions[-1] == 1.0 and last.startswith("Table saved to")
    runs = json.loads(run("runs", str(m), "--json").stdout)
    assert [r["values"] for r in runs] == [{"k_rod": 1, "T_hot": 350}, {"k_rod": 2, "T_hot": 400}, {"k_rod": 4, "T_hot": 450}]
    assert all(abs(r["outputs"]["T_end"] - (r["values"]["k_rod"] * r["values"]["T_hot"] + 3000) /
                   (r["values"]["k_rod"] + 10)) < 1e-6 for r in runs)
    p = run("sweep", str(m), "--param", "k_rod=1,2,4", "--param", "T_hot=350,400", "--combine", "paired", ok=False)
    assert p.returncode == 2 and "Traceback" not in p.stderr
    assert "same number of values" in p.stderr and "k_rod has 3" in p.stderr and "T_hot has 2" in p.stderr
    p = run("sweep", str(m), ok=False)
    assert p.returncode == 2 and "--param" in p.stderr and "--name" in p.stderr


def test_save_a_sweep_then_run_it_by_name(tmp_path):
    m = tmp_path / "rod.yaml"
    m.write_text(ROD)
    listed = json.loads(run("sweep", str(m), "--param", "k_rod=1,2", "--param", "T_hot=350,400[K]", "--combine", "paired",
                            "--keep", "--save-as", "pairs", "--dry-run", "--json").stdout)
    assert listed == {"count": 2, "combine": "paired", "keep": True,
                      "runs": [{"k_rod": 1, "T_hot": 350}, {"k_rod": 2, "T_hot": "400[K]"}]}
    text = m.read_text()
    assert "# a rod with one hot end" in text and "# conductivity of the rod" in text      # comments survive
    assert text.startswith(ROD.rstrip()) or all(ln in text for ln in ROD.splitlines())
    from concursus.yamlio import load
    assert load(text)["sweeps"] == {"pairs": {"parameters": {"k_rod": "1,2", "T_hot": "350,400[K]"},
                                              "combine": "paired", "keep": True}}
    assert not (tmp_path / "rod.runs").exists()                 # the dry run solved nothing
    out = run("sweep", str(m), "--name", "pairs", "--progress").stdout
    assert len([ln for ln in out.splitlines() if ln.startswith("@run ") and ln.endswith(" done")]) == 2
    runs = json.loads(run("runs", str(m), "--json", "--sweep", "pairs").stdout)
    assert [(r["sweep"], r["sweep_index"], r["values"]) for r in runs] == [
        ("pairs", 1, {"k_rod": 1, "T_hot": 350}), ("pairs", 2, {"k_rod": 2, "T_hot": "400[K]"})]
    assert (tmp_path / "rod.runs" / "sweep_pairs.csv").read_text().splitlines()[0] == "run,k_rod,T_hot,T_end,elements"
    p = run("sweep", str(m), "--name", "other", ok=False)
    assert p.returncode == 2 and "no saved sweep 'other'" in p.stderr and "pairs" in p.stderr
    p = run("sweep", "heat_sink", "--param", "n=4,8", "--save-as", "fins", "--dry-run", ok=False)
    assert p.returncode == 2 and "concursus new heat_sink" in p.stderr


def test_stop_through_stdin_keeps_the_partial_result(tmp_path):
    import threading
    m = tmp_path / "slow.yaml"
    m.write_text(SLOW)
    p = subprocess.Popen([sys.executable, "-m", "concursus", "run", str(m), "--keep", "--progress", "--quiet"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    guard = threading.Timer(180, p.kill)
    guard.start()
    try:
        lines, asked = [], False
        for line in p.stdout:
            lines.append(line.rstrip("\n"))
            if not asked and line.startswith("@progress ") and float(line.split()[1]) > 0.01:
                p.stdin.write("stop\n")
                p.stdin.flush()
                asked = True
        code = p.wait()
    finally:
        guard.cancel()
    folder = tmp_path / "slow.runs" / "0001"
    assert asked and code == 3, p.stderr.read()
    assert lines[-1] == f"@run {folder} stopped"
    fractions = [float(ln.split()[1]) for ln in lines if ln.startswith("@progress ")]
    assert fractions == sorted(fractions) and fractions[-1] < 1.0
    kept = json.loads(run("runs", str(m), "--json").stdout)[0]
    assert kept["status"] == "stopped" and 300 < kept["outputs"]["T_mean"] < 400
    from concursus import campaign
    res = campaign.load(folder)                                 # the partial result opens like any other
    assert res.stopped and 1 < len(res.times) < 401 and 0 < res.times[-1] < 5.0
    assert json.loads((folder / "summary.json").read_text())["stopped"] is True


def test_check_and_describe_for_a_form(tmp_path):
    m = tmp_path / "rod.yaml"
    m.write_text(ROD)
    info = json.loads(run("check", str(m), "--json").stdout)
    assert info["problems"] == [] and info["boundaries"] == ["left", "right"]
    heat = json.loads(run("describe", "heat", "--json").stdout)
    settings = heat["settings"] + [s for b in heat["boundary_conditions"] for s in b["settings"]]
    assert settings and all(isinstance(s["kind"], str) and isinstance(s["optional"], bool) for s in settings)
    assert "kind:" not in run("describe", "heat").stdout        # the plain text stays short
    m.write_text(ROD.replace("type: temperature", "type: temprature").replace("k: k_rod", "k: k_missing"))
    p = run("check", str(m), "--json", ok=False)                # every fault at once, each with its place in the file
    out = json.loads(p.stdout)
    assert p.returncode == 2 and "temprature" in out["error"]
    assert {tuple(q["path"]) for q in out["problems"]} >= {("physics", 0, "boundaries", "left", "type"), ("physics", 0, "k")}
    assert all(q["level"] in ("error", "warning") and q["message"] for q in out["problems"])
    p = run("check", str(m), ok=False)
    assert p.returncode == 2 and "error at physics.0.k:" in p.stderr and "Traceback" not in p.stderr
    bad = tmp_path / "bad.yaml"
    bad.write_text("geometry: {template: line\nphysics: [\n")
    p = run("check", str(bad), ok=False)
    assert p.returncode == 2 and "not valid YAML at line 2" in p.stderr and "Traceback" not in p.stderr
    out = json.loads(run("check", str(bad), "--json", ok=False).stdout)
    assert "not valid YAML" in out["error"] and out["problems"][0]["line"] == 1 and out["problems"][0]["path"] == []


@pytest.mark.parametrize("library", ["scipy.linalg", "scipy.special", "pyamg"])
def test_listening_for_stop_does_not_block_a_library_that_loads_later(library):
    """On Windows a thread waiting on the input pipe froze the program at the next import of a compiled library."""
    pytest.importorskip(library)
    code = ("import importlib, sys, time\nfrom concursus.cli import _Stop\ns = _Stop(True)\ntime.sleep(0.5)\n"
            f"importlib.import_module({library!r})\nprint('loaded', flush=True)\n"
            "end = time.time() + 20\nwhile not s() and time.time() < end:\n    time.sleep(0.05)\nprint('stopped' if s() else 'deaf')")
    p = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    guard = threading.Timer(60, p.kill)
    guard.start()
    try:
        assert p.stdout.readline().strip() == "loaded"
        p.stdin.write("stop\n")
        p.stdin.flush()
        assert p.stdout.readline().strip() == "stopped"
    finally:
        guard.cancel()
        p.kill()
