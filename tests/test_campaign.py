"""The campaign of kept runs and the two ways to combine a sweep, used as a library."""
import json

import pytest

from concursus import ExprError, Model, campaign, solve
from concursus.sweep import combinations, saved, sweep
from concursus.yamlio import load

ROD = """# a rod with one hot end
name: Rod
geometry:
  template: line
  params: {L: 1.0}
parameters:
  k_rod: 2.0      # conductivity
  T_hot: 400
physics:
  - type: heat
    k: k_rod
    boundaries:
      left: {type: temperature, T: T_hot}
      right: {type: convection, h: 10, T_ext: 300}
outputs:
  T_end: {kind: point, expr: T, at: [1.0]}
sweeps:
  pairs:
    parameters: {k_rod: "1,2,4", T_hot: "350,400,450"}
    combine: paired
    keep: true
"""


def T_end(k, T_hot):
    """Exact: conduction k (T_hot - T)/L into convection 10 (T - 300)."""
    return (k * T_hot + 3000) / (k + 10)


@pytest.fixture
def rod(tmp_path):
    path = tmp_path / "rod.yaml"
    path.write_text(ROD)
    return path


def keep(path, label="", values=None):
    from concursus import with_values
    folder = campaign.new_run(path, label, values)
    return campaign.finish_run(folder, solve(Model(with_values(load(path.read_text()), values or {}))))


def test_keep_two_runs_and_list_them(rod):
    assert campaign.list_runs(rod) == [] and campaign.runs_dir(rod) == rod.parent / "rod.runs"
    keep(rod, "first try")
    keep(rod, values={"k_rod": 4.0})
    a, b = campaign.list_runs(rod)
    assert (a.id, a.folder.name, a.label, a.status, a.values) == (1, "0001-first-try", "first try", "done", {})
    assert (b.id, b.folder.name, b.label, b.values, b.sweep, b.error) == (2, "0002", "", {"k_rod": 4.0}, None, None)
    assert abs(a.outputs["T_end"] - T_end(2, 400)) < 1e-6 and abs(b.outputs["T_end"] - T_end(4, 400)) < 1e-6
    assert a.model_hash == campaign.text_hash(ROD) and "T" in a.started and a.seconds >= 0
    assert set(json.loads((a.folder / "run.json").read_text())) >= {
        "id", "label", "started", "seconds", "status", "values", "sweep", "sweep_index", "outputs", "error", "model_hash"}
    res = campaign.load(b)                                  # a run folder is a normal result folder
    assert abs(res.value("T", [1.0]) - T_end(4, 400)) < 1e-6
    rows = campaign.table(rod)
    assert [list(r) for r in rows] == [["id", "label", "status", "k_rod", "T_end"]] * 2
    assert rows[0]["k_rod"] is None and rows[1]["k_rod"] == 4.0
    out = campaign.write_table(rod, rod.parent / "runs.csv")
    assert out.read_text().splitlines()[0] == "id,label,status,k_rod,T_end" and len(out.read_text().splitlines()) == 3


def test_combinations_all_and_paired():
    params = {"a": "1,2,3", "b": "0.5:1.5:3"}
    every = combinations(params)
    assert len(every) == 9 and every[0] == {"a": 1, "b": 0.5} and every[-1] == {"a": 3, "b": 1.5}
    rows = combinations(params, "paired")
    assert rows == [{"a": 1, "b": 0.5}, {"a": 2, "b": 1.0}, {"a": 3, "b": 1.5}]
    assert combinations({"L": "10[mm],20[mm]"}) == [{"L": "10[mm]"}, {"L": "20[mm]"}]      # units stay text
    assert combinations({"n": [2, 4]}, "paired") == [{"n": 2.0}, {"n": 4.0}]              # a list from the file


def test_unequal_paired_lengths_give_a_plain_error(rod):
    with pytest.raises(ExprError, match="same number of values") as err:
        combinations({"k_rod": "1,2,4", "T_hot": "350,400"}, "paired")
    assert "k_rod has 3" in str(err.value) and "T_hot has 2" in str(err.value)
    with pytest.raises(ExprError):
        sweep(load(ROD), {"k_rod": "1,2,4", "T_hot": "350,400"}, combine="paired", campaign=rod)
    assert campaign.list_runs(rod) == []                    # nothing was started
    with pytest.raises(ExprError, match="all or paired"):
        combinations({"a": "1,2"}, "zipped")
    with pytest.raises(ExprError, match="at least one parameter"):
        combinations({})


