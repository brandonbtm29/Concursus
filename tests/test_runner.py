"""The run panel: the CLI as a child process, its log, progress and commands, driven without a screen."""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6 import QtCore, QtTest, QtWidgets
except Exception:                                               # noqa: BLE001
    pytest.skip("PySide6 is not usable here", allow_module_level=True)

from concursus.gui.dock import Convergence, Dock, parse_line, took
from concursus.gui.runner import Runner, command_text

# A stand-in for the CLI: same words in, same kind of lines out, and it obeys "stop" on its input.
FAKE = r'''
import os, signal, sys, threading, time
args = sys.argv[1:]
cmd, model = args[0], args[1]
sets = dict(a.split("=", 1) for flag, a in zip(args, args[1:]) if flag == "--set")
mode = sets.get("mode") or os.environ.get("FAKE_MODE", "ok")
stop = threading.Event()


def listen():
    for text in sys.stdin:
        if text.strip() == "stop":
            stop.set()


def say(text):
    print(text, flush=True)


if "--progress" in args and mode not in ("deaf", "stubborn"):
    threading.Thread(target=listen, daemon=True).start()
if mode == "stubborn":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
runs = os.path.join(os.path.dirname(os.path.abspath(model)), "my model.runs")
folder = os.path.join(runs, "0001 first run")
say("words " + "|".join(args[2:]))
if cmd == "refine":
    for k in range(600 if mode == "slow" else 2):
        say(f"h = {0.01 / 2 ** k:.4g}: {100 * 4 ** k} elements")
        time.sleep(0.05 if mode == "slow" else 0)
elif cmd == "sweep":
    for i in range(1, 4):
        say(f"Run {i} of 3: a = {i}")
        say(f"@progress {i / 3} run {i} of 3")
        os.makedirs(os.path.join(runs, f"000{i} sweep"), exist_ok=True)
        say("@run " + os.path.join(runs, f"000{i} sweep") + " done")
elif mode == "fail":
    print("Error: the ramp names 'q', which is not a parameter", file=sys.stderr, flush=True)
    say("@run  failed")                                         # the real CLI says this when nothing was saved
    sys.exit(2)
elif mode == "crash":
    say("it ends badly and says nothing more")
    sys.exit(3)
elif mode == "kept_failure":
    say("Steady state with NGSolve: 10 unknowns, 4 elements")
    print("Error: no convergence in 30 iterations (last relative update 3.0e-01).", file=sys.stderr, flush=True)
    say(f"@run {folder} failed")
    sys.exit(2)
elif mode == "doubt":
    say("Steady state with NGSolve: 10 unknowns, 4 elements")
    say("Warning: The flow did not converge at once.")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "run.json"), "w") as f:
        f.write('{"warnings": ["The flow did not converge at once."]}')
    say(f"@run {folder} done")
elif mode == "relative":
    say("@run my model.runs/0002 next done")
elif mode == "chunks":
    for piece in (b"@prog", b"ress 0.5 half way\nfirst li", b"ne\nsecond line\nno newline at the end"):
        os.write(1, piece)
        time.sleep(0.15)
elif mode in ("slow", "deaf", "stubborn"):
    say("Time-dependent with NGSolve: 10 unknowns, 4 elements")
    for k in range(1200):
        say(f"@progress {min(k / 1200, 1)} t = {k} s")
        say(f"  t = {k} s ({3 * k} steps so far)")
        if stop.wait(0.05):
            os.makedirs(folder, exist_ok=True)
            say(f"@run {folder} stopped")
            sys.exit(0)
else:
    say("Steady state with NGSolve: 10 unknowns, 4 elements")
    print("Warning: said on the other channel", file=sys.stderr, flush=True)
    for k in range(1, 6):
        say(f"@progress {k / 5} iteration {k}")
        say(f"  iteration {k}: largest relative update {10.0 ** -k:.1e}")
        time.sleep(0.02)
    os.makedirs(folder, exist_ok=True)
    say("Done in 0.1 s")
    say(f"@run {folder} done")
'''


def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def until(condition, seconds=20):
    """Let the event loop turn until the condition holds."""
    app()
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "timed out"
        QtTest.QTest.qWait(10)


class Seen:
    """Everything a Runner said, in order."""

    def __init__(self, runner):
        self.lines, self.progress, self.started, self.finished, self.kept = [], [], [], [], []
        runner.line.connect(self.lines.append)
        runner.progress.connect(lambda f, t: self.progress.append((f, t)))
        runner.started.connect(self.started.append)
        runner.finished.connect(lambda s, f: self.finished.append((s, f)))
        runner.run_kept.connect(lambda f, s: self.kept.append((f, s)))


