"""The 3D viewer: datasets and off-screen pictures without Qt, the widgets where there is a screen.

The widget tests need a real Qt platform: run them with ``xvfb-run -a python -m pytest tests/test_view3d.py``.
On the offscreen platform they are skipped, because a 3D widget crashes there."""
import importlib.util
import os
import time

import numpy as np
import pytest

from concursus.expr import ExprError
from concursus.gui import view3d

# asked without importing: pyvistaqt loads matplotlib.pyplot, which would fix the backend for the tests run before these
if os.environ.get("CONCURSUS_NO_3D", "") not in ("", "0"):
    pytest.skip(view3d.why_not(), allow_module_level=True)
if any(importlib.util.find_spec(name) is None for name in ("pyvista", "pyvistaqt")):
    pytest.skip("PyVista and pyvistaqt are not installed", allow_module_level=True)

from PIL import Image                                           # noqa: E402

from concursus.examples import example                          # noqa: E402
from concursus.model import Model                               # noqa: E402
from concursus.solver import solve                              # noqa: E402


@pytest.fixture(scope="module")
def pv():
    """PyVista, loaded when the first test runs and not while the tests are collected: it brings matplotlib.pyplot
    with it, and a test collected beside this one may still want to choose the Matplotlib backend."""
    import pyvista
    return pyvista


@pytest.fixture(scope="module")
def pin():
    return Model(example("pin_fin_3d"))


@pytest.fixture(scope="module")
def small():
    """A pin-fin sink with four pins and a coarse mesh, solved."""
    spec = example("pin_fin_3d")
    spec["mesh"], spec["geometry"]["params"]["n"] = {"h": "6[mm]"}, 2
    return solve(Model(spec))


@pytest.fixture(scope="module")
def sink():
    return solve(Model(example("heat_sink")))


@pytest.fixture(scope="module")
def warming():
    """A block heated from one side, with five stored times."""
    return solve(Model({"geometry": {"template": "box"}, "mesh": {"h": "0.25"}, "materials": "aluminum",
                        "physics": [{"type": "heat", "boundaries": {"left": {"type": "temperature", "T": 400}}}],
                        "study": {"type": "transient", "t_end": 2000, "n_out": 4}}))


def drawn(picture):
    """True for a picture file or frame that shows more than the small axes."""
    if isinstance(picture, os.PathLike):
        picture = np.asarray(Image.open(picture).convert("RGB"))
    return view3d.filled(picture) > 0.02


# ---- without Qt

def test_switch_turns_it_off(monkeypatch):
    monkeypatch.setenv("CONCURSUS_NO_3D", "1")
    assert not view3d.available()
    assert "CONCURSUS_NO_3D" in view3d.why_not()


def test_model_3d(pv, pin):
    m = pin
    grid = view3d.to_pyvista(m)
    assert isinstance(grid, pv.UnstructuredGrid) and grid.n_cells == m.mesh.ne
    assert view3d.names(grid, "domain") == ["sink"] and set(grid.cell_data["domain"]) == {0}
    assert grid.field_data["unit"][0] == m.geometry.unit
    faces = view3d.to_pyvista(m, boundaries=True)
    assert isinstance(faces, pv.PolyData)
    assert view3d.names(faces) == m.geometry.boundaries() == ["surface", "bottom"]
    index = np.asarray(faces.cell_data["boundary"])
    for i, name in enumerate(view3d.names(faces)):
        assert (index == i).sum() == sum(1 for _ in m.mesh.Boundaries(name).Elements())
        assert set(np.asarray(faces.cell_data["name"])[index == i]) == {name}
    centres = faces.cell_centers().points
    assert np.allclose(centres[index == 1][:, 2], 0.0, atol=1e-9)          # the bottom lies at z = 0
    lo, hi = np.array(m.geometry.bbox)
    assert np.allclose(np.array(faces.bounds).reshape(3, 2).T, [lo, hi], atol=2e-3)    # the model's own length unit


def test_shape_parts_agree_with_the_boundaries(pin):
    parts = view3d.shape_parts(pin)
    assert parts["solid"] and parts["boundaries"] == ["surface", "bottom"] and parts["domains"] == ["sink"]
    assert parts["body"].n_cells == parts["faces"].n_cells           # one domain: its outside is the boundary
    assert set(parts["labels"]["boundary"]) == {"surface", "bottom"}
    assert parts["rims"].n_cells > 0 and "2 boundaries" in parts["summary"]


