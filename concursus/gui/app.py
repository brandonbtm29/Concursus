"""Concursus desktop window: build a model, run it and look at the results.

The model file text is the only saved state. The tree, the forms and the text editor are views of one
document, a run is the same command an agent would type, and every kept run lands in the campaign beside
the model file.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from . import style
from .dock import Dock
from .document import Document
from .filepane import FilePane, TextEditor
from .forms import FormPanel, LongEdit, settings
from .results import ResultsWorkspace
from .runner import Runner, command_text
from .tree import ModelTree, ProblemsPanel

APP_NAME = "Concursus"
BUNDLE_ID = "io.github.brandonbtm29.concursus"
HERE = Path(__file__).parent
FILES = "Concursus models (*.yaml *.yml);;All files (*)"


class _Mesher(QtCore.QThread):
    """Meshes a model away from the window, for the flat shape picture."""
    done = QtCore.Signal(object, str)

    def __init__(self, spec, parent=None):
        super().__init__(parent)
        self.spec = spec

    def run(self):
        try:
            from ..model import KERNEL, Model
            with KERNEL:                                        # one user of the mesher at a time
                model = Model(self.spec, check_units=False)     # units are listed under Problems
                model.mesh
            self.done.emit(model, "")
        except Exception as exc:                                # noqa: BLE001
            self.done.emit(None, str(exc))


class FlatShape(QtWidgets.QWidget):
    """The labelled picture of the shape and mesh, for systems without the 3D view."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.canvas, self._thread, self._next, self._key = None, None, None, None
        self.note = QtWidgets.QLabel("The shape appears here once the model can be built.")
        self.note.setProperty("role", "hint")
        self.note.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.box = QtWidgets.QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.addWidget(self.note)

    def set_spec(self, spec):
        key = repr([spec.get(k) for k in ("geometry", "parameters", "mesh")]) if spec else None
        if key == self._key or getattr(self, "_closed", False):
            return
        self._key = key
        if spec is None:
            return
        if self._thread is not None:
            self._next = spec
            return
        self.note.setText("Meshing...")
        self._thread = _Mesher(spec, self)
        self._thread.done.connect(self._show)
        self._thread.start()

    def _show(self, model, error):
        self._thread.wait()
        self._thread = None
        if getattr(self, "_closed", False):
            return
        if self._next is not None:
            spec, self._next, self._key = self._next, None, None
            return self.set_spec(spec)
        if model is None:
            self.note.setText(error)
            return self.note.show()
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from .. import plots
        from .results import free_closed_figures
        import matplotlib.pyplot as plt
        fig = plots.geometry(model)
        plt.close(fig)
        free_closed_figures()
        fig.set_dpi(100)
        if self.canvas is not None:
            self.box.removeWidget(self.canvas)
            self.canvas.deleteLater()
        self.canvas = FigureCanvasQTAgg(fig)
        self.box.addWidget(self.canvas, 1)
        self.note.hide()

    def shutdown(self):
        self._closed = True
        if self._thread is not None:
            self._thread.wait()


