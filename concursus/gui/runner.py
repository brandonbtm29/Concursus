"""Runs the command line in a child process, the way an agent would, and reports what it prints."""
from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

from PySide6 import QtCore

STATUSES = ("done", "stopped", "failed")


def quote(word):
    """One word of a command line, quoted the way the shell of this system wants it: double quotes on Windows,
    where the command prompt does not know single ones."""
    word = str(word)
    if os.name != "nt":
        return shlex.quote(word)
    if word and not any(c in word for c in ' \t"&|<>^()%!'):
        return word
    return subprocess.list2cmdline([word]) if '"' in word else f'"{word}"'


def command_text(args, program="concursus"):
    """One shell-quoted line that a person could type."""
    return " ".join(quote(w) for w in [program, *args])


def _set_words(sets):
    """``--set name=value`` words from a dict or from a list of ready ``name=value`` texts."""
    def text(v):
        return ("true" if v else "false") if isinstance(v, bool) else repr(v) if isinstance(v, float) else str(v)
    items = [f"{k}={text(v)}" for k, v in sets.items()] if isinstance(sets, dict) else [str(s) for s in sets or []]
    return [w for item in items for w in ("--set", item)]


class Runner(QtCore.QObject):
    """One CLI command at a time in a QProcess. The window never solves in its own process.

    ``program`` is the word list that stands for ``concursus`` (tests pass a small script of their own),
    ``grace`` the seconds to wait after each step of stopping: ask, then terminate, then kill."""
    line = QtCore.Signal(str)
    progress = QtCore.Signal(float, str)
    started = QtCore.Signal(str)
    finished = QtCore.Signal(str, str)
    run_kept = QtCore.Signal(str, str)

    def __init__(self, parent=None, program=None, grace=5.0):
        if isinstance(parent, (list, tuple)):                   # Runner([python, script]) also works
            parent, program = None, parent
        super().__init__(parent)
        self.own = program is None
        self.program = [str(w) for w in (program or [sys.executable, "-m", "concursus"])]
        self.grace = grace
        self.command = ""
        self._active = self._stop_asked = self._listens = False
        self._stage, self._kept, self._cwd = 0, None, ""
        self._buffers = {"out": b"", "err": b""}
        self._proc = QtCore.QProcess(self)
        self._proc.readyReadStandardOutput.connect(lambda: self._read("out"))
        self._proc.readyReadStandardError.connect(lambda: self._read("err"))
        self._proc.started.connect(self._child_started)
        self._proc.finished.connect(self._child_finished)
        self._proc.errorOccurred.connect(self._child_error)
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._firmer)

    # ---- the commands
    def run(self, model_path, sets=None, label=""):
        """Solve once and keep the run in the campaign. True if the command was started."""
        return self._start(["run", "--keep", "--progress", *(["--label", str(label)] if label else []),
                            *_set_words(sets)], model_path)

    def sweep(self, model_path, name):
        """Run a sweep that is saved in the model file under ``sweeps``."""
        return self._start(["sweep", "--name", str(name), "--progress"], model_path)

    def refine(self, model_path, levels=3):
        """Mesh-refinement study of the named outputs."""
        return self._start(["refine", "--levels", str(int(levels)), "--progress"], model_path)

    def running(self):
        return self._active

    def stopping(self):
        """True from the moment stop was asked until the command has ended."""
        return self._active and self._stop_asked

    def stop(self):
        """Ask the child to stop and keep what it has so far. Firmer steps follow if it does not listen."""
        if not self._active or self._stop_asked:
            return
        self._stop_asked = True
        self.line.emit("Stop asked.")
        if not self._listens:
            return self._firmer()
        self._say_stop()
        self._timer.start(int(self.grace * 1000))

    def shutdown(self, seconds=3.0):
        """For closing the window: stop the child and wait a short while for it, then end it."""
        if not self._active:
            return
        self.stop()
        if not self._proc.waitForFinished(int(seconds * 1000)):
            self._proc.kill()
            self._proc.waitForFinished(2000)

    # ---- inner workings
    def _start(self, words, model_path):
        if self._active:
            self.line.emit("A run is already going. Stop it or wait until it ends, then start again.")
            return False
        if not model_path:
            self.line.emit("Save the model file first. The run reads it from the disk.")
            return False
        model, self._cwd = str(model_path), ""
        if Path(model).is_file():                               # an example name passes through as it is
            model = str(Path(model).absolute())
            self._cwd = str(Path(model).parent)
        args = [words[0], model, *words[1:]]
        env = QtCore.QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONUNBUFFERED", "1")
        env.insert("PYTHONIOENCODING", "utf-8")
        if self.own:                                            # a source checkout is found from any folder
            root = str(Path(__file__).resolve().parents[2])
            env.insert("PYTHONPATH", os.pathsep.join(p for p in (root, env.value("PYTHONPATH")) if p))
        self._proc.setProcessEnvironment(env)
        self._proc.setWorkingDirectory(self._cwd or os.getcwd())
        self._proc.setProgram(self.program[0])
        self._proc.setArguments(self.program[1:] + args)
        self._active, self._stop_asked, self._listens = True, False, "--progress" in args
        self._stage, self._kept = 0, None
        self._buffers = {"out": b"", "err": b""}
        self.command = command_text(args)
        self.started.emit(self.command)
        self._proc.start()
        return True

    def _say_stop(self):
        if self._proc.state() == QtCore.QProcess.ProcessState.Running:
            self._proc.write(b"stop\n")

    def _child_started(self):
        if self._stop_asked and self._listens and self._stage == 0:
            self._say_stop()

    def _firmer(self):
        if not self._active:
            return
        self._stage += 1
        if self._stage == 1:
            self._proc.terminate()
            self._timer.start(int(self.grace * 1000))
        else:
            self._proc.kill()

    def _read(self, channel):
        data = self._proc.readAllStandardOutput() if channel == "out" else self._proc.readAllStandardError()
        *lines, self._buffers[channel] = (self._buffers[channel] + bytes(data.data())).split(b"\n")
        for raw in lines:
            self._take(raw, channel)

    def _take(self, raw, channel):
        text = raw.decode("utf-8", "replace").rstrip("\r")
        if channel == "out" and text.startswith("@progress "):
            fraction, _, words = text[10:].strip().partition(" ")
            try:
                return self.progress.emit(min(max(float(fraction), 0.0), 1.0), words.strip())
            except ValueError:
                pass
        elif channel == "out" and text.startswith("@run "):
            folder, _, status = text[5:].strip().rpartition(" ")
            if status not in STATUSES:                          # no status word: the whole rest is the folder
                folder, status = text[5:].strip(), ""
            if folder and not os.path.isabs(folder):
                folder = str(Path(self._cwd or os.getcwd()) / folder)
            self._kept = (status, folder)
            return self.run_kept.emit(folder, status) if folder else None       # empty: nothing was saved
        self.line.emit(text)

    def _flush(self):
        for channel in ("out", "err"):
            self._read(channel)
            rest, self._buffers[channel] = self._buffers[channel], b""
            if rest.strip():
                self._take(rest, channel)

    def _end(self, status, folder):
        self._timer.stop()
        self._active = False
        self.finished.emit(status, folder)

    def _child_finished(self, code, how):
        if not self._active:
            return
        self._flush()
        clean = how == QtCore.QProcess.ExitStatus.NormalExit
        status, folder = self._kept or ("", "")
        if status not in STATUSES:
            status = "done" if clean and code == 0 else "stopped" if self._stop_asked else "failed"
            if not clean and status == "failed":
                self.line.emit("The solver process ended without warning. Nothing more was saved.")
        self._end(status, folder)

    def _child_error(self, error):
        if self._active and error == QtCore.QProcess.ProcessError.FailedToStart:
            self.line.emit(f"The solver could not be started. The program '{self.program[0]}' was not found "
                           "or may not be run. Install Concursus again or check the Python it uses.")
            self._end("failed", "")
