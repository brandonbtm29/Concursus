"""The Results workspace, driven without a screen: runs, views, panes, the time bar, numbers and saving."""
import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6 import QtCore, QtWidgets
except Exception:                                               # noqa: BLE001
    pytest.skip("PySide6 is not usable here", allow_module_level=True)

Checked, Unchecked = QtCore.Qt.CheckState.Checked, QtCore.Qt.CheckState.Unchecked


@pytest.fixture(scope="module")
def app():
    import matplotlib
    matplotlib.use("QtAgg")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture(scope="module")
def solved(app, tmp_path_factory):
    """heat_sink (steady, 2D) solved twice into a campaign, three sweep runs written by hand, and a short
    time-dependent model: solved once for the whole module."""
    from concursus import Model, campaign, solve, with_values
    from concursus.examples import EXAMPLES, example
    tmp = tmp_path_factory.mktemp("results")
    steady = tmp / "heat_sink.yaml"
    steady.write_text(EXAMPLES["heat_sink"]["file"].read_text())
    runs = []
    for label, values in (("base", {}), ("more air", {"h_air": "70[W/(m^2*K)]"})):
        result = solve(Model(with_values(example("heat_sink"), values)))
        folder = campaign.new_run(steady, label=label, values=values)
        campaign.finish_run(folder, result)
        runs.append(result)
    for i, (n, t) in enumerate(((4, 350.0), (8, 336.5), (12, 331.0)), 1):
        folder = campaign.new_run(steady, values={"n": n}, sweep="fins", sweep_index=i)
        info = json.loads((folder / "run.json").read_text())
        info.update(status="done", outputs={"T_chip_max": t})
        (folder / "run.json").write_text(json.dumps(info))
    moving = tmp / "cure.yaml"
    spec = with_values(example("composite_cure"), {"study.t_end": "2[h]", "study.n_out": 4, "mesh.h": "8[mm]"})
    Model(spec).save(moving)
    return {"tmp": tmp, "steady": steady, "steady_result": runs[0], "moving": moving, "moving_result": solve(Model(spec))}


def workspace(path, text=None):
    from concursus.gui.document import Document
    from concursus.gui.results import ResultsWorkspace
    doc = Document()
    doc.load(path) if text is None else doc.new(text)
    w = ResultsWorkspace(doc)
    w.resize(1280, 800)
    return w, doc


def drawn(w):
    w.redraw_now()
    return [p for p in w.panes if not p.isHidden() and p.canvases]


def limits(pane, k=0):
    return next(c.get_clim() for c in pane.canvases[k].figure.axes[0].collections if c.colorbar is not None)


def rows(w):
    it, out = QtWidgets.QTreeWidgetItemIterator(w.runs), []
    while it.value():
        if it.value().data(0, QtCore.Qt.ItemDataRole.UserRole) is not None:
            out.append(it.value())
        it += 1
    return out


def test_a_result_fills_the_views_and_a_pane(solved):
    w, _ = workspace(solved["steady"])
    w.set_result(solved["steady_result"], "first")
    assert w.views_list.count() == 1 and w.views[0].kept            # the plot the model file lists
    panes = drawn(w)
    assert len(panes) == 1 and len(panes[0].canvases) == 1
    assert "T_chip_max = " in w.numbers.toPlainText() and "gap = " in w.numbers.toPlainText()
    assert not w.timebar.isEnabled()                                # one stored time: nothing to step through
    assert w.twin.text().startswith("concursus plot ") and "--expr T" in w.twin.text() and "levels=10" in w.twin.text()
    assert w.runs.topLevelItem(0).text(0) == "first"


def test_default_views_when_the_file_lists_none(solved):
    from concursus.examples import EXAMPLES
    text = EXAMPLES["heat_sink"]["file"].read_text().split("plots:")[0]
    w, doc = workspace(None, text)
    assert w.views_list.count() == 0
    w.set_result(solved["steady_result"])
    assert [v.spec for v in w.views] == [{"expr": "T"}] and not w.views[0].kept
    assert "plots" not in doc.text and len(drawn(w)) == 1


