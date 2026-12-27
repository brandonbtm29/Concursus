"""The desktop window, driven without a screen."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6 import QtCore, QtWidgets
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