@pytest.fixture
def fake(tmp_path):
    """The stand-in CLI and a model file, both in a folder with a space in its name."""
    app()
    home = tmp_path / "a folder"
    home.mkdir()
    script = home / "fake_cli.py"
    script.write_text(FAKE)
    model = home / "my model.yaml"
    model.write_text("name: nothing\n")
    made = []

    def make(**options):
        made.append(Runner(program=[sys.executable, str(script)], **options))
        return made[-1], Seen(made[-1]), model
    yield make
    for r in made:
        r.shutdown(2)


def test_the_dock_says_when_the_solver_doubts_the_answer(fake):
    runner, seen, model = fake()
    dock = Dock(None, runner, QtWidgets.QWidget(), QtWidgets.QWidget())
    runner.run(model, sets={"mode": "doubt"})
    until(lambda: seen.finished)
    assert dock.outcome.text().startswith("Done in ") and "Check this result" in dock.outcome.text()
    assert dock.outcome.property("role") == "problem"
    os.remove(Path(seen.finished[0][1]) / "run.json")
    runner.run(model)                                           # it warns too, but not of the answer
    until(lambda: len(seen.finished) == 2)
    assert "Check this result" not in dock.outcome.text() and dock.outcome.property("role") != "problem"


def test_a_run_reports_everything_once(fake):
    runner, seen, model = fake()
    assert not runner.running()
    assert runner.run(model, sets={"mesh.h": 0.002, "L": "2 mm"}, label="first run")
    assert runner.running()
    until(lambda: seen.finished)
    folder = str(model.parent / "my model.runs" / "0001 first run")
    assert seen.finished == [("done", folder)] and Path(folder).is_dir() and not runner.running()
    assert seen.started == [command_text(["run", str(model), "--keep", "--progress", "--label", "first run",
                                          "--set", "mesh.h=0.002", "--set", "L=2 mm"])]
    mark = '"' if os.name == "nt" else "'"                      # the command prompt of Windows knows only double quotes
    assert seen.started[0].startswith(f"concursus run {mark}") and f"{mark}L=2 mm{mark}" in seen.started[0]
    assert "words --keep|--progress|--label|first run|--set|mesh.h=0.002|--set|L=2 mm" in seen.lines
    fractions = [f for f, _ in seen.progress]
    assert fractions == sorted(fractions) and fractions[-1] == 1.0 and len(fractions) == 5
    assert seen.progress[1] == (0.4, "iteration 2")
    assert "  iteration 3: largest relative update 1.0e-03" in seen.lines and "Done in 0.1 s" in seen.lines
    assert "Warning: said on the other channel" in seen.lines
    assert not [text for text in seen.lines if text.startswith("@")]
    assert seen.kept == [(folder, "done")]


def test_stop_keeps_the_partial_result(fake):
    runner, seen, model = fake()
    runner.run(model, sets={"mode": "slow"})
    until(lambda: len(seen.progress) > 3)
    began = time.monotonic()
    runner.stop()
    runner.stop()                                               # asking twice changes nothing
    assert runner.stopping() and seen.lines.count("Stop asked.") == 1
    until(lambda: seen.finished, 4)
    assert not runner.stopping()
    assert time.monotonic() - began < 4
    assert seen.finished == [("stopped", str(model.parent / "my model.runs" / "0001 first run"))]
    assert not runner.running()
    runner.stop()                                               # nothing runs: nothing happens
    assert runner.run(model) and len(seen.started) == 2         # and the next run starts as usual
    until(lambda: len(seen.finished) == 2)
    assert seen.finished[-1][0] == "done"


@pytest.mark.parametrize("mode", ["deaf", "stubborn"])
def test_stop_gets_firmer_when_the_child_does_not_listen(fake, mode):
    runner, seen, model = fake(grace=0.3)
    runner.run(model, sets={"mode": mode})
    until(lambda: len(seen.progress) > 3)
    runner.stop()
    until(lambda: seen.finished, 5)
    assert seen.finished == [("stopped", "")]


def test_a_failing_child(fake):
    runner, seen, model = fake()
    runner.run(model, sets={"mode": "fail"})
    until(lambda: seen.finished)
    assert seen.finished == [("failed", "")] and seen.kept == []
    assert "Error: the ramp names 'q', which is not a parameter" in seen.lines
    runner.run(model, sets={"mode": "kept_failure"})
    until(lambda: len(seen.finished) == 2)
    assert seen.finished[-1] == ("failed", str(model.parent / "my model.runs" / "0001 first run"))
    runner.run(model, sets={"mode": "crash"})                   # no closing line at all: the exit code decides
    until(lambda: len(seen.finished) == 3)
    assert seen.finished[-1] == ("failed", "") and len(seen.started) == 3