def test_pane_layouts(solved):
    w, _ = workspace(solved["steady"])
    w.set_result(solved["steady_result"])
    for mode, shown in (("2h", 2), ("4", 4), ("2v", 2), ("1", 1)):
        w.set_layout(mode)
        assert len(drawn(w)) == 1
        assert sum(not p.isHidden() for p in w.panes) == shown
        assert w.layout_buttons[mode].isChecked()
    w.set_layout("2h")
    w.add_view("geometry")
    w.add_view("profile")
    assert len(drawn(w)) == 2               # three ticked views, two panes: the selected one is among them
    assert w.panes[1].view is w.views[w.views_list.currentRow()]
    w.set_layout("auto")
    assert len(drawn(w)) == 3 and sum(not p.isHidden() for p in w.panes) == 4


def test_ticks_decide_what_the_panes_show(solved):
    w, _ = workspace(solved["moving"])
    w.set_result(solved["moving_result"])
    assert w.views_list.count() == 3        # two histories and the temperature, as the model file lists them
    assert len(drawn(w)) == 3
    w.views_list.setCurrentRow(0)
    w.views_list.item(2).setCheckState(Unchecked)
    assert len(drawn(w)) == 2 and sum(not p.isHidden() for p in w.panes) == 2
    w.views_list.item(1).setCheckState(Unchecked)
    assert len(drawn(w)) == 1
    w.views_list.item(2).setCheckState(Checked)
    assert [p.view for p in drawn(w)] == [w.views[0], w.views[2]]


def test_time_bar_steps_and_keeps_one_colour_range(solved):
    w, _ = workspace(solved["moving"])
    r = solved["moving_result"]
    w.set_result(r)
    w.views_list.setCurrentRow(2)           # the temperature map
    w.set_layout("1")
    pane = drawn(w)[0]
    assert w.timebar.isEnabled() and w.timebar.index() == len(r.times) - 1
    last_text, last_figure, last_limits = w.timebar.label.text(), pane.canvases[0].figure, limits(pane)
    w.timebar.first.click()
    drawn(w)
    assert w.index == 0 and w.timebar.label.text() != last_text and "1 of 5" in w.timebar.label.text()
    assert pane.canvases[0].figure is not last_figure
    assert limits(pane) == pytest.approx(last_limits)               # All times: the same scale at both ends
    w.timebar.next.click()
    assert w.index == 1 and "2 of 5" in w.timebar.label.text()
    w.range_box.setCurrentIndex(1)
    w._range_picked(1)                                              # This time: the scale follows the picture
    drawn(w)
    assert limits(pane)[1] < last_limits[1] - 1
    before = pane.canvases[0].figure
    w.views_list.setCurrentRow(0)
    w.timebar.last.click()
    w.views_list.setCurrentRow(2)
    assert drawn(w)[0].canvases[0].figure is not before
    w.timebar.first.click()
    w.timebar.toggle()                                              # Play runs to the end and stops there
    assert w.timebar.play.text() == "Pause"
    for _ in range(400):
        QtWidgets.QApplication.processEvents()
        QtCore.QThread.msleep(10)
        if not w.timebar.timer.isActive():
            break
    assert w.index == len(r.times) - 1 and w.timebar.play.text() == "Play"


