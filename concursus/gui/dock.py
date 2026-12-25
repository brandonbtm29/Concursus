"""The bottom area of the window: problems, log, progress with a live convergence graph, every command that ran."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from . import style

ITERATION = re.compile(r"iteration\s+(\d+): largest relative update ([^\s,]+)")
TIME = re.compile(r"^\s*t = (\S+) s \((\d+) steps? so far\)")
RAMP = re.compile(r"^ (\S+) = (\S.*)$")
STUDY = re.compile(r"^(Steady state|Time-dependent|Vibration modes) with ")
SWEEP_RUN = re.compile(r"^Run (\d+) of (\d+)")
PROGRESS_TIME = re.compile(r"\bt = (\S+) s of (\S+) s")
LOG_LINES = 20000


def parse_line(text):
    """What one solver log line says, or None for any other line: ("iteration", n, update),
    ("time", seconds, steps), ("ramp", name, value), ("study", kind) or ("run", i, of)."""
    try:
        m = ITERATION.search(text)
        if m:
            return "iteration", int(m.group(1)), float(m.group(2))
        m = TIME.match(text)
        if m:
            return "time", float(m.group(1)), int(m.group(2))
    except ValueError:
        return None
    m = STUDY.match(text)
    if m:
        return "study", m.group(1)
    m = SWEEP_RUN.match(text)
    if m:
        return "run", int(m.group(1)), int(m.group(2))
    m = RAMP.match(text)
    return ("ramp", m.group(1), m.group(2).strip()) if m else None


def took(seconds):
    """A time span in plain words: 3.4 s, 12 s, 2 min 05 s, 1 h 04 min."""
    if seconds < 10:
        return f"{seconds:.1f} s"
    if seconds < 59.5:
        return f"{seconds:.0f} s"
    m, s = divmod(int(round(seconds)), 60)
    return f"{m} min {s:02d} s" if m < 60 else f"{m // 60} h {m % 60:02d} min"


class Convergence:
    """The relative update of each iteration as the log tells it. One trace per time step, ramp step or study step."""
    KEEP = 40

    def __init__(self):
        self.t_ends = []
        self.clear()

    def clear(self):
        self.traces, self.label, self.fresh = [], "", True
        self.transient, self.time, self.steps, self.stage, self.told = False, None, 0, -1, None

    @property
    def t_end(self):
        return self.told or (self.t_ends[self.stage] if 0 <= self.stage < len(self.t_ends) else None)

    def feed_progress(self, text):
        """The progress text of a time-dependent run states the time more often than the log does."""
        m = PROGRESS_TIME.search(text)
        try:
            self.time, self.told = (float(m.group(1)), float(m.group(2))) if m else (self.time, self.told)
        except ValueError:
            return False
        self.transient = self.transient or bool(m)
        return bool(m)

    def feed(self, text):
        """Take one log line. Returns what parse_line found, so that the caller knows whether to redraw."""
        found = parse_line(text)
        if not found:
            return None
        kind = found[0]
        if kind == "iteration":
            n, update = found[1:]
            if self.fresh or not self.traces or (self.traces[-1] and n <= self.traces[-1][-1][0]):
                self.traces = self.traces[-self.KEEP + 1:] + [[]]
            self.fresh = False
            if math.isfinite(update):
                self.traces[-1].append((n, max(update, 1e-16)))
            return found
        self.fresh = True
        if kind == "time":
            self.transient, self.time, self.steps = True, found[1], found[2]
        elif kind == "ramp":
            self.label = f"{found[1]} = {found[2]}"
        elif kind == "study":
            self.label = ""
            if found[1] == "Time-dependent":
                self.transient, self.time, self.stage, self.told = True, 0.0, self.stage + 1, None
        elif kind == "run":
            self.clear()
            self.label = f"Run {found[1]} of {found[2]}"
        return found


class ConvergenceGraph(QtWidgets.QWidget):
    """A small live picture of ``Convergence``, drawn with plain Qt painting so that it costs next to nothing."""
    HINT = "The size of each iteration's update is drawn here while a run goes on."

    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = Convergence()
        self.setMinimumSize(160, 70)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)

    def clear(self, t_ends=()):
        self.data.clear()
        self.data.t_ends = list(t_ends)
        self.update()

    def feed(self, text):
        found = self.data.feed(text)
        if found:
            self.update()
        return found

    def paintEvent(self, event):
        C, d = style.COLORS, self.data
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QtGui.QColor(C["paper"]))
        f = QtGui.QFont(self.font())
        if f.pixelSize() > 0:
            f.setPixelSize(max(f.pixelSize() - 2, 9))
        else:
            f.setPointSizeF(max(f.pointSizeF() - 1.5, 7))
        p.setFont(f)
        fm = p.fontMetrics()
        w, h, line = self.width(), self.height(), fm.height()
        strip = line + 4 if d.transient else 0
        box = QtCore.QRectF(fm.horizontalAdvance("1e-00") + 10, 6, 0, 0)
        box.setRight(w - 10)
        box.setBottom(h - line - 6 - strip)
        if d.transient:
            self._time_strip(p, fm, QtCore.QRectF(box.left(), h - strip, box.width(), strip - 4))
        points = [pt for tr in d.traces for pt in tr]
        muted = QtGui.QColor(C["muted"])
        if not points or box.width() < 40 or box.height() < 24:
            p.setPen(muted)
            text = (d.label or "Time steps are counted on the bar below.") if d.transient else self.HINT
            area = QtCore.QRectF(8, 4, w - 16, h - 8 - strip)
            p.drawText(area, QtCore.Qt.AlignmentFlag.AlignCenter | QtCore.Qt.TextFlag.TextWordWrap, text)
            return p.end()
        hi = math.ceil(math.log10(max(v for _, v in points)) - 1e-9)
        lo = min(math.floor(math.log10(min(v for _, v in points)) + 1e-9), hi - 2)
        last = max(5, max(n for n, _ in points))

        def spot(n, v):
            return QtCore.QPointF(box.left() + (n - 1) / (last - 1) * box.width(),
                                  box.top() + (hi - math.log10(v)) / (hi - lo) * box.height())
        grid = QtGui.QPen(QtGui.QColor(C["line"]), 1)
        right = QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter
        for e in range(hi, lo - 1, -max(1, math.ceil((hi - lo) * (line + 4) / box.height()))):
            y = spot(1, 10.0 ** e).y()
            p.setPen(grid)
            p.drawLine(QtCore.QPointF(box.left(), y), QtCore.QPointF(box.right(), y))
            p.setPen(muted)
            p.drawText(QtCore.QRectF(0, y - line / 2, box.left() - 6, line), right, f"1e{e}")
        for n in range(1, last + 1, max(1, math.ceil(last * (fm.horizontalAdvance("000") + 8) / box.width()))):
            x = spot(n, 1.0).x()
            p.drawText(QtCore.QRectF(x - 20, box.bottom() + 3, 40, line), QtCore.Qt.AlignmentFlag.AlignCenter, str(n))
        caption = d.label or "largest relative update against iteration"
        if fm.horizontalAdvance(caption) < 0.6 * box.width():   # the top right corner is free as a rule
            p.drawText(QtCore.QRectF(box.left(), box.top(), box.width() - 2, line), right, caption)
        ink, paper = QtGui.QColor(C["navy"]), QtGui.QColor(C["paper"])
        for age, trace in zip(range(len(d.traces) - 1, -1, -1), d.traces):
            fade = 0.0 if age == 0 else min(0.55 + 0.04 * age, 0.85)           # older traces are lighter
            colour = QtGui.QColor(*(round(a + (b - a) * fade) for a, b in zip(ink.getRgb()[:3], paper.getRgb()[:3])))
            p.setPen(QtGui.QPen(colour, 1.8 if age == 0 else 1.0))
            spots = [spot(n, v) for n, v in trace]
            p.drawPolyline(QtGui.QPolygonF(spots))
            if age == 0:
                p.setBrush(colour)
                for s in spots:
                    p.drawEllipse(s, 2.2, 2.2)
                p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        if d.traces and d.traces[-1]:
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(C["orange"]))
            p.drawEllipse(spot(*d.traces[-1][-1]), 3.2, 3.2)
        p.end()

    def _time_strip(self, p, fm, r):
        """A thin bar of simulated time with its value beside it."""
        C, d = style.COLORS, self.data
        text = f"t = {d.time or 0:.6g} s" + (f" of {d.t_end:.6g} s" if d.t_end else "") + \
            (f", {d.steps} steps" if d.steps else "")
        room = min(fm.horizontalAdvance(text) + 10, r.width() * 0.7)
        p.setPen(QtGui.QColor(C["muted"]))
        p.drawText(QtCore.QRectF(r.right() - room, r.top(), room, r.height()),
                   QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(text, QtCore.Qt.TextElideMode.ElideRight, int(room)))
        track = QtCore.QRectF(r.left(), r.center().y() - 2, max(r.width() - room - 6, 0), 4)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(C["line"]))
        p.drawRoundedRect(track, 2, 2)
        if d.t_end and d.time:
            track.setWidth(track.width() * min(d.time / d.t_end, 1.0))
            p.setBrush(QtGui.QColor(C["orange"]))
            p.drawRoundedRect(track, 2, 2)
        p.setBrush(QtCore.Qt.BrushStyle.NoBrush)


def _button(text, slot, role="quiet", tip=""):
    b = QtWidgets.QPushButton(text)
    b.setProperty("role", role)
    b.setToolTip(tip)
    b.clicked.connect(slot)
    return b


def _beside(widget, *buttons):
    """A page with ``widget`` filling it and a narrow column of buttons on its right, to save height."""
    page = QtWidgets.QWidget()
    row = QtWidgets.QHBoxLayout(page)
    row.setContentsMargins(6, 6, 6, 6)
    row.addWidget(widget, 1)
    col = QtWidgets.QVBoxLayout()
    for b in buttons:
        col.addWidget(b)
    col.addStretch(1)
    row.addLayout(col)
    return page


def _warnings(folder):
    """What the solver warns of in a kept run, as its run.json has it."""
    try:
        return json.loads((Path(folder) / "run.json").read_text(encoding="utf-8")).get("warnings") if folder else None
    except (OSError, ValueError, AttributeError):
        return None


class Dock(QtWidgets.QWidget):
    """Problems, Log, Progress and Commands on the left, the model-file lines of the selected node on the right."""
    TABS = ("problems", "log", "progress", "commands")

    def __init__(self, document, runner, problems_panel, file_pane, parent=None):
        super().__init__(parent)
        self.document, self.runner = document, runner
        self._problems = None                                   # how many, once that is known
        self._solving, self._stopping, self._error, self._last, self._fraction = False, False, "", "", 0.0
        self._doubt = False                                     # the solver warned about the answer itself
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(problems_panel, "Problems")
        self.tabs.addTab(self._log_page(), "Log")
        self.tabs.addTab(self._progress_page(), "Progress")
        self.tabs.addTab(self._commands_page(), "Commands")
        self.split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        self.split.addWidget(self.tabs)
        self.split.addWidget(file_pane)
        self.split.setStretchFactor(0, 3)
        self.split.setStretchFactor(1, 2)
        self.split.setChildrenCollapsible(False)
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.split)
        self._clock = QtCore.QElapsedTimer()
        self._tick = QtCore.QTimer(self)
        self._tick.setInterval(500)
        self._tick.timeout.connect(self._show_elapsed)
        if hasattr(problems_panel, "counts_changed"):
            problems_panel.counts_changed.connect(self._counts)
        elif hasattr(document, "problems_changed"):
            document.problems_changed.connect(self._count_document)
            self._count_document()
        if runner is not None:
            runner.line.connect(self._line)
            runner.progress.connect(self._progress)
            runner.started.connect(self._started)
            runner.finished.connect(self._finished)

    # ---- the pages
    def _log_page(self):
        self.log = QtWidgets.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(style.mono_font())
        self.log.setMaximumBlockCount(LOG_LINES)
        self.log.setPlaceholderText("What a run prints appears here.")
        return _beside(self.log, _button("Clear", lambda: self.log.clear(), tip="Empty the log"),
                       _button("Copy", self.copy_log, tip="Copy the marked text, or all of it if nothing is marked"))

    def _progress_page(self):
        page = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(page)
        row.setContentsMargins(8, 8, 8, 8)
        row.setSpacing(12)
        side = QtWidgets.QWidget()
        side.setMinimumWidth(190)
        side.setMaximumWidth(320)
        col = QtWidgets.QVBoxLayout(side)
        col.setContentsMargins(0, 0, 0, 0)
        self.bar = QtWidgets.QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.status = QtWidgets.QLabel("Nothing has run yet.")
        self.status.setProperty("role", "hint")
        self.outcome = QtWidgets.QLabel("")
        for label in (self.status, self.outcome):
            label.setWordWrap(True)
            label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
            label.setMinimumWidth(40)
        self.elapsed = QtWidgets.QLabel("")
        self.elapsed.setProperty("role", "hint")
        self.stop_button = _button("Stop", self.stop, role="", tip="Stop the run and keep what was computed so far")
        self.stop_button.setEnabled(False)
        line = QtWidgets.QHBoxLayout()
        line.addWidget(self.elapsed, 1)
        line.addWidget(self.stop_button)
        col.addWidget(self.bar)
        col.addLayout(line)
        col.addWidget(self.status)
        col.addWidget(self.outcome)
        col.addStretch(1)
        self.graph = ConvergenceGraph()
        row.addWidget(side, 2)
        row.addWidget(self.graph, 5)
        return page

    def _commands_page(self):
        self.commands = QtWidgets.QListWidget()
        self.commands.setFont(style.mono_font())
        self.commands.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.commands.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
        return _beside(self.commands,
                       _button("Copy", self.copy_command, tip="Copy the selected command, ready for a terminal"),
                       _button("Copy all", self.copy_all_commands, tip="Copy every command, one per line"))

    # ---- what the window calls
    def show_tab(self, name):
        """Bring one tab to the front: problems, log, progress or commands."""
        key = str(name).strip().lower()
        if key in self.TABS:
            self.tabs.setCurrentIndex(self.TABS.index(key))

    def add_command(self, text):
        """List one command with the clock time, newest last."""
        text = str(text).strip()
        if not text:
            return
        item = QtWidgets.QListWidgetItem(f"{QtCore.QTime.currentTime().toString('HH:mm:ss')}  {text}")
        item.setData(QtCore.Qt.ItemDataRole.UserRole, text)
        item.setToolTip(text)
        self.commands.addItem(item)
        while self.commands.count() > 2000:
            self.commands.takeItem(0)
        self.commands.scrollToBottom()

    def command_texts(self):
        return [self.commands.item(i).data(QtCore.Qt.ItemDataRole.UserRole) for i in range(self.commands.count())]

    def copy_command(self):
        rows = sorted(self.commands.row(i) for i in self.commands.selectedItems()) or [self.commands.count() - 1]
        texts = self.command_texts()
        if texts:
            QtWidgets.QApplication.clipboard().setText("\n".join(texts[r] for r in rows))

    def copy_all_commands(self):
        QtWidgets.QApplication.clipboard().setText("\n".join(self.command_texts()))

    def copy_log(self):
        marked = self.log.textCursor().selectedText().replace("\u2029", "\n")
        QtWidgets.QApplication.clipboard().setText(marked or self.log.toPlainText())

    def stop(self):
        if self.runner is not None and self.runner.running():
            self.runner.stop()
            self._show_stopping()

    # ---- following the problems and the run
    def _counts(self, errors, warnings):
        self._problems = errors + warnings
        self.tabs.setTabText(0, f"Problems {self._problems}" if self._problems else "Problems")
        words = [f"{n} {word}{'' if n == 1 else 's'}" for n, word in ((errors, "error"), (warnings, "warning")) if n]
        self.tabs.setTabToolTip(0, ", ".join(words) or "No problems found")

    def _count_document(self):
        levels = [getattr(p, "level", "error") for p in getattr(self.document, "problems", None) or []]
        self._counts(sum(v != "warning" for v in levels), sum(v == "warning" for v in levels))

    def _append(self, text):
        bar = self.log.verticalScrollBar()
        follow = bar.value() >= bar.maximum() - 2               # stay put while the user reads further up
        self.log.appendPlainText(text)
        if follow:
            bar.setValue(bar.maximum())

    def _line(self, text):
        self._append(text)
        found = self.graph.feed(text)
        if found and found[0] in ("iteration", "study", "time"):
            self._solving = True
        if text.startswith("  Warning: "):                      # so says a sweep or a refinement of one of its runs
            self._doubt = True
        if text.startswith("Error:"):
            self._error = text[6:].strip()
        if text.strip():
            self._last = text.strip()

    def _progress(self, fraction, text):
        self._fraction = fraction
        if fraction > 0:                                        # until then the bar stays busy
            self.bar.setRange(0, 1000)
            self.bar.setValue(round(fraction * 1000))
        if self.graph.data.feed_progress(text):
            self.graph.update()
        if text and not self._stopping:
            self.status.setText(text)

    def _started(self, command):
        self.add_command(command)
        self._append(f"$ {command}")
        self._solving, self._stopping, self._error, self._last, self._fraction = False, False, "", "", 0.0
        self._doubt = False
        self.graph.clear(self._t_ends())
        self.bar.setRange(0, 0)                                 # busy until the first progress line comes
        self.status.setText("Starting")
        self.status.show()
        self._say("")
        self.stop_button.setEnabled(True)
        self._clock.start()
        self._tick.start()
        self._show_elapsed()
        self.show_tab("progress")

    def _finished(self, status, folder):
        self._tick.stop()
        seconds = self._clock.elapsed() / 1000 if self._clock.isValid() else 0.0
        self.elapsed.setText(took(seconds))
        self.stop_button.setEnabled(False)
        self.bar.setRange(0, 1000)
        self.bar.setValue(1000 if status == "done" else round(self._fraction * 1000))
        self.status.hide()
        if status == "done":
            doubt = self._doubt or bool(_warnings(folder))
            self._say(f"Done in {took(seconds)}" + (". Check this result: the log has a warning." if doubt else ""), doubt)
        elif status == "stopped":
            self._say("Stopped, partial result kept" if folder else "Stopped, nothing was kept")
        else:
            self._say(f"Failed: {self._error or self._last or 'the log has the details'}", True)
            if not self._solving:                               # it never got as far as solving
                self.show_tab("log" if self._problems == 0 else "problems")
        self._stopping = False

    def _say(self, text, problem=False):
        self.outcome.setText(text if len(text) <= 200 else text[:200] + " ...")
        self.outcome.setToolTip(text if len(text) > 200 else "")
        self.outcome.setProperty("role", "problem" if problem else "")
        self.outcome.style().unpolish(self.outcome)
        self.outcome.style().polish(self.outcome)

    def _show_stopping(self):
        self._stopping = True
        self.stop_button.setEnabled(False)
        self.status.setText("Stopping. What was computed so far is being kept.")

    def _show_elapsed(self):
        self.elapsed.setText(took(self._clock.elapsed() / 1000))
        if not self._stopping and getattr(self.runner, "stopping", lambda: False)():
            self._show_stopping()                               # stop was asked from elsewhere in the window

    def _t_ends(self):
        """The end time in seconds of each time-dependent step, where the model file states it plainly."""
        spec = getattr(self.document, "spec", None)
        if not isinstance(spec, dict):
            return []
        try:
            from ..expr import numeric
            table = {**(spec.get("parameters") or {}), **((spec.get("geometry") or {}).get("params") or {})}
            study = spec.get("study") or {}
            return [max(numeric(v, table) for v in (s.get("times") or [s.get("t_end", 1.0)]))
                    for s in (study.get("steps") or [study]) if s.get("type") == "transient"]
        except Exception:                                       # noqa: BLE001  the bar then shows the time alone
            return []