def test_a_paired_and_an_all_sweep_keep_the_expected_runs(rod):
    spec = load(ROD)
    s = saved(spec, "pairs")
    assert s == {"parameters": {"k_rod": "1,2,4", "T_hot": "350,400,450"}, "combine": "paired", "keep": True}
    seen, kept = [], []
    rows = sweep(spec, s["parameters"], combine=s["combine"], campaign=rod, name="pairs",
                 progress=lambda f, text: seen.append((f, text)), on_run=kept.append)
    assert [(r["k_rod"], r["T_hot"]) for r in rows] == [(1, 350), (2, 400), (4, 450)]
    for r in rows:
        assert abs(r["T_end"] - T_end(r["k_rod"], r["T_hot"])) < 1e-6
    runs = campaign.list_runs(rod)
    assert [r.id for r in runs] == [r["run"] for r in rows] == [k.id for k in kept] == [1, 2, 3]
    assert [(r.sweep, r.sweep_index, r.status) for r in runs] == [("pairs", i, "done") for i in (1, 2, 3)]
    assert runs[1].values == {"k_rod": 2, "T_hot": 400} and runs[1].label == "k_rod=2, T_hot=400"
    fractions = [f for f, _ in seen]
    assert fractions == sorted(fractions) and fractions[0] == 0.0 and fractions[-1] == 1.0
    assert seen[0][1].startswith("Run 1 of 3") and seen[-1][1].startswith("Run 3 of 3")

    rows = sweep(spec, {"k_rod": "1,2", "T_hot": "350,400"}, campaign=rod)          # every combination, no name
    assert [(r["k_rod"], r["T_hot"]) for r in rows] == [(1, 350), (1, 400), (2, 350), (2, 400)]
    assert len(campaign.list_runs(rod)) == 7
    assert [r["id"] for r in campaign.table(rod, sweep="pairs")] == [1, 2, 3]
    assert [r["T_hot"] for r in campaign.table(rod, sweep="pairs")] == [350, 400, 450]


def test_saved_sweep_that_is_missing(rod):
    with pytest.raises(ExprError, match="no saved sweep 'other'.*pairs"):
        saved(load(ROD), "other")
    with pytest.raises(ExprError, match="--save-as"):
        saved({"name": "x"}, "other")


def test_a_failed_run_is_kept_as_failed_and_the_sweep_carries_on(rod, tmp_path):
    rows = sweep(load(ROD), {"k_rod": "1,no_such_name,4"}, folder=tmp_path / "table", campaign=rod, name="k")
    assert "no_such_name" in rows[1]["error"] and "error" not in rows[0] and "error" not in rows[2]
    a, b, c = campaign.list_runs(rod)
    assert (a.status, b.status, c.status) == ("done", "failed", "done")
    assert "no_such_name" in b.error and b.outputs == {} and abs(c.outputs["T_end"] - T_end(4, 400)) < 1e-6
    with pytest.raises(ExprError, match="no saved result"):
        campaign.load(b)
    table = campaign.table(rod, sweep="k")
    assert [r["status"] for r in table] == ["done", "failed", "done"] and "no_such_name" in table[1]["error"]
    assert (tmp_path / "table" / "sweep.csv").read_text().splitlines()[0] == "run,k_rod,T_end,elements,error"


def test_stopping_ends_the_sweep(rod):
    def stop():
        return len(campaign.list_runs(rod)) >= 2            # true from the moment the second run is under way
    rows = sweep(load(ROD), {"k_rod": "1,2,4,8"}, campaign=rod, stop=stop)
    assert [r.status for r in campaign.list_runs(rod)] == ["done", "stopped"]
    assert len(rows) == 2 and rows[1]["error"] == "stopped"