def test_a_new_time_never_leaves_an_empty_pane(solved):
    """Each time step used to put a new, empty canvas on screen and to draw the picture a moment later. On a slow
    screen the maps blinked while a run played. Now the canvas stays, and holds the new picture straight away."""
    import numpy as np
    look = lambda canvas: np.asarray(canvas.buffer_rgba()).astype(float)[..., :3]     # noqa: E731
    w, _ = workspace(solved["moving"])
    w.set_result(solved["moving_result"])
    w.show()
    panes = drawn(w)
    QtWidgets.QApplication.processEvents()
    assert len(panes) == 3 and w.index == len(w.result.times) - 1
    kept = [p.canvases[0] for p in panes]
    figures, before = [c.figure for c in kept], look(kept[2])
    w.timebar.first.click()
    w.redraw_now()                                              # and no turn of the event loop after it
    assert [p.canvases[0] for p in panes] == kept and all(c.isVisible() for c in kept)
    now = look(kept[2])
    assert kept[2].figure is not figures[2] and now.shape == before.shape
    assert now.std() > 10 and np.abs(now - before).mean() > 1   # a picture, and another one
    ratio = kept[2].device_pixel_ratio
    assert np.allclose(kept[2].figure.bbox.size, (kept[2].width() * ratio, kept[2].height() * ratio), atol=1)

    pane, canvas = panes[2], kept[2]                            # the new figure has the zoom, the tools and the pointer
    pane.tools[0].click()
    mode = pane._mode
    assert mode
    ax = canvas.figure.axes[0]
    whole = ax.get_xlim()
    ax.set_xlim(whole[0], sum(whole) / 2)
    w.timebar.next.click()
    w.redraw_now()
    ax = canvas.figure.axes[0]
    assert pane.canvases[0] is canvas and ax.get_xlim() == pytest.approx((whole[0], sum(whole) / 2))
    assert pane._mode == mode and pane.navs[0].canvas is canvas and len(pane.navs) == 1
    heard = []
    pane.hover.connect(lambda *a: heard.append(a))
    at = QtCore.QPointF(canvas.width() / 2, canvas.height() / 2)
    from PySide6 import QtGui
    none = QtCore.Qt.MouseButton.NoButton
    QtWidgets.QApplication.sendEvent(canvas, QtGui.QMouseEvent(
        QtCore.QEvent.Type.MouseMove, at, QtCore.QPointF(canvas.mapToGlobal(at.toPoint())), none, none,
        QtCore.Qt.KeyboardModifier.NoModifier))
    assert len(heard) == 1                                      # once: no connection is left from the earlier figures
    w.close()


