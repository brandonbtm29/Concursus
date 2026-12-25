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