def test_a_broken_run_json_does_not_break_the_listing(rod):
    for label in ("one", "two", "three", "four"):
        keep(rod, label)
    runs = campaign.runs_dir(rod)
    (runs / "0002-two" / "run.json").write_text('{"id": 2, "label": "tw')         # half-written
    (runs / "0003-three" / "run.json").unlink()                                   # missing
    (runs / "notes").mkdir()                                                      # not a run at all
    (runs / "readme.txt").write_text("my own file")
    assert [(r.id, r.label) for r in campaign.list_runs(rod)] == [(1, "one"), (4, "four")]
    assert [r["id"] for r in campaign.table(rod)] == [1, 4]
    assert campaign.new_run(rod, "five").name == "0005-five"                      # the numbers are not used twice
    info = json.loads((runs / "0004-four" / "run.json").read_text())
    (runs / "0004-four" / "run.json").write_text(json.dumps({"label": "only a label"}))   # readable, but thin
    four = campaign.list_runs(rod)[1]
    assert (four.id, four.label, four.status, four.values, four.outputs) == (4, "only a label", "failed", {}, {})
    assert info["status"] == "done"
    campaign.delete_run(campaign.run_folder(rod, 2))                              # a broken run can still be removed
    assert not (runs / "0002-two").exists()


def test_a_run_whose_process_died_is_not_listed_as_running(rod):
    import subprocess
    import sys
    folder = campaign.new_run(rod, "live")
    assert campaign.list_runs(rod)[0].status == "running"                         # this process is alive
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    info = json.loads((folder / "run.json").read_text())
    (folder / "run.json").write_text(json.dumps({**info, "pid": child.pid}))
    run = campaign.list_runs(rod)[0]
    assert run.status == "failed" and "without finishing" in run.error


def test_rename_and_delete(rod, tmp_path):
    keep(rod, "first try")
    keep(rod)
    new = campaign.rename_run(campaign.run_folder(rod, 1), "Base line / 20 W")
    assert new.name == "0001-Base-line-20-W" and new.is_dir()
    assert [(r.folder.name, r.label) for r in campaign.list_runs(rod)] == [("0001-Base-line-20-W", "Base line / 20 W"),
                                                                           ("0002", "")]
    assert campaign.rename_run(new, "").name == "0001"
    campaign.delete_run(campaign.list_runs(rod)[0])
    assert [r.id for r in campaign.list_runs(rod)] == [2]
    assert campaign.new_run(rod).name == "0003"
    with pytest.raises(ExprError, match="no run 9"):
        campaign.run_folder(rod, 9)
    other = tmp_path / "keep_me"
    other.mkdir()
    with pytest.raises(ExprError, match="left alone"):
        campaign.delete_run(other)                                                # never a folder outside a campaign
    assert other.is_dir()


def test_a_result_that_cannot_be_saved_fails_the_run(rod):
    folder = campaign.new_run(rod, "odd")

    class Odd:
        seconds = 0.1

        def save(self, folder):
            raise ExprError("unknown output kind 'median'")
    run = campaign.finish_run(folder, Odd())
    assert run.status == "failed" and "median" in run.error


def test_a_run_says_what_was_edited_since_the_run_before(rod):
    keep(rod)
    rod.write_text(ROD.replace("L: 1.0", "L: 2.0").replace("h: 10,", "h: 20,").replace("name: Rod", "name: Long rod"))
    keep(rod)
    keep(rod)
    keep(rod, values={"k_rod": 4.0})
    runs = campaign.list_runs(rod)
    assert campaign.edits(runs) == {2: {"L": 2.0, "h": 20}}     # the name changes no answer, a given value is in values
    rows = campaign.table(rod)
    assert [r["changed"] for r in rows] == [None, "L = 2, h = 20", None, None] and rows[3]["k_rod"] == 4.0
    assert campaign.edits_text({"a": None, "b": 1, "c": 2.5, "d": "x", "e": 1, "f": 1}) == "a removed, b = 1, c = 2.5, d = x and 2 more"


def test_an_unclear_setting_goes_by_its_whole_path(rod):
    keep(rod)
    rod.write_text(ROD.replace("400\n", "410\n").replace("T: T_hot", "T: 390").replace("at: [1.0]", "at: [0.5]").replace("kind: point, expr: T", "kind: point, expr: 2*T"))
    keep(rod)
    changed = campaign.edits(campaign.list_runs(rod))[2]
    assert changed == {"T_hot": 410, "T": 390, "expr": "2*T", "at": 0.5}