class Window(QtWidgets.QMainWindow):
    def __init__(self, path=None):
        super().__init__()
        self.resize(1440, 900)
        style.apply(QtWidgets.QApplication.instance())
        self.setStyleSheet(style.SHEET)
        self.document = Document(self)
        self.runner = Runner(self)
        self.result_folder = None

        self.tree = ModelTree(self.document)
        self.form = FormPanel(self.document)
        self.problems = ProblemsPanel(self.document)
        self.file_pane = FilePane(self.document)
        self.text = TextEditor(self.document)
        self.editor = self.text.edit
        self.results = ResultsWorkspace(self.document)
        self.numbers = self.results.numbers
        self.dock = Dock(self.document, self.runner, self.problems, self.file_pane)
        self.log = self.dock.log
        self.shape, self.shape3d = FlatShape(), None
        from . import view3d
        if view3d.available():
            self.shape3d = view3d.ShapeView()
            self.shape3d.picked.connect(self._picked)

        self.graphics = QtWidgets.QTabWidget()
        self.graphics.setDocumentMode(True)
        self.graphics.addTab(self.shape3d or self.shape, "Shape")
        self.graphics.addTab(self.text, "Model file")
        model_side = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        for w in (self.tree, self.form, self.graphics):
            model_side.addWidget(w)
        model_side.setSizes([288, 392, 760])
        model_side.setStretchFactor(2, 1)
        self.pages = QtWidgets.QStackedWidget()
        self.pages.addWidget(model_side)
        self.pages.addWidget(self.results)
        body = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        body.addWidget(self.pages)
        body.addWidget(self.dock)
        body.setSizes([640, 200])
        body.setStretchFactor(0, 1)
        holder = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(self._top_bar())
        box.addWidget(body, 1)
        self.setCentralWidget(holder)
        self.statusBar().showMessage("Open a model or start from an example.")

        self._shape_timer = QtCore.QTimer(self, singleShot=True, interval=500)
        self._shape_timer.timeout.connect(self._show_shape)
        self.document.changed.connect(self._changed)
        self.document.problems_changed.connect(self._shape_timer.start)
        self.document.selected.connect(self._selected)
        self.document.undo_stack.cleanChanged.connect(lambda *_: self._title())
        self.runner.started.connect(self._run_started)
        self.runner.finished.connect(self._run_finished)
        self.runner.run_kept.connect(self._run_kept)
        self.runner.progress.connect(lambda f, text: self.statusBar().showMessage(f"{f:.0%}  {text}"))
        self._shortcuts()
        self._title()
        if path:
            self.read(path)

    # ---- the top bar
    def _top_bar(self):
        bar = QtWidgets.QWidget()
        bar.setObjectName("topbar")
        row = QtWidgets.QHBoxLayout(bar)
        row.setContentsMargins(12, 6, 12, 0)
        row.setSpacing(6)

        def button(text, slot, tip="", role=None, key=None):
            b = QtWidgets.QPushButton(text)
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            if role:
                b.setProperty("role", role)
            if key:
                b.setShortcut(key)
                tip = f"{tip} ({QtGui.QKeySequence(key).toString(QtGui.QKeySequence.SequenceFormat.NativeText)})"
            b.setToolTip(tip)
            b.clicked.connect(slot)
            return b

        self.file_label = QtWidgets.QLabel()
        self.file_label.setMinimumWidth(120)
        row.addWidget(self.file_label)
        files = QtWidgets.QMenu(self)
        files.addAction("Open...", self.open_file, QtGui.QKeySequence.StandardKey.Open)
        files.addAction("Save", self.save_file, QtGui.QKeySequence.StandardKey.Save)
        files.addAction("Save as...", self.save_as, QtGui.QKeySequence("Ctrl+Shift+S"))
        files.addSeparator()
        self.a_undo = self.document.undo_stack.createUndoAction(self, "Undo")
        self.a_redo = self.document.undo_stack.createRedoAction(self, "Redo")
        for action, keys, slot in ((self.a_undo, QtGui.QKeySequence.StandardKey.Undo, self.undo),
                                   (self.a_redo, QtGui.QKeySequence.StandardKey.Redo, self.redo)):
            action.setShortcuts(keys)
            action.triggered.disconnect()
            action.triggered.connect(slot)
        files.addActions([self.a_undo, self.a_redo])
        files.addSeparator()
        files.addAction("Add the app icon", self.add_icon)
        files.addAction("Update Concursus", self.update_app)
        self.addActions(files.actions())
        if sys.platform == "darwin":                            # the menu bar at the top of a Mac's screen
            on_top = self.menuBar().addMenu("File")
            on_top.addActions([a for a in files.actions() if a not in (self.a_undo, self.a_redo)][:3])
            self.menuBar().addMenu("Edit").addActions([self.a_undo, self.a_redo])
        menu = QtWidgets.QPushButton("File")
        menu.setMenu(files)
        row.addWidget(menu)
        self.examples = QtWidgets.QComboBox()
        self.examples.addItem("New from an example...")
        from ..examples import EXAMPLES
        for name, info in EXAMPLES.items():
            self.examples.addItem(info["title"], name)
        self.examples.activated.connect(self.load_example)
        self.examples.setMaximumWidth(230)
        row.addWidget(self.examples)
        row.addSpacing(18)

        self.switch = QtWidgets.QButtonGroup(self)
        for i, (text, key) in enumerate((("Model", "Ctrl+1"), ("Results", "Ctrl+2"))):
            b = button(text, lambda _=False, k=i: self.show_workspace(k), f"The {text.lower()} workspace", "switch", key)
            b.setCheckable(True)
            b.setChecked(i == 0)
            self.switch.addButton(b, i)
            row.addWidget(b)
        row.addStretch(1)

        self.find = QtWidgets.QLineEdit()
        self.find.setPlaceholderText("Find a setting")
        self.find.setFixedWidth(190)
        self._names, self._found_paths = QtCore.QStringListModel(self), {}
        done = QtWidgets.QCompleter(self._names, self)
        done.setCaseSensitivity(QtCore.Qt.CaseSensitivity.CaseInsensitive)
        done.setFilterMode(QtCore.Qt.MatchFlag.MatchContains)
        done.setMaxVisibleItems(14)
        done.popup().setMinimumWidth(520)                       # the whole line of a setting, wider than the box
        done.activated[str].connect(self._found)
        self.find.setCompleter(done)
        self.find.returnPressed.connect(lambda: self._found(self.find.text()))
        row.addWidget(self.find)
        row.addSpacing(12)
        self.b_check = button("Check", self.check, "Check the whole model and list what needs fixing", key="Ctrl+E")
        self.b_refine = button("Refine mesh", self.refine, "Solve on finer meshes and see how much the outputs still change")
        self.b_sweep = QtWidgets.QPushButton("Sweep")
        self.b_sweep.setToolTip("Run a saved sweep, or make a new one")
        self.sweeps = QtWidgets.QMenu(self)
        self.sweeps.aboutToShow.connect(self._fill_sweeps)
        self.b_sweep.setMenu(self.sweeps)
        self.b_stop = button("Stop", self.stop, "Stop the run and keep what was computed so far", key="Ctrl+.")
        self.b_stop.setEnabled(False)
        self.b_run = button("Run", self.run, "Save the file, run the model and keep the result", "primary", "Ctrl+R")
        for b in (self.b_check, self.b_refine, self.b_sweep, self.b_stop, self.b_run):
            row.addWidget(b)
        return bar

    def _shortcuts(self):
        go = QtGui.QShortcut(QtGui.QKeySequence("Ctrl+K"), self)
        go.activated.connect(lambda: (self.find.setFocus(), self.find.selectAll()))

    def _title(self):
        name = self.document.path.name if self.document.path else "Untitled model"
        star = " *" if self.document.dirty else ""
        called = str((self.document.spec or {}).get("name") or "")
        self.setWindowTitle(f"{called + ', ' if called else ''}{name}{star} - {APP_NAME}")
        self.file_label.setText(f"<b>{name}</b>{star}")
        self.file_label.setToolTip(str(self.document.path or "Not saved yet"))

    # ---- following the document
    def _changed(self):
        self._title()
        self._shape_timer.start()
        self._found_paths = settings(self.document)
        self._names.setStringList(sorted(self._found_paths))

    def _found(self, text):
        """Go to a part of the model or to a single setting. Part of a name is enough."""
        text = text.strip()
        if not text:
            return
        hits = [text] if text in self._found_paths else sorted(
            (t for t in self._found_paths if text.lower() in t.lower()),
            key=lambda t: (text.lower() not in t.split(" > ")[-1].lower(), len(t), t))
        if not hits:
            return self.statusBar().showMessage(f"Nothing in this model is called '{text}'.", 5000)
        path, key = self._found_paths[hits[0]]
        self.show_workspace(0)
        self.document.select(path)
        self.form.focus_setting(key)
        QtCore.QTimer.singleShot(0, self.find, self.find.clear)     # the list writes its choice into the box after this

    def _show_shape(self):
        spec = self.document.spec
        if spec is None or any(p.level == "error" and p.path[:1] in (("geometry",), ("parameters",), ("mesh",), ())
                               for p in self.document.problems):
            return
        if self.shape3d is None:
            return self.shape.set_spec(spec)
        key = repr([spec.get(k) for k in ("geometry", "parameters", "mesh")])
        if key == getattr(self, "_shape_key", None):
            return
        self._shape_key = key
        try:
            from ..model import Model
            from ..validate import shape_of
            self.shape3d.set_model(Model(spec, geometry=shape_of(spec), check_units=False))
        except Exception:                                       # noqa: BLE001
            self.shape3d.set_model(None)

    def _selected(self, path):
        if self.shape3d is None:
            return
        node = self.document.node(path) if path else None
        try:
            if node is not None and node.kind == "boundary":
                name = next((str(p) for p in reversed(path) if isinstance(p, str) and p in self.document.boundaries()), None)
                self.shape3d.highlight("boundary", [name] if name else [])
            elif node is not None and node.kind == "physics":
                d = self.document.get(path + ("domains",)) or self.document.get(path + ("domain",)) or []
                self.shape3d.highlight("domain", [d] if isinstance(d, str) else list(d))
            elif node is not None and node.kind == "material":
                self.shape3d.highlight("domain", [path[-1]] if path[-1] in self.document.domains() else [])
            else:
                self.shape3d.highlight("boundary", [])
        except Exception:                                       # noqa: BLE001
            pass

    def _picked(self, kind, name):
        """A click in the shape picture selects the first setting that names the face or domain. For a domain that
        is a physics module solved there by name, then one with own values for it, then its material, and last
        what holds for every domain."""
        nodes, stack = [], [self.document.nodes()]
        while stack:
            node = stack.pop(0)
            nodes.append(node)
            stack += node.children
        get = self.document.get

        def solved_in(n):
            on = get((*n.path, "domains")) or get((*n.path, "domain")) or []
            return [on] if isinstance(on, str) else list(on)
        if kind == "boundary":
            tests = [lambda n: n.kind == "boundary" and (name in n.path or name in n.label.split(":")[0].split(", "))]
        else:
            tests = [lambda n: n.kind == "physics" and name in solved_in(n),
                     lambda n: n.kind == "physics" and name in (get((*n.path, "per_domain")) or {}),
                     lambda n: n.path == ("materials", name),
                     lambda n: n.kind == "physics" and not solved_in(n),
                     lambda n: n.path == ("materials", "all") or n.path == ("materials",) and isinstance(get(n.path), str)]
        for test in tests:
            hit = next((n for n in nodes if test(n)), None)
            if hit is not None:
                return self.document.select(hit.path)
        self.statusBar().showMessage(f"{name}: nothing is set on this {kind} yet. Add a condition from the tree."
                                     if kind == "boundary" else f"{name}: nothing is set on this domain yet.", 6000)

    def show_workspace(self, i):
        self.pages.setCurrentIndex(i)
        self.switch.button(i).setChecked(True)
        if i == 1:
            self.results.refresh_runs()

    # ---- files
    def load_example(self, i):
        name = self.examples.itemData(i)
        self.examples.setCurrentIndex(0)
        if not name or not self._may_leave():
            return
        from ..examples import EXAMPLES
        self.document.new(EXAMPLES[name]["file"].read_text(encoding="utf-8"))
        self._suggested = f"{name}.yaml"
        self.show_workspace(0)
        self.statusBar().showMessage("A copy of the example. Run asks where to save it.", 8000)

    def open_file(self):
        if not self._may_leave():
            return
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Open a model", self._folder(), FILES)
        if f:
            self.read(f)

    def read(self, p):
        try:
            self.document.load(p)
        except OSError as exc:
            return self.statusBar().showMessage(f"That file could not be opened: {exc}", 8000)
        self.show_workspace(0)
        self.results.refresh_runs()
        self.statusBar().showMessage(f"Opened {p}", 5000)

    def undo(self):
        """One step back: first in what is being typed, then in the model file."""
        line = QtWidgets.QApplication.focusWidget()
        if isinstance(line, QtWidgets.QLineEdit) and line.isUndoAvailable():
            return line.undo()
        if isinstance(line, LongEdit) and line.document().isModified():
            return line.undo()
        self.document.undo_stack.undo()

    def redo(self):
        line = QtWidgets.QApplication.focusWidget()
        if isinstance(line, QtWidgets.QLineEdit) and (line.isRedoAvailable() or line.isModified()):
            return line.redo()
        if isinstance(line, LongEdit) and line.document().isRedoAvailable():
            return line.redo()
        self.document.undo_stack.redo()

    def _flush(self):
        """What is still being typed belongs to the model."""
        self.form.flush()
        self.text.flush()

    def save_file(self):
        self._flush()
        if self.document.path is None:
            return self.save_as()
        try:
            self.document.save()
        except OSError as exc:
            self.statusBar().showMessage(f"The file could not be saved: {exc}", 8000)
            return False
        self.statusBar().showMessage(f"Saved {self.document.path}", 4000)
        return True

    def save_as(self):
        self._flush()
        start = str(Path(self._folder()) / getattr(self, "_suggested", "model.yaml"))
        f, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save the model as", start, FILES)
        if not f:
            return False
        try:
            self.document.save(f)
        except OSError as exc:
            self.statusBar().showMessage(f"The file could not be saved: {exc}", 8000)
            return False
        self.results.refresh_runs()
        return True

    def _folder(self):
        if self.document.path:
            return str(self.document.path.parent)
        return QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.DocumentsLocation)

    def _may_leave(self):
        self._flush()
        if not self.document.dirty or not self.isVisible():
            return True
        B = QtWidgets.QMessageBox.StandardButton
        answer = QtWidgets.QMessageBox.question(self, APP_NAME, "Save the changes to this model first?",
                                                B.Save | B.Discard | B.Cancel, B.Save)
        return answer == B.Discard or (answer == B.Save and bool(self.save_file()))

    # ---- checking and running
    def check(self):
        self._flush()
        self.document.validate_now()
        errors, warnings = self.problems.counts()
        self.dock.show_tab("problems")
        self.dock.add_command(command_text(["check", str(self.document.path or "model.yaml")]))
        refused = self.form.refused()
        if refused:
            self.statusBar().showMessage(refused, 8000)
        elif errors or warnings:
            self.statusBar().showMessage(f"{errors} to fix, {warnings} to look at. They are listed under Problems.", 8000)
        else:
            self.statusBar().showMessage("Nothing to fix. The model is ready to run.", 8000)
        return not errors and not refused

    def _ready(self):
        """Save before a run, since the run reads the file. False when there is something to fix first."""
        if self.runner.running():
            self.statusBar().showMessage("A run is going on. Stop it first or wait for it.", 5000)
            return False
        self._flush()
        refused = self.form.refused()
        if refused:                                             # else it runs with another number than the one that stands there
            self.statusBar().showMessage(refused, 8000)
            return False
        self.document.validate_now()
        if self.problems.counts()[0]:
            self.dock.show_tab("problems")
            self.statusBar().showMessage("Fix what is listed under Problems, then run.", 8000)
            return False
        if self.document.path is None or self.document.dirty:
            return bool(self.save_file())
        return True

    def run(self):
        return self._ready() and self.runner.run(self.document.path)

    def refine(self):
        return self._ready() and self.runner.refine(self.document.path)

    def run_sweep(self, name):
        return self._ready() and self.runner.sweep(self.document.path, name)

    def stop(self):
        self.dock.stop()

    def _fill_sweeps(self):
        self.sweeps.clear()
        saved = self.document.get(("sweeps",)) or {}
        for name in saved if isinstance(saved, dict) else ():
            self.sweeps.addAction(f"Run {name}", lambda n=name: self.run_sweep(n))
        if saved:
            self.sweeps.addSeparator()
        self.sweeps.addAction("New sweep", self._new_sweep)

    def _new_sweep(self):
        self.show_workspace(0)
        self.tree.add_sweep()

    def _run_kept(self, *_):
        self._kept += 1
        self.results.refresh_runs()

    def _run_started(self, command):
        self._kept = 0
        self.b_run.setEnabled(False)
        self.b_stop.setEnabled(True)
        self.statusBar().showMessage(command)

    def _run_finished(self, status, folder):
        study = self.runner.command.split(" ")[1:2] == ["refine"]
        self.b_run.setEnabled(True)
        self.b_stop.setEnabled(False)
        self.results.refresh_runs()
        if folder and status in ("done", "stopped"):
            self.result_folder = folder
            self.results.show_run(folder)
            if not self.form.typing():                          # else half a number goes into the file, and the rest elsewhere
                self.show_workspace(1)
        if study and status == "done":
            self.dock.show_tab("log")
        runs = f"{self._kept} runs are" if self._kept > 1 else "The run is"
        said = {"done": "Done. The Log tab shows how much each output still changes. A mesh study is not kept as a run." if study
                else f"Done. {runs} kept in the campaign." if self._kept else "Done. Nothing was kept in the campaign.",
                "stopped": "Stopped. What was computed so far is kept." if self._kept else "Stopped. Nothing was kept.",
                "failed": "The mesh study failed. The log says why." if study else "The run failed. The log says why."}
        self.statusBar().showMessage(said.get(status, status), 10000)

    # ---- app icon and update
    def add_icon(self):
        from . import shortcuts
        try:
            text = shortcuts.ensure(force=True)
        except Exception as e:                                  # noqa: BLE001
            text = f"The app icon could not be made: {e}"
        QtWidgets.QMessageBox.information(self, APP_NAME, text)

    def update_app(self):
        repo = HERE.parent.parent
        if not (repo / ".git").exists():
            return QtWidgets.QMessageBox.information(self, APP_NAME, "This copy was not installed from the Git folder, "
                                                     "so it cannot update itself. Update it with pip.")
        try:
            out = subprocess.run(["git", "-C", str(repo), "pull", "--ff-only"], capture_output=True, text=True, timeout=120)
            text = (out.stdout + out.stderr).strip()
            if out.returncode == 0 and "Already up to date" not in text:
                subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-e", str(repo)], capture_output=True, timeout=600)
                try:
                    from . import shortcuts
                    shortcuts.ensure()
                except Exception:                               # noqa: BLE001
                    pass
                text += "\n\nUpdated. Close and reopen Concursus to use the new version."
        except Exception as e:                                  # noqa: BLE001
            text = f"The update did not run: {e}"
        QtWidgets.QMessageBox.information(self, f"{APP_NAME} update", text or "Nothing to report.")

    def closeEvent(self, event):
        if not self._may_leave():
            return event.ignore()
        self._shape_timer.stop()
        self.document.changed.disconnect(self._changed)
        self.document.problems_changed.disconnect(self._shape_timer.start)
        self.runner.shutdown()
        self.shape.shutdown()
        if self.shape3d is not None:
            self.shape3d.shutdown()
        event.accept()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        from .windows_identity import set_app_user_model_id
        set_app_user_model_id(BUNDLE_ID)
    except Exception:                                           # noqa: BLE001
        pass
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([APP_NAME])
    import matplotlib
    matplotlib.use("QtAgg")
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setWindowIcon(QtGui.QIcon(str(HERE / ("icon.ico" if sys.platform == "win32" else "icon.png"))))
    w = Window(argv[0] if argv else None)
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