def test_model_2d_and_1d(pv, sink):
    m = sink.model
    flat = view3d.to_pyvista(m)
    assert isinstance(flat, pv.PolyData) and flat.n_cells == m.mesh.ne and np.ptp(flat.points[:, 2]) == 0
    assert view3d.names(flat, "domain") == ["sink", "chip"] and set(flat.cell_data["domain"]) == {0, 1}
    edges = view3d.to_pyvista(m, boundaries=True)
    assert edges.n_lines == edges.n_cells > 0
    assert view3d.names(edges) == m.geometry.boundaries() and len(view3d.names(edges)) == 4
    assert set(edges.cell_data["boundary"]) == {0, 1, 2, 3}
    line = Model({"geometry": {"template": "layered_wall"}})
    ends = view3d.to_pyvista(line, boundaries=True)
    assert ends.n_points == 4 and view3d.names(ends) == ["left", "interface1", "interface2", "right"]
    assert view3d.to_pyvista(line).n_cells == line.mesh.ne


def test_revolve():
    m = Model({"geometry": {"template": "cylinder_axi"}})
    flat = view3d.to_pyvista(m, boundaries=True)
    swept = view3d.to_pyvista(m, boundaries=True, revolve=180)
    assert np.ptp(flat.points[:, 2]) == 0 and np.ptp(swept.points[:, 2]) > 0       # z is up after the sweep
    assert view3d.names(swept) == m.geometry.boundaries()
    assert set(swept.cell_data["boundary"]) == set(flat.cell_data["boundary"])
    assert np.isclose(np.ptp(swept.points[:, 0]), 2 * np.ptp(flat.points[:, 0]), rtol=1e-6)   # half a turn
    with pytest.raises(ExprError):
        view3d.to_pyvista(Model({"geometry": {"template": "rectangle"}}), revolve=90)


def test_result_3d(pv, small):
    r, unit = small, small.model.geometry.unit
    grid = view3d.to_pyvista(r, ["T", "T-273.15", "qz"])
    assert isinstance(grid, pv.UnstructuredGrid) and grid.n_cells == r.system.mesh_size()
    assert {"T", "T-273.15", "qz"} <= set(grid.point_data.keys())
    pick = np.linspace(0, grid.n_points - 1, 7).astype(int)
    at = np.asarray(grid.points)[pick] * unit
    assert np.allclose(np.asarray(grid.point_data["T"])[pick], r.value("T", at), rtol=1e-9)
    assert np.allclose(grid.point_data["T-273.15"], np.asarray(grid.point_data["T"]) - 273.15)
    assert np.isfinite(grid.point_data["qz"]).all() and np.ptp(grid.point_data["qz"]) > 0
    with pytest.raises(ExprError):
        view3d.to_pyvista(r, ["no_such_name"])


def test_result_times_share_one_grid(warming):
    r = warming
    assert len(r.times) == 5
    first = view3d.to_pyvista(r, ["T"], index=1)
    early = np.array(first.point_data["T"])
    last = view3d.to_pyvista(r, ["T"], index=-1)
    assert last is first and last.field_data["time"][0] == r.times[-1]       # only the arrays were replaced
    late = np.asarray(last.point_data["T"])
    assert late.mean() > early.mean() + 1.0
    at = np.asarray(last.points)[::97] * r.model.geometry.unit
    assert np.allclose(late[::97], r.at(len(r.times) - 1).value("T", at), rtol=1e-9)
    assert np.allclose(np.asarray(view3d.to_pyvista(r, ["T"], index=1).point_data["T"]), early)