def test_a_new_pane_is_drawn_once(solved, monkeypatch):
    """At its final size: the zoom tools above it and the panes beside it have their places before that."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    drawings, draw = [], FigureCanvasAgg.draw
    size = lambda canvas: (id(canvas), canvas.width(), canvas.height())                         # noqa: E731
    monkeypatch.setattr(FigureCanvasAgg, "draw", lambda self: (drawings.append(size(self)), draw(self))[1])

    def show(mode):
        w.set_layout(mode)
        panes = drawn(w)
        for _ in range(3):
            QtWidgets.QApplication.processEvents()
        return panes

    w, _ = workspace(solved["moving"])
    w.set_result(solved["moving_result"])
    w.show()
    for height in (700, 701):                                   # rows of equal height, and of heights that differ by one
        w.resize(1280, height)
        for mode in ("1", "4", "2h"):
            show("2v")                                          # another layout first, so that this one is new
            drawings.clear()
            panes = show(mode)
            assert sorted(drawings) == sorted(size(p.canvases[0]) for p in panes), (height, mode)     # in any order
    w.close()


def test_the_picture_follows_the_screen_and_is_painted_while_it_plays(solved):
    w, _ = workspace(solved["moving"])
    w.set_result(solved["moving_result"])
    w.views_list.setCurrentRow(2)
    w.set_layout("1")
    w.show()
    canvas = drawn(w)[0].canvases[0]
    QtWidgets.QApplication.processEvents()
    if not hasattr(canvas, "_set_device_pixel_ratio"):
        pytest.skip("this Matplotlib has no such call")
    canvas._set_device_pixel_ratio(2)                           # as when the window is moved to a sharper screen
    for step in range(3):
        w.timebar.set_index(step)
        w.redraw_now()
        assert tuple(canvas.figure.bbox.size) == pytest.approx((2 * canvas.width(), 2 * canvas.height()), abs=2), step

    class Paints(QtCore.QObject):
        n = 0

        def eventFilter(self, obj, event):                      # noqa: N802
            self.n += event.type() == QtCore.QEvent.Type.Paint
            return False

    paints = Paints()
    canvas.installEventFilter(paints)
    w.timebar.timer.start(10 ** 7)                              # playing, but the next moment never comes by itself
    w.timebar.set_index(3)
    w.redraw_now()
    w.timebar.timer.stop()
    assert w.panes[0].canvases[0] is canvas and paints.n        # painted without a turn of the event loop
    w.close()


def test_a_picture_that_cannot_be_drawn_says_so_at_every_time(solved):
    """Matplotlib finds a fault in the mathematics of a title only while it draws. The pane went blank."""
    w, _ = workspace(solved["moving"])
    w.set_result(solved["moving_result"])
    w.views_list.setCurrentRow(2)
    w.set_layout("1")
    w.show()
    pane = drawn(w)[0]
    w._set_key(w._selected(), "title", r"Oven at 60 $\frac{a}$")
    for step in range(4):
        w.timebar.set_index(step)
        w.redraw_now()
        assert not pane.canvases and "cannot be drawn" in pane.message.text(), step
        QtWidgets.QApplication.processEvents()
    w._set_key(w._selected(), "title", "Oven at 60 C")
    w.timebar.set_index(0)
    assert drawn(w) == [pane] and pane.canvases[0].figure.axes[0].get_title() == "Oven at 60 C"
    w.close()


def test_keeping_a_view_writes_the_model_file(solved):
    from concursus.examples import EXAMPLES
    from concursus.yamlio import load
    text = EXAMPLES["heat_sink"]["file"].read_text().split("plots:")[0]
    w, doc = workspace(None, text)
    w.set_result(solved["steady_result"])
    w.add_view("profile")
    assert "plots" not in doc.text and not w.keep_box.isChecked()
    w.keep_box.click()
    assert load(doc.text)["plots"] == [{"expr": "T", "kind": "profile"}]
    w._form.edited.emit("title", "Along the base")                  # an edit of a kept view goes to the file at once
    assert load(doc.text)["plots"][0]["title"] == "Along the base"
    assert w.views_list.currentItem().text() == "Along the base"
    w.views_list.currentItem().setCheckState(Unchecked)
    assert load(doc.text)["plots"][0]["show"] is False
    w.views_list.setCurrentRow(0)
    w.keep_box.click()                                              # the default view above it goes in front
    assert [p["expr"] for p in load(doc.text)["plots"]] == ["T", "T"] and "kind" not in load(doc.text)["plots"][0]
    w.views_list.setCurrentRow(1)
    w.keep_box.click()
    assert load(doc.text)["plots"] == [{"expr": "T"}]
    w.views_list.setCurrentRow(0)
    w.keep_box.click()
    assert "plots" not in doc.text and not any(v.kept for v in w.views)
    doc.set(("plots",), [{"expr": "T", "levels": 5}])               # an edit made elsewhere shows up as a kept view
    w._document_changed()
    assert [v.spec for v in w.views if v.kept] == [{"expr": "T", "levels": 5}]


def test_runs_list_loads_and_compares(solved):
    from concursus import campaign
    w, _ = workspace(solved["steady"])
    listed = rows(w)
    assert [r.text(0) for r in listed] == ["5", "4", "3", "2 more air", "1 base"]          # newest on top
    assert "h_air=70" in listed[3].text(1) and listed[0].text(1) == "n=12" and not w.no_runs.isVisibleTo(w)
    assert w.runs.topLevelItem(0).text(0) == "Sweep fins, 3 runs" and w.runs.topLevelItem(0).childCount() == 3
    more, base = listed[3], listed[4]
    w.runs.setCurrentItem(base)                                # selecting a run loads and shows it
    assert w.run.id == 1 and w.result is not None
    pane = drawn(w)[0]
    assert len(pane.canvases) == 1 and "T_chip_max = 336.5" in w.numbers.toPlainText()
    assert str(w.run.folder) in w.twin.text()
    alone = limits(pane)
    more.setCheckState(3, Checked)                             # a second run, side by side
    pane = drawn(w)[0]
    assert len(pane.canvases) == 2 and w.compare[0].id == 2
    assert limits(pane, 0) == pytest.approx(limits(pane, 1)) and limits(pane, 0)[0] < alone[0]
    more.setCheckState(3, Unchecked)
    assert len(drawn(w)[0].canvases) == 1 and w.compare is None
    w._rename(2, "double the air")
    QtWidgets.QApplication.processEvents()
    assert rows(w)[3].text(0) == "2 double the air" and campaign.list_runs(solved["steady"])[1].label == "double the air"
    w._rename(2, "more air")
    QtWidgets.QApplication.processEvents()
    assert rows(w)[3].text(0) == "2 more air"
    w._hovered(drawn(w)[0], 0, 0.0, 2.0)                            # the value under the cursor, in the status line
    w._hover_now()
    assert "x (mm) = 0" in w.status.text() and ", T = 33" in w.status.text()
    failed = campaign.finish_run(campaign.new_run(solved["steady"], label="broken"), status="failed",
                                 error="it did not converge")
    w.refresh_runs()
    assert len(rows(w)) == 6 and rows(w)[0].text(0) == "6 broken"
    assert w.show_run(failed.folder) is False and "it did not converge" in w.status.text() and w.run.id == 1
    w.delete_run(failed.folder)
    assert len(rows(w)) == 5 and not failed.folder.exists() and w.run.id == 1
    empty, _ = workspace(solved["moving"])
    assert not rows(empty) and not empty.no_runs.isHidden() and "Press Run" in empty.no_runs.text()


def test_numbers_table_and_sweep_map(solved):
    w, _ = workspace(solved["steady"])
    w.show_run(w._runs[0].folder)
    head = [w.table.horizontalHeaderItem(i).text() for i in range(w.table.columnCount())]
    assert head[:3] == ["id", "label", "status"] and {"h_air", "n", "T_chip_max"} <= set(head)
    assert w.table.rowCount() == 5
    out = w.save_table(solved["tmp"] / "runs.csv")
    assert out.read_text().splitlines()[0].startswith("id,label,status") and len(out.read_text().splitlines()) == 6
    assert not w.sweep_part.isHidden() and w.sweep_pane.canvases    # one swept name: a line graph on the Numbers tab
    line = w.sweep_pane.canvases[0].figure.axes[0].lines[0]
    assert list(line.get_xdata()) == [4, 8, 12] and list(line.get_ydata()) == [350.0, 336.5, 331.0]
    w.add_view("sweep_map")
    spec = w.views[w.views_list.currentRow()].spec
    assert spec == {"kind": "sweep_map", "sweep": "fins", "output": "T_chip_max", "x": "n"}
    assert not w.keep_box.isEnabled() and w.twin.text().startswith("concursus runs ")
    assert len(drawn(w)) == 2


def test_sweep_map_of_two_names():
    from types import SimpleNamespace as Run
    from matplotlib.pyplot import close
    from concursus.gui.results import sweep_figure
    runs = [Run(sweep="s", values={"a": a, "b": f"{b}[mm]"}, outputs={"q": a * b}) for a in (1, 2, 3) for b in (1, 2)]
    fig = sweep_figure(runs, {"output": "q", "x": "a", "y": "b"})
    grid = fig.axes[0].collections[0].get_array()
    assert grid.shape == (2, 3) and float(grid.max()) == 6 and len(fig.axes) == 2
    close(fig)


def test_saving_pictures_an_animation_and_vtk(solved):
    w, _ = workspace(solved["moving"])
    w.set_result(solved["moving_result"], "cure")
    drawn(w)
    files = w.save_pictures(solved["tmp"] / "pictures")
    assert [f.name for f in files] == ["temperatures.png", "cure.png", "temperature.png"]
    assert all(f.stat().st_size > 2000 for f in files) and "Saved 3 pictures" in w.status.text()
    w.views_list.setCurrentRow(2)
    gif = w.save_animation(solved["tmp"] / "T.gif")
    assert gif.stat().st_size > 2000 and str(gif) in w.status.text()
    w.views_list.setCurrentRow(0)
    assert w.save_animation(solved["tmp"] / "none.gif") is None and "nothing to animate" in w.status.text()
    pvd = w.export_vtk(solved["tmp"] / "vtk" / "fields.vtu")
    assert pvd.suffix == ".pvd" and len(list(pvd.parent.glob("*.vtu"))) == 5
    assert not w._busy and w.timebar.isEnabled() and solved["moving_result"].index == w.index


def test_the_form_falls_back_to_the_stand_in(solved, monkeypatch):
    from concursus.gui import results
    from concursus.yamlio import load
    monkeypatch.setattr(results, "form_class", lambda: results.StandInForm)
    w, doc = workspace(solved["steady"])
    w.set_result(solved["steady_result"])
    assert isinstance(w._form, results.StandInForm) and w._form.editors["levels"].text() == "10"
    w._form.editors["levels"].setText("4")
    w._form.editors["levels"].editingFinished.emit()
    assert load(doc.text)["plots"] == [{"expr": "T", "levels": 4}] and "levels=4" in w.twin.text()
    assert len(drawn(w)) == 1


def test_stand_in_form_and_cli_twin(app):
    from concursus.gui.results import StandInForm, _local_params, cli_twin, view_params
    seen = []
    form = StandInForm(_local_params("field"), {"expr": "T", "levels": 10}, names=["T", "q"])
    form.edited.connect(lambda k, v: seen.append((k, v)))
    form.editors["levels"].setText("12")
    form.editors["levels"].editingFinished.emit()
    form.editors["arrows"].setText("u, v")
    form.editors["arrows"].editingFinished.emit()
    form.editors["levels"].setText("")
    form.editors["levels"].editingFinished.emit()
    assert seen == [("levels", 12), ("arrows", ["u", "v"]), ("levels", None)]
    assert {"expr", "title"} <= {p.name for p in view_params("slice")}
    assert "vmin" not in {p.name for p in view_params("field")}
    twin = cli_twin({"expr": "T", "kind": "field", "levels": 10, "streamlines": ["u", "v"], "show": False}, "out dir",
                    index=3)
    from concursus.gui.runner import quote
    assert twin == f"concursus plot {quote('out dir')} --expr T --kind field --time 3 --option levels=10 " \
                   "--option streamlines=u+v"


def test_a_doubted_result_says_so_above_the_pictures(app, solved, tmp_path):
    from concursus import campaign
    path = tmp_path / "heat_sink.yaml"
    path.write_text(solved["steady"].read_text())
    result, folders = solved["steady_result"], []
    try:
        for doubts in ([], ["Compare with a finer mesh."]):
            result.warnings = doubts
            folders.append(campaign.new_run(path))
            campaign.finish_run(folders[-1], result)
    finally:
        result.warnings = []
    w, _ = workspace(path)
    assert w.show_run(folders[1]) and not w.caution.isHidden() and "finer mesh" in w.caution.text()
    tips = [w.runs.topLevelItem(i).toolTip(0) for i in range(w.runs.topLevelItemCount())]
    assert [("Warning: Compare" in t) for t in tips] == [True, False]
    assert w.table_rows()[1]["warning"] == "Compare with a finer mesh."
    assert w.show_run(folders[0]) and w.caution.isHidden()