def test_a_second_run_is_refused_while_one_goes_on(fake):
    runner, seen, model = fake()
    assert runner.run(model, sets={"mode": "slow"})
    assert runner.run(model) is False and runner.sweep(model, "s") is False and runner.refine(model) is False
    assert len(seen.started) == 1 and len([t for t in seen.lines if "already going" in t]) == 3
    runner.stop()
    until(lambda: seen.finished, 4)
    assert len(seen.finished) == 1


def test_partial_chunks_become_whole_lines(fake):
    runner, seen, model = fake()
    runner.run(model, sets={"mode": "chunks"})
    until(lambda: seen.finished)
    assert seen.progress == [(0.5, "half way")]
    assert seen.lines[-3:] == ["first line", "second line", "no newline at the end"]
    assert seen.finished == [("done", "")]


def test_a_relative_run_folder_is_made_whole(fake):
    runner, seen, model = fake()
    runner.run(model, sets={"mode": "relative"})
    until(lambda: seen.finished)
    assert seen.finished == [("done", str(model.parent / "my model.runs" / "0002 next"))]


def test_a_child_that_cannot_start(fake, tmp_path):
    runner = Runner(program=[str(tmp_path / "no such program")])
    seen = Seen(runner)
    assert Runner([sys.executable, "x.py"]).program == [sys.executable, "x.py"]
    runner.run(tmp_path / "model.yaml")
    until(lambda: seen.finished)
    assert seen.finished == [("failed", "")] and len(seen.started) == 1 and not runner.running()
    assert any("could not be started" in text for text in seen.lines)
    assert runner.run(None) is False and "Save the model file first" in seen.lines[-1]


def test_a_sweep_tells_of_each_kept_run(fake):
    runner, seen, model = fake()
    runner.sweep(model, "flow and length")
    until(lambda: seen.finished)
    runs = model.parent / "my model.runs"
    assert seen.kept == [(str(runs / f"000{i} sweep"), "done") for i in (1, 2, 3)]
    assert seen.finished == [("done", str(runs / "0003 sweep"))]
    assert seen.started == [command_text(["sweep", str(model), "--name", "flow and length", "--progress"])]
    assert "Run 2 of 3: a = 2" in seen.lines


def test_refine_runs_and_stops(fake, monkeypatch):
    runner, seen, model = fake(grace=0.3)
    runner.refine(model, levels=2)
    until(lambda: seen.finished)
    assert seen.finished == [("done", "")] and "words --levels|2|--progress" in seen.lines
    assert "h = 0.005: 400 elements" in seen.lines
    monkeypatch.setenv("FAKE_MODE", "slow")
    runner.refine(model)
    until(lambda: len(seen.lines) > 6)
    runner.stop()
    until(lambda: len(seen.finished) == 2, 3)
    assert seen.finished[-1] == ("stopped", "")


def test_the_real_cli_runs_the_heat_sink(tmp_path):
    words = subprocess.run([sys.executable, "-m", "concursus", "run", "--help"], capture_output=True, text=True).stdout
    if "--progress" not in words or "--keep" not in words:
        pytest.skip("the CLI does not have --keep and --progress yet")
    from concursus.examples import EXAMPLES
    model = tmp_path / "heat sink.yaml"
    model.write_text(EXAMPLES["heat_sink"]["file"].read_text())
    app()
    runner = Runner()
    seen = Seen(runner)
    dock = Dock(None, runner, QtWidgets.QWidget(), QtWidgets.QWidget())
    runner.run(model, label="from the window")
    until(lambda: seen.finished, 180)
    log = "\n".join(seen.lines)
    assert seen.finished[0][0] == "done", log
    folder = Path(seen.finished[0][1])
    assert folder.is_dir() and folder.parent == tmp_path / "heat sink.runs", log
    fractions = [f for f, _ in seen.progress]
    assert fractions and fractions == sorted(fractions)
    assert "largest relative update" in log and dock.graph.data.traces
    assert dock.outcome.text().startswith("Done in ") and seen.started[0] in dock.command_texts()


# ---- the dock
class Panel(QtWidgets.QWidget):
    counts_changed = QtCore.Signal(int, int)


class Document(QtCore.QObject):
    problems_changed = QtCore.Signal()
    spec = {"parameters": {"tau": "2[min]"}, "study": {"type": "transient", "t_end": "tau/2"}}
    problems = []