def test_result_2d(pv, sink):
    flat = view3d.to_pyvista(sink, ["T"])
    assert isinstance(flat, pv.PolyData) and "T" in flat.point_data.keys()
    pick = [0, flat.n_points // 2, flat.n_points - 1]
    at = np.asarray(flat.points)[pick, :2] * sink.model.geometry.unit
    assert np.allclose(np.asarray(flat.point_data["T"])[pick], sink.value("T", at), rtol=1e-9)


def test_can_show(small, sink):
    assert view3d.can_show(small, {"expr": "T"}) and view3d.can_show(small, {"expr": "T", "kind": "slice"})
    assert view3d.can_show(sink, {"expr": "T", "levels": 8})
    assert not view3d.can_show(sink, {"expr": "T", "kind": "profile"})
    assert not view3d.can_show(sink, {"expr": "T", "streamlines": ["u", "v"]})
    assert not view3d.can_show(small, {"kind": "history"})


def test_render_png(pv, tmp_path, pin, small, sink):
    made = [view3d.render_png(pin, tmp_path / "shape.png"),
            view3d.render_png(pin, tmp_path / "marked.png", highlight=("boundary", ["bottom"]), view="-z", edges=True),
            view3d.render_png(sink.model, tmp_path / "flat.png", highlight=("domain", ["chip"])),
            view3d.render_png(small, tmp_path / "surface.png", expr="T", kind="surface"),
            view3d.render_png({"expr": "T", "kind": "slice", "normal": "y", "levels": 6}, tmp_path / "slice.png",
                              result=small),
            view3d.render_png(small, tmp_path / "iso.png", expr="T", levels=5, size=(500, 400)),
            view3d.render_png(sink, tmp_path / "field.png", expr="T", levels=8, mesh=True),
            view3d.render_png(view3d.to_pyvista(pin, boundaries=True), tmp_path / "data.png")]
    for path in made:
        assert path.exists() and path.stat().st_size > 2000 and drawn(path), path.name
    assert Image.open(tmp_path / "iso.png").size == (500, 400)
    with pytest.raises(ExprError):
        view3d.render_png(small, tmp_path / "bad.png", expr="no_such_name")
    with pytest.raises(ExprError):
        view3d.render_png({"expr": "T"}, tmp_path / "bad.png")


def test_deformed_shape_uses_the_scale_of_the_flat_picture(pv):
    """As plots.field does it: without a given scale the largest shift is a tenth of the model's size."""
    r = solve(Model(example("bracket_stress")))
    m = r.model
    grid = view3d.to_pyvista(r, ["mises", "ux", "uy"])
    still = np.array(grid.points)
    shift = np.c_[np.asarray(grid.point_data["ux"]), np.asarray(grid.point_data["uy"]), np.zeros(len(still))]
    auto = 0.1 * m.geometry.size / np.hypot(shift[:, 0], shift[:, 1]).max()
    scene = view3d.FieldScene(pv.Plotter(off_screen=True, window_size=[400, 300]))
    try:
        scene.set_result(r)
        for deform, scale in ((["ux", "uy"], auto), (["ux", "uy", 25.0], 25.0)):
            scene.set_view({"expr": "mises", "deform": deform})
            assert not scene.message
            assert np.allclose(scene._data["field"].points, still + scale * shift / m.geometry.unit, atol=1e-6)
        assert scene._actors["rims"].GetVisibility()            # the shape before loading stays as a thin outline
    finally:
        scene.p.close()


# ---- the widgets, where there is a screen

@pytest.fixture
def app():
    if not view3d.available():
        pytest.skip(view3d.why_not())
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def spin(app, until=None, seconds=0.15, limit=120.0):
    """Let the window work for a moment, or until something is true."""
    end = time.time() + (limit if until else seconds)
    while time.time() < end and not (until and until()):
        app.processEvents()
        time.sleep(0.005)
    assert until is None or until(), "the window did not get there in time"


def shown(app, view, size=(700, 520)):
    view.resize(*size)
    view.show()
    spin(app)
    return view


def qt_point(view, at):
    """A place of the picture (pixels from the lower left) as a point of the widget."""
    from PySide6 import QtCore
    ratio = view.plotter.devicePixelRatioF()
    return QtCore.QPoint(int(at[0] / ratio), int(view.plotter.height() - 1 - at[1] / ratio))


def hover(app, view, at):
    """A pointer move sent straight to the picture. QTest.mouseMove moves the real pointer on macOS instead."""
    from PySide6 import QtCore, QtGui, QtWidgets
    Qt, p = QtCore.Qt, QtCore.QPointF(qt_point(view, at))
    move = QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, p, QtCore.QPointF(view.plotter.mapToGlobal(p.toPoint())),
                             Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    QtWidgets.QApplication.sendEvent(view.plotter, move)
    spin(app, seconds=0.25)


def click(app, view, at):
    from PySide6 import QtCore, QtTest
    QtTest.QTest.mouseClick(view.plotter, QtCore.Qt.MouseButton.LeftButton, pos=qt_point(view, at))
    spin(app, seconds=0.05)


def test_shape_view(app, pin):
    from PySide6 import QtCore, QtTest
    view = shown(app, view3d.ShapeView())
    picked, built = [], []
    view.picked.connect(lambda kind, name: picked.append((kind, name)))
    view.built.connect(lambda: built.append(1))
    try:
        view.set_model(pin)
        assert view.busy() and view.info.text() == "Meshing..."
        spin(app, until=lambda: built)
        assert not view.busy() and "2 boundaries" in view.info.text()
        assert view.scene.parts["boundaries"] == ["surface", "bottom"] and drawn(view.frame())
        plain = view.frame().astype(float)

        view.look("-z")                                         # from below the bottom face is in front
        spot = view.scene.on_screen("boundary", "bottom")
        assert view.scene.name_at(*spot) == ("boundary", "bottom")
        hover(app, view, spot)
        assert view.info.text() == "Boundary bottom"            # hovering names the face
        app.sendEvent(view.plotter, QtCore.QEvent(QtCore.QEvent.Type.Leave))
        assert "2 boundaries" in view.info.text()               # and leaving the picture brings the summary back
        click(app, view, spot)
        assert picked == [("boundary", "bottom")]
        view.look("iso")
        click(app, view, view.scene.on_screen("boundary", "surface"))
        assert picked[-1] == ("boundary", "surface")
        click(app, view, (3, 3))                                # empty space picks nothing
        centre = view.plotter.rect().center()                   # a drag turns the shape and picks nothing
        QtTest.QTest.mousePress(view.plotter, QtCore.Qt.MouseButton.LeftButton, pos=centre)
        QtTest.QTest.mouseMove(view.plotter, centre + QtCore.QPoint(40, 12))
        QtTest.QTest.mouseRelease(view.plotter, QtCore.Qt.MouseButton.LeftButton, pos=centre + QtCore.QPoint(40, 12))
        spin(app, seconds=0.05)
        assert len(picked) == 2

        view.look("iso")
        view.highlight("boundary", ["bottom"])
        assert view.scene.marked == ("boundary", ["bottom"]) and {"faces", "faces_rest"} <= set(view.scene._shown)
        marked = view.frame().astype(float)
        assert np.abs(marked - plain).mean() > 1.0              # the rest stepped back
        view.highlight("domain", ["sink"])
        assert "body" in view.scene._shown
        view.highlight("boundary", [])
        assert set(view.scene._shown) == {"faces"}
        view.edges.setChecked(True)
        view.labels.setChecked(True)
        view.perspective.setChecked(False)
        for key in "qew3":                                      # VTK's own keys must not end or change the view
            QtTest.QTest.keyClick(view.plotter, key)
        spin(app)
        assert view.plotter.isVisible() and drawn(view.frame())

        view.set_model(None)
        spin(app)
        assert view.scene.parts is None and view.info.text() == "" and not drawn(view.frame())
    finally:
        view.close()


def test_shape_view_keeps_only_the_last_model(app, pin):
    view = shown(app, view3d.ShapeView())
    built, failed = [], []
    view.built.connect(lambda: built.append(view.model.name))
    view.failed.connect(failed.append)
    try:
        flat = Model(example("heat_sink"))
        view.set_model(Model(example("pin_fin_3d")))            # dropped: the next one arrives while it meshes
        view.set_model(flat)
        spin(app, until=lambda: not view.busy())
        spin(app)
        assert built == [flat.name] and not view.scene.parts["solid"]
        assert not view.perspective.isChecked()                 # a flat shape is shown without perspective
        click(app, view, view.scene.on_screen("domain", "chip"))
        view.set_model(Model({"geometry": {"template": "rectangle"}, "mesh": {"refine": {"nowhere": 1}}}))
        spin(app, until=lambda: failed)
        assert "nowhere" in failed[0] and view.info.text() == failed[0] and view.scene.parts is None
    finally:
        view.close()


def test_shape_view_picks_in_a_flat_shape(app, sink):
    view = shown(app, view3d.ShapeView(), size=(1000, 700))     # large enough to hit the thin chip beside its edges
    picked = []
    view.picked.connect(lambda kind, name: picked.append((kind, name)))
    try:
        view.set_model(sink.model)
        spin(app, until=lambda: not view.busy())
        spin(app)
        click(app, view, view.scene.on_screen("boundary", "surface"))
        click(app, view, view.scene.on_screen("domain", "chip"))
        assert picked == [("boundary", "surface"), ("domain", "chip")]
        view.highlight("domain", ["chip"])
        assert {"body", "body_rest"} <= set(view.scene._shown)
    finally:
        view.close()


def test_field_view(app, small, warming):
    from PySide6 import QtCore, QtTest
    view = shown(app, view3d.FieldView())
    moved = []
    view.view_changed.connect(moved.append)
    camera = lambda: np.array(view.plotter.camera_position.to_list())     # noqa: E731
    try:
        view.set_result(small)
        view.set_view({"expr": "T", "kind": "surface"})
        spin(app)
        assert not view.scene.message and drawn(view.frame())
        lo, hi = view.scene._actors["field"].mapper.scalar_range
        assert np.isclose(hi, small.maximum("T"), rtol=1e-3) and lo < hi
        view.set_view({"expr": "T", "kind": "surface", "vmin": 300, "vmax": 500})
        assert tuple(view.scene._actors["field"].mapper.scalar_range) == (300.0, 500.0)
        view.set_view({"expr": "T", "kind": "surface", "levels": 4})          # isosurfaces
        assert view.scene._data["field"].n_cells > 0 and "ghost" in view.scene._actors
        view.set_view({"expr": "no_such_name"})
        assert "no_such_name" in view.info.text() and not view.scene._actors
        view.set_view({"expr": "T", "kind": "profile"})
        assert "flat picture" in view.info.text()

        view.set_result(warming)                                # a slice through a result with five times
        view.set_view({"expr": "T", "kind": "slice", "normal": "y", "position": 0.25, "vmin": 293.15, "vmax": 400})
        view.set_time(1)
        spin(app)
        cut = view.scene._data["field"]
        assert np.allclose(cut.points[:, 1], 0.25) and "ghost" in view.scene._actors
        assert view.scene._widget is not None and view.info.text() == "Drag the plane to move the slice"
        before, early = camera(), view.frame().astype(float)
        view.set_time(4)
        spin(app)
        assert np.abs(view.frame().astype(float) - early).mean() > 0.3       # the picture changed
        assert np.allclose(camera(), before)                                 # and the camera did not
        view.set_view({"expr": "T", "kind": "slice", "normal": "y", "position": 0.25, "vmin": 300, "vmax": 350})
        assert np.allclose(camera(), before)
        assert tuple(view.scene._actors["field"].mapper.scalar_range) == (300.0, 350.0)

        ren, origin = view.plotter.renderer, np.array(view.scene._widget.GetOrigin())      # drag the plane along y
        def at(point):                                                              # noqa: E306
            ren.SetWorldPoint(*point, 1.0)
            ren.WorldToDisplay()
            return qt_point(view, ren.GetDisplayPoint()[:2])
        a, b = at(origin), at(origin + [0.0, 0.3, 0.0])
        QtTest.QTest.mousePress(view.plotter, QtCore.Qt.MouseButton.LeftButton, pos=a)
        for f in np.linspace(0, 1, 7)[1:]:
            QtTest.QTest.mouseMove(view.plotter, a + (b - a) * float(f))
            spin(app, seconds=0.03)
        QtTest.QTest.mouseRelease(view.plotter, QtCore.Qt.MouseButton.LeftButton, pos=b)
        spin(app)
        assert len(moved) == 1 and 0.3 < moved[0]["position"] < 0.8
        assert np.allclose(view.scene._data["field"].points[:, 1], view.scene.spec["position"])
        assert np.allclose(camera(), before)

        view.set_result(None)
        spin(app)
        assert not view.scene._actors and not drawn(view.frame())
    finally:
        view.close()


def test_field_view_flat(app, sink):
    view = shown(app, view3d.FieldView())
    try:
        view.set_result(sink)
        view.set_view({"expr": "T", "levels": 8})
        spin(app)
        assert not view.scene.message and view.scene.flat and not view.perspective.isChecked()
        assert view.scene._data["lines"].n_cells > 0 and drawn(view.frame())
    finally:
        view.close()


def test_a_solid_is_shaded(pv, pin):
    """Clearing a picture takes PyVista's lights out. Without them every face has the same colour."""
    p = pv.Plotter(off_screen=True, window_size=(500, 400))
    scene = view3d.ShapeScene(p)
    for _ in range(2):
        scene.build(view3d.shape_parts(pin))
    assert len(p.renderer.lights) == 5
    body = np.asarray(scene.frame(), float).mean(axis=2)
    assert len(np.unique(body[100:300, 150:350].round(-1))) > 4
    p.close()


def test_names_in_a_flat_shape_keep_apart(pv):
    parts = view3d.shape_parts(Model(example("heat_sink")))
    points = [(n, np.asarray(p)) for kind in ("boundary", "domain") for n, p in parts["labels"][kind].items()]
    assert {"chip", "chip_bottom", "interface", "sink"} <= {n for n, _ in points}
    size = np.ptp(np.asarray(parts["faces"].points), axis=0).max()
    for i, (a, p) in enumerate(points):
        for b, q in points[i + 1:]:
            left = a if p[0] <= q[0] else b
            assert abs(p[0] - q[0]) >= 0.02 * size * len(left) or abs(p[1] - q[1]) >= 0.0599 * size, (a, b)
