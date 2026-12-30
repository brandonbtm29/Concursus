"""The desktop window, driven without a screen."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6 import QtCore, QtGui, QtTest, QtWidgets
except Exception:                                               # noqa: BLE001
    pytest.skip("PySide6 is not usable here", allow_module_level=True)


@pytest.fixture(scope="module")
def app():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import matplotlib
    matplotlib.use("QtAgg")
    return app


def wait(app, done, seconds=120):
    clock = QtCore.QElapsedTimer()
    clock.start()
    while not done() and clock.elapsed() < seconds * 1000:
        app.processEvents()
        QtCore.QThread.msleep(10)
    for _ in range(20):
        app.processEvents()
    return done()


def open_example(w, name, folder):
    names = [w.examples.itemData(k) for k in range(w.examples.count())]
    w.load_example(names.index(name))
    w.document.save(folder / f"{name}.yaml")


def test_window_runs_an_example(app, tmp_path):
    from concursus import campaign
    from concursus.gui.app import Window
    w = Window()
    open_example(w, "heat_sink", tmp_path)
    kinds = [n.kind for n in w.document.nodes().children]
    assert {"parameters", "geometry", "physics_group", "mesh", "study"} <= set(kinds)
    assert w.check()
    ended = []
    w.runner.finished.connect(lambda status, folder: ended.append((status, folder)))
    assert w.run()
    assert wait(app, lambda: bool(ended)), w.log.toPlainText()
    assert ended[0][0] == "done", w.log.toPlainText()
    runs = campaign.list_runs(w.document.path)
    assert len(runs) == 1 and runs[0].status == "done"
    assert w.pages.currentIndex() == 1 and w.results.result is not None
    assert wait(app, lambda: "=" in w.numbers.toPlainText(), 10)
    assert "concursus run" in "\n".join(w.dock.command_texts())
    w.close()


def test_a_form_edit_reaches_the_file_and_undo_takes_it_back(app, tmp_path):
    from concursus.gui.app import Window
    w = Window()
    open_example(w, "heat_sink", tmp_path)
    before = w.document.text
    w.document.set(("mesh", "h"), "3[mm]")
    assert "3[mm]" in w.document.text and w.document.dirty
    assert "3[mm]" in w.editor.toPlainText()
    w.document.undo_stack.undo()
    assert w.document.text == before
    w.document.undo_stack.setClean()
    w.close()


def typed_in(w, app, path, name, text, cell=None):
    """Type in a field, or in a cell of a table, and leave it there. Returns the line."""
    from concursus.gui import forms
    w.document.select(path)
    w.activateWindow()
    wait(app, lambda: True)
    if cell is None:
        line = w.form.page.findChild(forms.ExprEdit, f"field:{name}")
    else:
        t = w.form.page.findChild(forms.NameTable, f"table:{name}")
        t.table.setFocus()
        t.table.setCurrentCell(*cell)
        t.table.editItem(t.table.item(*cell))
        wait(app, lambda: True)
        line = t._editor()
    line.setFocus()
    line.selectAll()
    QtTest.QTest.keyClicks(line, text)
    return line


def test_saving_takes_the_number_that_is_still_being_typed(app, tmp_path):
    """Ctrl+S and Ctrl+R used the old number, and the window said Saved while the new one stood in the field."""
    from concursus.gui.app import Window
    w = Window()
    w.document.new('''parameters: {W_plate: "40[mm]"}
geometry: {template: rectangle, params: {W: W_plate, H: "10[mm]"}}
materials: {all: water}
physics:
- {type: heat, boundaries: {left: {type: temperature, T: 300}, right: {type: temperature, T: 310}}}
''')
    w.document.save(tmp_path / "typed.yaml")
    w.show()
    line = typed_in(w, app, ("geometry",), "H", "12")
    assert w.save_file() and "12[mm]" in w.document.path.read_text()
    assert QtWidgets.QApplication.focusWidget() is line and line.text() == "12"         # typing can go on
    typed_in(w, app, ("parameters",), "parameters", "55", (0, 1))
    assert w.save_file() and "55[mm]" in w.document.path.read_text() and not w.document.dirty
    typed_in(w, app, ("parameters",), "parameters", "56", (0, 1))
    assert w.check() and w.document.get(("parameters", "W_plate")) == "56[mm]"
    w.document.undo_stack.setClean()
    w.close()


PLATE = '''parameters: {W_plate: "40[mm]"}
order: 2
notes: first
geometry: {template: rectangle, params: {W: W_plate, H: "10[mm]"}}
mesh: {h: "5[mm]"}
materials: {all: water}
physics:
- {type: heat, boundaries: {left: {type: temperature, T: 300}, right: {type: temperature, T: 310}}}
'''


def test_a_run_that_ends_leaves_a_number_being_typed_alone(app, tmp_path):
    """The window went to the results, half the number went into the file and the rest into another field."""
    from concursus.gui.app import Window
    w = Window()
    w.document.new(PLATE)
    w.document.save(tmp_path / "plate.yaml")
    w.show()
    ended = []
    w.runner.finished.connect(lambda status, folder: ended.append((status, folder)))
    assert w.run()
    line = typed_in(w, app, ("geometry",), "H", "7")
    assert wait(app, lambda: bool(ended)), w.log.toPlainText()
    assert ended[0][0] == "done" and w.pages.currentIndex() == 0
    assert QtWidgets.QApplication.focusWidget() is line and line.text() == "7" and w.document.get(("geometry", "params", "H")) == "10[mm]"
    line.undo()
    w.close()


def test_no_run_while_a_refused_number_stands_in_the_form(app, tmp_path):
    from concursus.gui.app import Window
    w = Window()
    w.document.new(PLATE)
    w.document.save(tmp_path / "plate.yaml")
    w.show()
    line = typed_in(w, app, (), "order", "2.5")
    assert not w.run() and not w.check() and "Element order: Type a whole number." in w.statusBar().currentMessage()
    line.selectAll()
    QtTest.QTest.keyClicks(line, "1")
    assert w.check() and w.document.get(("order",)) == 1
    w.document.undo_stack.setClean()
    w.close()


def test_closing_asks_about_a_number_being_typed(app, tmp_path, monkeypatch):
    from concursus.gui.app import Window
    w = Window()
    w.document.new(PLATE)
    w.document.save(tmp_path / "plate.yaml")
    w.show()
    asked = []
    box = QtWidgets.QMessageBox
    for name in ("question", "warning"):
        monkeypatch.setattr(box, name, lambda *a, **k: asked.append(a) or box.StandardButton.Cancel)
    typed_in(w, app, ("geometry",), "H", "W_plate/4")
    assert not w.close() and len(asked) == 1 and w.document.get(("geometry", "params", "H")) == "W_plate/4"
    w.document.undo_stack.setClean()
    assert w.close()


def test_undo_in_the_menu_goes_through_the_notes(app):
    from concursus.gui.app import Window
    from concursus.gui.forms import LongEdit
    w = Window()
    w.document.new(PLATE)
    w.document.set(("mesh", "h"), "3[mm]")
    w.show()
    w.document.select(())
    w.activateWindow()
    wait(app, lambda: True)
    notes = w.form.page.findChild(LongEdit)
    notes.setFocus()
    notes.moveCursor(QtGui.QTextCursor.MoveOperation.End)
    QtTest.QTest.keyClicks(notes, " abc")
    w.a_undo.trigger()
    assert notes.toPlainText() == "first" and w.document.get(("mesh", "h")) == "3[mm]"
    w.redo()                                                    # the entry in the menu is grey, as the file has no step to go
    assert notes.toPlainText() == "first abc"
    w._flush()
    assert w.document.get(("notes",)) == "first abc"
    w.document.undo_stack.setClean()
    w.close()


def test_undo_in_the_menu_goes_through_the_open_cell(app):
    """In the menu bar of a Mac, where the line that is typed in keeps the focus."""
    from concursus.gui.app import Window
    w = Window()
    w.document.new("parameters: {a: '40[mm]'}\n")
    w.document.set(("parameters", "a"), "50[mm]")
    w.show()
    line = typed_in(w, app, ("parameters",), "parameters", "6", (0, 1))
    w.a_redo.trigger()
    assert line.text() == "6"
    w.a_undo.trigger()
    assert line.text() == "50" and w.document.get(("parameters", "a")) == "50[mm]"
    w.a_undo.trigger()
    wait(app, lambda: True)
    assert w.document.get(("parameters", "a")) == "40[mm]"
    keys = QtGui.QKeySequence.keyBindings(QtGui.QKeySequence.StandardKey.Redo)
    assert w.a_redo.shortcuts() == keys and w.a_undo.text().startswith("Undo")
    w.document.undo_stack.setClean()
    w.close()


def test_a_fault_is_listed_and_stops_the_run(app, tmp_path):
    from concursus.gui.app import Window
    w = Window()
    w.document.new("geometry: {template: nothing_like_this}\n")
    w.document.validate_now()
    assert not w.check()
    assert any("nothing_like_this" in p.message for p in w.document.problems)
    assert not w.run() and not w.runner.running()
    w.close()


def test_the_runs_list_shows_an_edit_made_in_the_window(app, tmp_path):
    from concursus import campaign
    from concursus.gui.app import Window
    w = Window()
    open_example(w, "heat_sink", tmp_path)
    ended = []
    w.runner.finished.connect(lambda status, folder: ended.append(status))
    for h in ("5[mm]", "4[mm]"):
        w.document.set(("mesh", "h"), h)
        count = len(ended)
        assert w.run() and wait(app, lambda n=count: len(ended) > n)
    assert ended == ["done", "done"]
    assert "The run is kept" in w.statusBar().currentMessage()
    a, b = campaign.list_runs(w.document.path)
    assert campaign.edits([a, b]) == {b.id: {"h": "4[mm]"}}
    items = w.results.findChildren(QtWidgets.QTreeWidget)
    texts = [i.text(1) for t in items for i in t.findItems("", QtCore.Qt.MatchFlag.MatchContains | QtCore.Qt.MatchFlag.MatchRecursive, 0)]
    assert "h = 4[mm]" in texts
    w.document.undo_stack.setClean()
    w.close()


def test_a_mesh_study_does_not_say_that_a_run_is_kept(app, tmp_path):
    from concursus import campaign
    from concursus.gui.app import Window
    w = Window()
    open_example(w, "heat_sink", tmp_path)
    ended = []
    w.runner.finished.connect(lambda status, folder: ended.append(status))
    assert w.refine() and wait(app, lambda: bool(ended)) and ended == ["done"], w.log.toPlainText()
    said = w.statusBar().currentMessage()
    assert "not kept" in said and "Log" in said
    assert "last change" in w.log.toPlainText() and not campaign.list_runs(w.document.path)
    w.close()


def test_the_command_of_a_check_can_be_typed(app, tmp_path):
    from concursus.gui.app import Window
    w = Window()
    open_example(w, "heat_sink", tmp_path)
    w.check()
    last = w.dock.command_texts()[-1]
    assert last.startswith("concursus check ") and last.count("concursus ") == 1
    w.close()


def test_every_setting_can_be_found_by_name(app, tmp_path):
    from concursus.gui.app import Window
    from concursus.gui.forms import settings
    w = Window()
    w.show()
    open_example(w, "heat_sink", tmp_path)
    found = settings(w.document)
    fields = {(path, key) for path, key in found.values() if key}
    assert (("mesh",), "h") in fields and (("study",), "type") in fields
    missing = []
    for path, key in sorted(fields, key=str):                   # each one found is a field the form really has
        w.document.select(path)
        app.processEvents()
        if not w.form.focus_setting(key) and w.document.get(path) is not None:
            missing.append((path, key))                         # a part that is not in the file shows its Add button
    assert not missing
    w.document.set(("mesh", "h"), "4[mm]")
    w._found("element size")
    assert w.document.selection == ("mesh",)
    app.processEvents()
    at = w.focusWidget()
    names = []
    while at is not None:
        names.append(at.objectName())
        at = at.parentWidget()
    assert "field:h" in names
    w._found("h_air")
    assert w.document.selection == ("parameters",)
    w.document.undo_stack.setClean()
    w._found("no such thing")
    assert "Nothing in this model" in w.statusBar().currentMessage()
    w.close()


def test_a_click_on_a_domain_finds_what_is_set_there(app, tmp_path):
    from concursus.examples import EXAMPLES
    from concursus.gui.app import Window
    w = Window()
    for name in ("heat_sink", "pin_fin_3d"):
        assert name in EXAMPLES
        open_example(w, name, tmp_path)
        for d in w.document.domains():
            w.document.select(())
            w._picked("domain", d)
            assert w.document.selection, (name, d)
    w.close()


def test_the_title_names_the_model(app, tmp_path):
    from concursus.gui.app import Window
    w = Window()
    open_example(w, "heat_sink", tmp_path)
    w.document.set(("name",), "My sink")
    assert "My sink" in w.windowTitle() and "heat_sink.yaml" in w.windowTitle()
    w.document.undo_stack.setClean()
    w.close()


def test_an_empty_model_does_not_look_finished(app):
    from concursus.gui.document import Document
    d = Document()
    root = d.nodes()
    assert d.empty() and root.status == "off"
    assert not any("ectangle" in f"{n.label} {n.hint}" for n in root.children)