def test_the_parser_reads_real_solver_lines():
    # the three formats are copied from solver.py: newton, _transient and the ramp in _stationary
    update, step, t, nsteps, name, v = 4.2e-5, 0.5, 12.5, 48, "u_in", 0.01
    assert parse_line(f"  iteration {3}: largest relative update {update:.1e}") == ("iteration", 3, 4.2e-5)
    damped = f"  iteration {7}: largest relative update {update:.1e}, damped {step:g}"
    assert damped.endswith("4.2e-05, damped 0.5") and parse_line(damped) == ("iteration", 7, 4.2e-5)
    assert parse_line(f"  t = {t:.6g} s ({nsteps} steps so far)") == ("time", 12.5, 48)
    assert parse_line(f" {name} = {v}") == ("ramp", "u_in", "0.01")
    assert parse_line("Steady state with NGSolve: 1234 unknowns, 567 elements") == ("study", "Steady state")
    assert parse_line("Time-dependent with NGSolve: 1234 unknowns, 567 elements") == ("study", "Time-dependent")
    assert parse_line("Run 2 of 6: u_in = 0.02, L = 0.1") == ("run", 2, 6)
    for other in ("Done in 1.2 s", "  48 time steps, 2 repeated with a smaller step", "Warning: t = 3 is odd", ""):
        assert parse_line(other) is None
    kind, n, value = parse_line("  iteration 2: largest relative update nan")
    assert (kind, n) == ("iteration", 2) and value != value


def test_traces_start_anew_for_each_step():
    c = Convergence()
    c.t_ends = [60.0]
    for text in ("Steady state with NGSolve: 10 unknowns, 4 elements", " u_in = 0.01",
                 "  iteration 1: largest relative update 1.0e+00", "  iteration 2: largest relative update 1.0e-04",
                 " u_in = 0.05", "  iteration 1: largest relative update 5.0e-01",
                 "  iteration 2: largest relative update 0.0e+00", "  iteration 3: largest relative update inf",
                 "  iteration 1: largest relative update 2.0e-01"):
        c.feed(text)
    assert [[n for n, _ in tr] for tr in c.traces] == [[1, 2], [1, 2], [1]]
    assert c.traces[0][1] == (2, 1e-4) and c.traces[1][1] == (2, 1e-16) and c.label == "u_in = 0.05"
    assert not c.transient and c.t_end is None
    c.feed("Time-dependent with NGSolve: 10 unknowns, 4 elements")
    c.feed("  t = 12.5 s (48 steps so far)")
    assert c.transient and (c.time, c.steps, c.t_end) == (12.5, 48, 60.0)
    assert c.feed_progress("Run 1 of 2: t = 131.5 s of 2.52e+04 s") and (c.time, c.t_end) == (131.5, 25200.0)
    assert not c.feed_progress("iteration 3") and c.time == 131.5
    for k in range(3 * Convergence.KEEP):
        c.feed("  iteration 1: largest relative update 1.0e-01")
    assert len(c.traces) == Convergence.KEEP
    c.feed("Run 2 of 3: a = 2")
    assert c.traces == [] and c.label == "Run 2 of 3" and not c.transient
    assert [took(s) for s in (3.44, 12.2, 125, 3840)] == ["3.4 s", "12 s", "2 min 05 s", "1 h 04 min"]


def test_the_dock_follows_a_run(fake):
    runner, seen, model = fake()
    panel, pane = QtWidgets.QWidget(), QtWidgets.QWidget()
    dock = Dock(None, runner, panel, pane)
    dock.resize(1000, 220)
    dock.show()
    assert [dock.tabs.tabText(i) for i in range(4)] == ["Problems", "Log", "Progress", "Commands"]
    assert dock.tabs.widget(0) is panel and dock.split.widget(1) is pane and dock.log.isReadOnly()
    assert not dock.stop_button.isEnabled()
    dock.add_command("concursus run model.yaml --set mesh.h=0.002")
    runner.run(model)
    assert dock.tabs.currentIndex() == 2 and dock.stop_button.isEnabled() and dock.outcome.text() == ""
    until(lambda: seen.finished)
    text = dock.log.toPlainText()
    assert f"$ {seen.started[0]}" in text and "largest relative update 1.0e-03" in text and "@progress" not in text
    assert dock.command_texts() == ["concursus run model.yaml --set mesh.h=0.002", seen.started[0]]
    shown = dock.commands.item(1).text()
    assert shown.endswith(seen.started[0]) and shown[2] == ":" and shown[5] == ":"
    assert dock.outcome.text().startswith("Done in ") and dock.outcome.text().endswith(" s")
    assert dock.bar.value() == dock.bar.maximum() == 1000 and not dock.stop_button.isEnabled()
    assert [n for n, _ in dock.graph.data.traces[-1]] == [1, 2, 3, 4, 5]
    picture = dock.graph.grab().toImage()
    colours = {picture.pixel(x, y) for x in range(0, picture.width(), 3) for y in range(0, picture.height(), 3)}
    assert len(colours) > 3                                     # something was drawn
    dock.commands.setCurrentRow(0)
    dock.copy_command()
    assert QtWidgets.QApplication.clipboard().text() == "concursus run model.yaml --set mesh.h=0.002"
    dock.copy_all_commands()
    assert QtWidgets.QApplication.clipboard().text().splitlines() == dock.command_texts()
    dock.copy_log()
    assert QtWidgets.QApplication.clipboard().text() == text
    for name, index in (("log", 1), ("Commands", 3), ("problems", 0), ("progress", 2), ("no such tab", 2)):
        dock.show_tab(name)
        assert dock.tabs.currentIndex() == index


def test_the_dock_tells_how_a_run_ended(fake):
    runner, seen, model = fake()
    document = Document()
    dock = Dock(document, runner, QtWidgets.QWidget(), QtWidgets.QWidget())
    dock.resize(1000, 220)
    dock.show()
    runner.run(model, sets={"mode": "slow"})
    until(lambda: len(seen.progress) > 3)
    assert dock.graph.data.transient and dock.graph.data.t_end == 60.0 and dock.graph.data.time is not None
    dock.graph.grab()
    dock.stop_button.click()
    assert not dock.stop_button.isEnabled() and "Stopping" in dock.status.text()
    until(lambda: seen.finished, 4)
    assert dock.outcome.text() == "Stopped, partial result kept" and dock.tabs.currentIndex() == 2
    assert 0 < dock.bar.value() < 1000
    runner.run(model, sets={"mode": "kept_failure"})            # it failed while solving: stay on Progress
    until(lambda: len(seen.finished) == 2)
    assert dock.outcome.text() == "Failed: no convergence in 30 iterations (last relative update 3.0e-01)."
    assert dock.outcome.property("role") == "problem" and dock.tabs.currentIndex() == 2
    runner.run(model, sets={"mode": "fail"})                    # it failed before solving, no problem is listed: Log
    until(lambda: len(seen.finished) == 3)
    assert dock.outcome.text() == "Failed: the ramp names 'q', which is not a parameter"
    assert dock.tabs.currentIndex() == 1 and dock.tabs.tabText(0) == "Problems"
    document.problems = [type("P", (), {"level": "error"})(), type("P", (), {"level": "warning"})()]
    document.problems_changed.emit()
    assert dock.tabs.tabText(0) == "Problems 2" and dock.tabs.tabToolTip(0) == "1 error, 1 warning"
    runner.run(model, sets={"mode": "fail"})                    # the same with problems listed: Problems
    until(lambda: len(seen.finished) == 4)
    assert dock.tabs.currentIndex() == 0


def test_the_problems_tab_counts_and_the_log_stays_put(fake):
    runner, seen, model = fake()
    panel = Panel()
    dock = Dock(None, runner, panel, QtWidgets.QWidget())
    dock.resize(900, 200)
    dock.show()
    panel.counts_changed.emit(2, 0)
    assert dock.tabs.tabText(0) == "Problems 2"
    panel.counts_changed.emit(0, 0)
    assert dock.tabs.tabText(0) == "Problems"
    runner.run(model, sets={"mode": "fail"})                    # a stand-in panel, counts known to be zero: Log
    until(lambda: seen.finished)
    assert dock.tabs.currentIndex() == 1
    plain = Dock(None, runner, QtWidgets.QWidget(), QtWidgets.QWidget())
    runner.run(model, sets={"mode": "fail"})                    # nothing known about the problems: Problems
    until(lambda: len(seen.finished) == 2)
    assert plain.tabs.currentIndex() == 0
    dock.show_tab("log")
    for k in range(300):
        runner.line.emit(f"line {k}")
    bar = dock.log.verticalScrollBar()
    until(lambda: bar.maximum() > 0)
    assert bar.value() == bar.maximum()                         # it follows the newest line
    bar.setValue(3)
    runner.line.emit("one more")
    assert bar.value() == 3                                     # and waits while the user reads further up
    bar.setValue(bar.maximum())
    runner.line.emit("and another")
    assert bar.value() == bar.maximum() and dock.log.toPlainText().endswith("and another")
    assert dock.log.maximumBlockCount() == 20000
