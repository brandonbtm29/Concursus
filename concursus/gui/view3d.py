"""The shape and the results in 3D, drawn with PyVista when it is installed.

``to_pyvista`` and ``render_png`` need no Qt. ``ShapeView`` and ``FieldView`` are the widgets of the window.
PyVista and pyvistaqt are optional: ask ``available()`` first and fall back to the Matplotlib pictures.
"""
from __future__ import annotations

import importlib
import math
import os
import sys
import weakref
from pathlib import Path

import numpy as np

from ..expr import ExprError
from .style import COLORS

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    _Widget, _Thread, _signal = QtWidgets.QWidget, QtCore.QThread, QtCore.Signal
except ImportError:                                             # to_pyvista and render_png work without Qt
    QtCore = QtGui = QtWidgets = None
    _Widget = _Thread = object
    _signal = lambda *types: None                               # noqa: E731

PALETTE = ("#A9C8E8", "#B9DDB4", "#E6C3DC", "#F0E0A2", "#A8DAD4", "#D3C4EA", "#F1BDB6", "#CBD9A6", "#B7C6D8",
           "#E7D2B0", "#9FD3EE", "#D9B8C4")
_ISO = (math.cos(math.radians(24)) * math.cos(math.radians(-58)),      # the corner view of plots.surface3d
        math.cos(math.radians(24)) * math.sin(math.radians(-58)), math.sin(math.radians(24)))
VIEWS = {"iso": (_ISO, (0, 0, 1)), "+x": ((1, 0, 0), (0, 0, 1)), "-x": ((-1, 0, 0), (0, 0, 1)),
         "+y": ((0, 1, 0), (0, 0, 1)), "-y": ((0, -1, 0), (0, 0, 1)), "+z": ((0, 0, 1), (0, 1, 0)),
         "-z": ((0, 0, -1), (0, 1, 0))}
SCREENS = ("", "xcb", "cocoa", "windows")           # Qt platforms that can host the 3D widget
WIDE = 30.0                                         # degrees the eye takes in when a shape is fitted, as VTK has it
TURN, ZOOM = 15.0, 1.25                             # one press of a button turns by so many degrees, zooms by this factor
INSTALL = "Install it with pip install concursus[gui3d]."

_missing = None
_kept = weakref.WeakKeyDictionary()                 # result -> its converted grid and what was worked out from it


# ---- is it there

def _first(error):
    """The first line of an error's text, without a full stop."""
    return (str(error).strip().splitlines() or [type(error).__name__])[0].rstrip(".")


def missing():
    """Why PyVista or pyvistaqt cannot be imported, as one sentence, or an empty string when both import."""
    global _missing
    if _missing is None:
        _missing = ""
        for name, label in (("pyvista", "PyVista"), ("pyvistaqt", "pyvistaqt")):
            try:
                importlib.import_module(name)
            except Exception as e:                              # noqa: BLE001
                _missing = f"The 3D view needs {label}, which did not load here. {_first(e)}. {INSTALL}"
                break
    return _missing


def _platform():
    """Name of the Qt platform in use, or the one Qt would pick."""
    name = QtGui.QGuiApplication.platformName() if QtGui and QtGui.QGuiApplication.instance() else ""
    name = (name or os.environ.get("QT_QPA_PLATFORM", "")).split(":")[0]
    if not name and sys.platform.startswith("linux"):
        name = "xcb" if os.environ.get("DISPLAY") else "wayland" if os.environ.get("WAYLAND_DISPLAY") else "none"
    return name


def why_not():
    """One sentence saying why the 3D widgets cannot be used here, or an empty string when they can."""
    if os.environ.get("CONCURSUS_NO_3D", "") not in ("", "0"):
        return "The 3D view is switched off by CONCURSUS_NO_3D."
    if QtWidgets is None:
        return f"The 3D view needs PySide6. {INSTALL}"
    if _platform() not in SCREENS:      # asked before the libraries, so that nothing heavy loads where it cannot be used
        hint = " Start with QT_QPA_PLATFORM=xcb to use it." if _platform().startswith("wayland") else ""
        return f"The 3D view needs a real screen, and this one is '{_platform()}'.{hint}"
    return missing()


def available():
    """True when ``ShapeView`` and ``FieldView`` can draw here: PyVista and pyvistaqt import, Qt runs on a real
    screen (the offscreen platform crashes with a 3D widget) and CONCURSUS_NO_3D is not set to 1."""
    return not why_not()


def _pv():
    try:
        import pyvista
    except Exception as e:                                      # noqa: BLE001
        raise ExprError(f"3D pictures need PyVista, which did not load here. {_first(e)}. {INSTALL}")
    return pyvista


# ---- numbers to datasets

def _weld(P):
    """For each point the number of the place it sits at, so that coincident points share one number."""
    Q = np.round(P / (max(np.ptp(P, axis=0).max(), 1e-300) * 1e-8)).astype(np.int64)
    order = np.lexsort(Q.T)
    new = np.r_[True, (Q[order][1:] != Q[order][:-1]).any(axis=1)]
    place = np.empty(len(P), np.int64)
    place[order] = np.cumsum(new) - 1
    return place, order[new]


def _cells(pv, X, C):
    """A dataset from points and simplex cells: points, lines and triangles as PolyData, tets as a grid."""
    P = np.zeros((len(X), 3))
    P[:, : np.shape(X)[1]] = X
    C = np.asarray(C, np.int64).reshape(len(C), -1)
    if C.shape[1] == 4:
        return pv.UnstructuredGrid({pv.CellType.TETRA: C}, P)
    flat = np.c_[np.full(len(C), C.shape[1]), C].ravel()
    return pv.PolyData(P, **{{1: "verts", 2: "lines", 3: "faces"}[C.shape[1]]: flat})


def _part(pv, P, C, values=None):
    """Triangles or lines ``C`` of the points ``P`` as a PolyData holding only the points in use."""
    if not len(C):
        return pv.PolyData()
    used, inv = np.unique(C, return_inverse=True)
    out = _cells(pv, P[used], inv.reshape(np.shape(C)))
    for k, v in (values or {}).items():
        out.point_data[k] = np.asarray(v)[used]
    return out


def _welded(pv, ds):
    """A triangle or line PolyData with coincident points joined. Point values are averaged where they exist."""
    if ds.n_points == 0:
        return ds.copy()
    place, first = _weld(np.asarray(ds.points))
    C = (ds.faces.reshape(-1, 4) if ds.n_lines == 0 else ds.lines.reshape(-1, 3))[:, 1:]
    out = _cells(pv, np.asarray(ds.points)[first], place[C])
    for k in ds.point_data.keys():
        v = np.asarray(ds.point_data[k], float)
        ok = np.isfinite(v)
        with np.errstate(invalid="ignore", divide="ignore"):
            out.point_data[k] = (np.bincount(place, np.where(ok, v, 0.0), len(first))
                                 / np.bincount(place, ok.astype(float), len(first)))
    for k in ds.cell_data.keys():
        out.cell_data[k] = ds.cell_data[k]
    return _tag(out, like=ds)


def _tag(ds, model=None, like=None, **cell):
    """Attach what travels with a dataset: the names, the length unit and cell arrays."""
    if like is not None:
        for k in like.field_data.keys():
            ds.field_data[k] = like.field_data[k]
        return ds
    g = model.geometry
    ds.field_data["domains"], ds.field_data["boundaries"] = g.domains(), g.boundaries()
    ds.field_data["unit"] = [g.unit]
    for k, v in cell.items():
        ds.cell_data[k] = v
    return ds


def names(dataset, kind="boundary"):
    """The boundary or domain names a dataset from ``to_pyvista`` carries. Its cell array of the same kind
    holds an index into this list."""
    key = "boundaries" if kind == "boundary" else "domains"
    return [str(s) for s in dataset.field_data[key]] if key in dataset.field_data.keys() else []


def _revolved(pv, ds, degrees):
    """Sweep a flat axisymmetric dataset (r along x, z along y) around its axis. The result has z up."""
    flat = _welded(pv, ds)
    flat.points = np.asarray(flat.points)[:, [0, 2, 1]]
    out = flat.extrude_rotate(resolution=max(8, round(abs(degrees) / 6)), angle=float(degrees),
                              capping=abs(degrees) < 360).triangulate()
    return _tag(out, like=ds)


def _model_mesh(pv, model, boundaries):
    import ngsolve as ng
    m, d = model, model.dim
    names_ = m.geometry.boundaries() if boundaries else m.geometry.domains()
    if d == 1 and boundaries:
        x = np.cumsum([0.0] + [s[0] for s in m.geometry.segments])[:, None]
        ds = _tag(_cells(pv, x, np.arange(len(x))[:, None]), m, boundary=np.arange(len(x)))
        ds.cell_data["name"] = np.array(names_)
        return ds
    msh, k = m.mesh, d - 1 if boundaries else d
    ref = {1: [(0,), (1,)], 2: [(1, 0), (0, 1), (0, 0)], 3: [(1, 0, 0), (0, 1, 0), (0, 0, 1), (0, 0, 0)]}[k]
    rule, coords = ng.IntegrationRule(ref, [1.0] * len(ref)), ng.CF((ng.x, ng.y, ng.z)[:d])
    X, index = [], []
    for i, name in enumerate(names_):
        at = msh.MapToAllElements(rule, msh.Boundaries(name) if boundaries else msh.Materials(name))
        X.append(np.asarray(coords(at)).reshape(-1, d))
        index.append(np.full(len(X[-1]) // len(ref), i))
    X, index = np.concatenate(X), np.concatenate(index)
    ds = _tag(_cells(pv, X, np.arange(len(X)).reshape(-1, len(ref))), m,
              **{"boundary" if boundaries else "domain": index})
    ds.cell_data["name"] = np.array(names_ + [""])[index]
    return ds


def _result_mesh(pv, result, exprs, index, n):
    m, i = result.model, index % len(result.times) if result.times else 0
    kept = _kept.setdefault(result, {})
    at = kept.setdefault((n, "at"), {})                 # expression -> the time its array on the grid belongs to
    need = [e for e in dict.fromkeys(exprs) if at.get(e) != i]
    if need or n not in kept:
        if result.times:
            result.at(i)
        X, C, V, D = result.grid(need, n=n)
        if n not in kept or kept[n].n_points != len(X):
            kept[n] = _tag(_cells(pv, X / m.geometry.unit, C), m, domain=D)
            kept[n, "cells"] = np.asarray(C)
        for e in need:
            kept[n].point_data[e], at[e] = V[e], i
    kept[n].field_data["time"] = [result.times[i] if result.times else 0.0]
    return kept[n]


def to_pyvista(source, exprs=(), index=-1, boundaries=False, revolve=None, n=None):
    """A PyVista dataset of a model's mesh or of a result, in the model's own length unit.

    A ``Model`` gives its mesh with the cell arrays ``domain`` (an index) and ``name``. With ``boundaries=True``
    it gives the boundary surface instead (faces in 3D, edges in 2D, points in 1D) with the cell arrays
    ``boundary`` (an index) and ``name``. The names travel with the dataset: ``names(dataset)`` reads the list in
    ``field_data["boundaries"]`` or ``field_data["domains"]``, and ``field_data["unit"]`` is the length unit in
    metres. A ``Result`` gives the mesh with every expression of ``exprs`` as point data at stored time
    ``index``, worked out by the package itself so derived names work. That grid is kept per result and handed
    out again with only the arrays replaced, so copy it to keep a time. Elements do not share points, which
    keeps values exact where they jump. ``revolve=degrees`` sweeps an axisymmetric model around its axis for
    display, and ``n`` cuts every element into finer pieces as ``Result.grid`` does. Nothing is written to disk."""
    pv = _pv()
    if hasattr(source, "states") and not boundaries:
        ds, model = _result_mesh(pv, source, exprs, index, n), source.model
    else:
        model = getattr(source, "model", source)
        ds = _model_mesh(pv, model, boundaries)
    if revolve:
        if not model.axisymmetric:
            raise ExprError("only an axisymmetric model can be revolved")
        ds = _revolved(pv, ds, revolve)
    return ds


def _skin(P, C, D):
    """Outside triangles of every domain of a tet mesh whose elements share no points: point numbers, a number
    that the two sides of an interface have in common, whether the triangle is outside the whole body, and
    the tet it belongs to."""
    place, first = _weld(P)
    F = C[:, [[1, 2, 3], [0, 2, 3], [0, 1, 3], [0, 1, 2]]].reshape(-1, 3)
    K, dom, N = np.sort(place[F], axis=1), np.repeat(D, 4), len(first) + 1
    key = ((K[:, 0] * N + K[:, 1]) * N + K[:, 2] if N < 2_000_000       # one number per face while it fits in 63 bits
           else np.unique(K, axis=0, return_inverse=True)[1].reshape(-1))
    order = np.argsort(key, kind="stable")
    pair = np.flatnonzero(key[order][1:] == key[order][:-1])
    twin, inner = np.zeros(len(F), bool), np.zeros(len(F), bool)
    twin[order[pair]] = twin[order[pair + 1]] = True
    same = pair[dom[order[pair]] == dom[order[pair + 1]]]
    inner[order[same]] = inner[order[same + 1]] = True
    shared = np.empty(len(F), np.int64)
    shared[order] = np.cumsum(np.r_[True, key[order][1:] != key[order][:-1]]) - 1
    F, apex, keep = F[~inner], C.reshape(-1)[~inner], np.flatnonzero(~inner)
    normal = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    inward = np.einsum("ij,ij->i", normal, P[apex] - P[F[:, 0]]) > 0
    F[inward] = F[inward][:, ::-1]              # every triangle now faces away from its own tet
    return F, shared[keep], ~twin[keep], keep // 4


def _edges(pv, surface, groups=None):
    """Creases and rims of a triangle surface as lines, taken group by group so that every named face gets
    its own rim."""
    tri = surface.faces.reshape(-1, 4)[:, 1:]
    out = []
    for g in np.unique(groups) if groups is not None else [None]:
        part = _welded(pv, _part(pv, np.asarray(surface.points), tri if g is None else tri[groups == g]))
        e = part.extract_feature_edges(feature_angle=35, boundary_edges=True, feature_edges=True, manifold_edges=False,
                                       non_manifold_edges=True)
        if e.n_points:
            out.append(e)
    return out[0].merge(out[1:]) if out else pv.PolyData()


def _size_text(ds):
    """Outer sizes of a dataset as text in a handy unit, for example 30 x 30 x 19 mm."""
    from ..plots import _length_unit
    b, unit = np.array(ds.bounds).reshape(3, 2), float(ds.field_data["unit"][0])
    ext = (b[:, 1] - b[:, 0]) * unit
    label, f = _length_unit(float(np.linalg.norm(ext)))
    return " x ".join(f"{e * f:.3g}" for e in ext if e > 1e-12 * max(ext.max(), 1e-300)) + f" {label}"


def filled(frame):
    """The share of a picture that is not paper. A drawn shape fills a few percent or more, the small axes
    alone far less than one percent and a frame that never arrived nothing or everything."""
    img = np.asarray(frame)[..., :3].astype(int)
    return float((np.abs(img - _rgba(COLORS["paper"])[:3]).max(axis=-1) > 8).mean())


# ---- scenes: these draw into any PyVista plotter, on screen or off

def _rgba(colour, weight=1.0):
    c = colour.lstrip("#")
    return [int(weight * int(c[i:i + 2], 16)) for i in (0, 2, 4)] + [255]


class _Scene:
    air = 1.08          # how much wider than the shape the fitted picture is

    def __init__(self, plotter):
        self.p, self.flat = plotter, False
        plotter.set_background(COLORS["paper"])
        try:
            plotter.add_axes(interactive=False, color=COLORS["ink"], line_width=2)
        except Exception:                                       # noqa: BLE001
            pass                                                # the small axes are a nicety

    def _empty(self):
        """Take everything out of the picture. PyVista takes the lights out as well, so they are put back."""
        self.p.clear()
        self.p.enable_lightkit()

    def look(self, view=None):
        """Turn to a named view (iso, +x, -x, +y, -y, +z, -z) and fit the picture."""
        vec, up = VIEWS.get(view or ("+z" if self.flat else "iso"), VIEWS["iso"])
        self.p.view_vector(vec, up)
        self.fit()

    def fit(self):
        """Bring the whole picture into the window, with a little air around it."""
        self.p.camera.view_angle = WIDE
        self.p.reset_camera()
        cam, (w, h) = self.p.camera, self.p.window_size
        if w < 1 or h < 1:
            return
        room = self.air / min(1.0, w / max(h, 1))
        if cam.parallel_projection:
            cam.parallel_scale *= room
        elif w < h:
            cam.position = tuple(np.array(cam.focal_point) + (np.array(cam.position) - cam.focal_point) * room)
            self.p.renderer.ResetCameraClippingRange()
        self.p.render()

    def turn(self, left=0.0, up=0.0):
        """Turn the shape by so many degrees as if it were dragged: its front goes to the left, or up. Left and
        right turn it about the z axis, so it stays upright. Up and down end at the views from straight below
        and straight above."""
        cam = self.p.camera
        focus, top = np.array(cam.focal_point), np.array(cam.up)
        eye = np.array(cam.position) - focus

        def about(axis, degrees, v):
            a = math.radians(degrees)
            return v * math.cos(a) + np.cross(axis, v) * math.sin(a) + axis * (axis @ v) * (1 - math.cos(a))

        if up:
            side = np.cross(top, eye)                           # to the right in the picture
            side /= np.linalg.norm(side)
            top = np.cross(eye, side) / np.linalg.norm(eye)     # square to the line of sight
            if top[2] > -1e-6:                                  # upright, and stays so
                high = math.degrees(math.atan2(eye[2] / np.linalg.norm(eye), top[2]))
                up = min(max(up, high - 90), high + 90)
            eye, top = about(side, up, eye), about(side, up, top)
        if left:
            z = np.array([0.0, 0.0, 1.0])
            left = left if top[2] > -1e-6 else -left            # seen upside down, the front goes the other way
            eye, top = about(z, left, eye), about(z, left, top)
        cam.position, cam.up = tuple(focus + eye), tuple(top)
        self.p.renderer.ResetCameraClippingRange()
        self.p.render()

    def zoom(self, factor):
        """Enlarge the picture by a factor, or shrink it by one below 1. The eye stays where it is and takes in
        less, because moving closer would end inside the shape."""
        cam = self.p.camera
        focus, wide = np.array(cam.focal_point), cam.view_angle / factor
        cam.parallel_scale /= factor                            # both ways, so that the Perspective tick keeps the size
        cam.view_angle = min(wide, WIDE)
        cam.position = tuple(focus + (np.array(cam.position) - focus) * max(wide / WIDE, 1.0))
        self.p.renderer.ResetCameraClippingRange()
        self.p.render()

    def steer(self):
        """Let the mouse turn a solid. A flat shape can only be moved and zoomed: there is no other side to it."""
        try:
            if self.flat:
                drag = [f"{key}{button}" for button in ("left", "middle") for key in ("", "shift_", "control_")]
                self.p.enable_custom_trackball_style(**dict.fromkeys(drag, "pan"), shift_right="dolly")
            else:
                self.p.enable_trackball_style()
        except Exception:                                       # noqa: BLE001
            pass                                                # an off-screen plotter has nothing to steer

    def perspective(self, on):
        (self.p.disable_parallel_projection if on else self.p.enable_parallel_projection)()
        self.p.render()

    def _note(self, text):
        self.p.add_text(text, position="upper_left", font_size=9, color=COLORS["ink"], name="note", render=False)

    def frame(self):
        """The picture as an array, to tell a drawn frame from a blank one."""
        return np.asarray(self.p.screenshot(return_img=True))




def _label_points(ds, kind, names_):
    """For every name a point on its own cells near their middle, as {name: point}."""
    if ds.n_cells == 0:
        return {}
    centres, index, out = np.asarray(ds.cell_centers().points), np.asarray(ds.cell_data[kind]), {}
    for i, name in enumerate(names_):
        c = centres[index == i]
        if len(c):
            out[name] = c[np.argmin(np.linalg.norm(c - c.mean(axis=0), axis=1))]
    return out


def _spread_labels(groups, bounds):
    """Label points for a flat shape, moved apart where the names would cover each other. ``groups`` is a list
    of (dataset, kind, names). A name is written to the right of its point and takes about 2 % of the shape's
    width for each letter and 6 % of it in height. Small parts choose first, near their middle. A name that
    finds no room on its own part stands just below or above it."""
    size, todo = max(np.ptp(np.array(bounds).reshape(3, 2), axis=1).max(), 1e-300), []
    out, taken = {kind: {} for _, kind, _ in groups}, []
    for ds, kind, names_ in groups:
        if ds.n_cells:
            centres, index = np.asarray(ds.cell_centers().points), np.asarray(ds.cell_data[kind])
            todo += [(np.ptp(c, axis=0).max(), kind, name, c) for i, name in enumerate(names_) if len(c := centres[index == i])]
    for _, kind, name, c in sorted(todo, key=lambda x: x[0]):
        spots = np.concatenate([c, c - (0, 0.07 * size, 0), c + (0, 0.07 * size, 0)])
        cost = np.linalg.norm(spots - c.mean(axis=0), axis=1) / size + np.repeat((0, 0.2, 0.25), len(c))
        for other, q in taken:
            dx = spots[:, 0] - q[0]
            cost += 10 * ((dx < 0.02 * size * (len(other) + 1)) & (-dx < 0.02 * size * (len(name) + 1))
                          & (abs(spots[:, 1] - q[1]) < 0.06 * size))
        out[kind][name] = spots[np.argmin(cost)]
        taken.append((name, out[kind][name]))
    return out


def shape_parts(model, revolve=None):
    """Everything ``ShapeScene`` draws for a model, worked out without a plotter so a thread can do it:
    the named boundaries, the domains, the rims of the faces and where the name labels go."""
    pv = _pv()
    faces, body = to_pyvista(model, boundaries=True, revolve=revolve), to_pyvista(model, revolve=revolve)
    if model.dim == 3:          # of the volume only the outside of every domain is ever drawn
        P, dom = np.asarray(body.points), np.asarray(body.cell_data["domain"])
        tri, _, _, tet = _skin(P, body.cells_dict[pv.CellType.TETRA], dom)
        skin = _part(pv, P, tri)
        skin.cell_data["domain"] = dom[tet]
        body = _tag(skin, like=body)
    solid = model.dim == 3 or bool(revolve)
    parts = dict(faces=faces, body=body, solid=solid, boundaries=names(faces), domains=names(body, "domain"),
                 rims=_edges(pv, faces, np.asarray(faces.cell_data["boundary"])) if solid and faces.n_cells else None)
    parts["labels"] = ({"boundary": _label_points(faces, "boundary", parts["boundaries"]),
                        "domain": _label_points(body, "domain", parts["domains"])} if solid else
                       _spread_labels([(faces, "boundary", parts["boundaries"]), (body, "domain", parts["domains"])], faces.bounds))
    nd, nb = len(parts["domains"]), len(parts["boundaries"])
    parts["summary"] = (f"{nd} domain{'s' * (nd != 1)}, {nb} boundar{'ies' if nb != 1 else 'y'}, "
                        f"{model.mesh.ne} elements, {_size_text(faces)}")
    return parts


class ShapeScene(_Scene):
    """A shape with its named boundaries and domains. A solid shows its faces, a flat shape its filled
    domains with the boundaries as lines."""

    def __init__(self, plotter):
        super().__init__(plotter)
        self.parts, self.marked, self.edges, self.labels = None, ("", []), False, False
        self._shown, self._luts = {}, {}

    def clear(self, note=""):
        self._empty()
        self.parts, self._shown, self._luts = None, {}, {}
        if note:
            self._note(note)
        self.p.render()

    def build(self, parts, keep_camera=False):
        pv = _pv()
        self._empty()
        self.parts, self._shown, self._luts = parts, {}, {}
        changed, self.flat = self.flat == parts["solid"], not parts["solid"]
        for kind, key in (("boundary", "boundaries"), ("domain", "domains")):
            lut, count = pv.LookupTable(), max(len(parts[key]), 1)
            lut.n_values, lut.scalar_range = count, (-0.5, count - 0.5)
            # flat shapes: domains start further along the palette, and lines get more weight than a filled face
            shift, weight = 5 * (self.flat and kind == "domain"), 0.62 if self.flat and kind == "boundary" else 1.0
            lut.values = np.array([_rgba(PALETTE[(i + shift) % len(PALETTE)], weight) for i in range(count)], np.uint8)
            self._luts[kind] = lut
        if parts["rims"] is not None and parts["rims"].n_points:
            self.p.add_mesh(parts["rims"], color=COLORS["navy_soft"], line_width=1.3, lighting=False, name="rims",
                            reset_camera=False, render=False)
        self.marked = (self.marked[0], [s for s in self.marked[1] if s in parts["boundaries"] + parts["domains"]])
        self._paint()
        self.show_names(self.labels)
        self.steer()
        if changed or not keep_camera:
            self.perspective(not self.flat)
            self.look()
        self.p.render()

    def _show(self, name, ds, kind, colour=None, opacity=1.0, width=4):
        """Draw one group of cells: in the colours of their names, or in one colour."""
        if ds is None or ds.n_cells == 0:
            return
        look = dict(color=colour) if colour else dict(scalars=kind, preference="cell", cmap=self._luts[kind],
                                                      show_scalar_bar=False)
        thin = name.startswith("body") and not self.parts["body"].n_lines       # here the width is that of the mesh
        line = dict(line_width=1 if thin else width, point_size=3.5 * width,
                    render_points_as_spheres=True) if self.flat else {}
        actor = self.p.add_mesh(ds, name=name, opacity=opacity, lighting=not self.flat, edge_color=COLORS["muted"],
                                ambient=0.4, diffuse=0.75,      # light enough for the soft colours to stay soft
                                show_edges=self.edges and name.startswith("body" if self.flat else "faces"),
                                reset_camera=False, render=False, **look, **line)
        self._shown[name] = (actor, ds, kind)

    def _paint(self):
        """Every name in its own soft colour, or the marked names in the accent colour with the rest
        stepping back. A marked face is drawn solid and the rest see-through, so it shows from any side."""
        kind, chosen = self.marked
        parts, solid, pale, accent = self.parts, self.parts["solid"], COLORS["line"], COLORS["orange"]
        self.p.remove_actor(list(self._shown), render=False)
        self._shown = {}

        def split(key, k):
            index = np.asarray(parts[key].cell_data[k]) if parts[key].n_cells else np.zeros(0, int)
            all_names = parts["boundaries" if k == "boundary" else "domains"]
            mark = np.isin(index, [i for i, s in enumerate(all_names) if s in chosen])
            return parts[key].extract_cells(mark), parts[key].extract_cells(~mark)

        if not chosen:
            self._show("body", None if solid else parts["body"], "domain", opacity=0.6)
            self._show("faces", parts["faces"], "boundary")
        elif kind == "boundary":
            front, rest = split("faces", "boundary")
            self._show("body", None if solid else parts["body"], "domain", pale, 0.5)
            self._show("faces_rest", rest, "boundary", pale if solid else COLORS["off"], 0.3 if solid else 1.0)
            self._show("faces", front, "boundary", accent, width=6)
        else:
            front, rest = split("body", "domain")
            self._show("body_rest", None if solid else rest, "domain", pale, 0.5)
            self._show("body", front, "domain", accent, 1.0 if solid else 0.85)
            self._show("faces", parts["faces"], "boundary", pale if solid else COLORS["off"], 0.2 if solid else 1.0)

    def highlight(self, kind, names_):
        """Show the named boundaries or domains in the accent colour and let the rest step back.
        An empty list gives every name its own colour again."""
        self.marked = (kind, [names_] if isinstance(names_, str) else list(names_ or []))
        if self.parts:
            self._paint()
            self.p.render()

    def show_edges(self, on):
        self.edges = bool(on)
        for name, (actor, _, _) in self._shown.items():
            if name.startswith("body" if self.flat else "faces"):
                actor.prop.show_edges = self.edges
        self.p.render()

    def show_names(self, on):
        self.labels = bool(on)
        self.p.remove_actor(["names_boundary", "names_domain"], render=False)
        for kind, colour in (("boundary", COLORS["navy"]), ("domain", COLORS["orange_dark"])):
            pts = self.parts["labels"][kind] if self.parts and self.labels else {}
            if pts and (kind == "boundary" or self.flat or len(pts) > 1):
                self.p.add_point_labels(np.array(list(pts.values())), list(pts), name=f"names_{kind}", font_size=13,
                                        text_color=colour, shape_color=COLORS["paper"], shape_opacity=0.85, margin=4,
                                        show_points=False, always_visible=True, reset_camera=False, render=False)
        self.p.render()

    def name_at(self, x, y):
        """What is drawn at a place of the picture, in pixels from its lower left corner: ("boundary", name),
        ("domain", name) in a flat shape, or None."""
        from vtkmodules.vtkRenderingCore import vtkCellPicker
        for prefix in ("faces", "body"):
            picker = vtkCellPicker()
            # a line is caught within a few pixels, a face only where the pointer is
            picker.SetTolerance(3.5 / math.hypot(*self.p.window_size) if self.flat and prefix == "faces" else 0.0005)
            picker.PickFromListOn()
            shown = {a.GetAddressAsString(""): (ds, k) for n, (a, ds, k) in self._shown.items() if n.startswith(prefix)}
            for n, (a, _, _) in self._shown.items():
                if n.startswith(prefix) and not (prefix == "body" and self.parts["solid"]):
                    picker.AddPickList(a)
            if picker.GetPickList().GetNumberOfItems() and picker.Pick(float(x), float(y), 0.0, self.p.renderer) \
                    and picker.GetCellId() >= 0:
                ds, kind = shown[picker.GetActor().GetAddressAsString("")]
                i = int(ds.cell_data[kind][picker.GetCellId()])
                return kind, self.parts["boundaries" if kind == "boundary" else "domains"][i]
        return None

    def on_screen(self, kind, name):
        """Where the label point of a boundary or domain lands in the picture, in pixels from the lower left."""
        r = self.p.renderer
        r.SetWorldPoint(*self.parts["labels"][kind][name], 1.0)
        r.WorldToDisplay()
        return r.GetDisplayPoint()[:2]


def _kind(model, spec):
    kind = spec.get("kind") or "auto"
    return {1: "profile", 2: "field", 3: "surface"}[model.dim] if kind == "auto" else kind


def can_show(result, spec):
    """True when ``FieldView`` can draw this view: a surface or a slice of a 3D model, or the heat map of a
    2D model. Lines, histories, arrows and streamlines stay with Matplotlib."""
    extras = any(spec.get(k) for k in ("arrows", "streamlines", "region"))
    return bool(spec.get("expr")) and not extras and (result.model.dim, _kind(result.model, spec)) in (
        (2, "field"), (3, "surface"), (3, "slice"))


class FieldScene(_Scene):
    """One view of a result: the coloured surface, a slice, isosurfaces or the deformed shape. ``moved`` is
    called with the changed keys of the view when the slice plane has been dragged."""
    air = 1.22          # room for the colour bar under the shape

    def __init__(self, plotter, handle=False, moved=None):
        super().__init__(plotter)
        plotter.camera.SetWindowCenter(0.0, -0.14)
        self.handle, self.moved = handle, moved
        self.result, self.spec, self.index, self.message = None, {}, -1, ""
        self._key = self._shape = self._widget = self._bar = None
        self._data, self._actors, self._drag = {}, {}, False

    def set_result(self, result):
        self.result, self._key = result, None
        self.draw()

    def set_view(self, spec):
        self.spec = dict(spec or {})
        self.draw()

    def set_time(self, index):
        self.index = int(index)
        self.draw()

    def _wipe(self, note=""):
        self._empty()
        self.p.clear_plane_widgets()
        self._key = self._widget = self._bar = None
        self._data, self._actors, self.message = {}, {}, note
        if note:
            self._note(note)

    def _body(self, grid, C):
        """The parts that stay the same over time: the skin as numbers, the faint body and its rims."""
        pv, kept = _pv(), _kept[self.result]
        if "body" not in kept:
            P = np.asarray(grid.points)
            if C.shape[1] == 4:
                skin = _skin(P, C, np.asarray(grid.cell_data["domain"]))
                ghost = _part(pv, P, skin[0][skin[2]])
            else:
                skin, ghost = None, _part(pv, P, C)
            kept["body"] = (skin, ghost, _edges(pv, ghost))
        return kept["body"]

    def _parts(self):
        from ..plots import CMAPS, _length_unit, _title, contour_parts
        pv, r, s = _pv(), self.result, self.spec
        m, expr = r.model, s.get("expr")
        if not can_show(r, s):
            raise ExprError("This view is a flat picture. The 3D view shows a surface or a slice of a 3D model "
                            "and the heat map of a 2D model.")
        nd, kind, unit = m.dim, _kind(m, s), m.geometry.unit
        deform, levels = list(s.get("deform") or []), s.get("levels") or 0
        grid = to_pyvista(r, [expr] + deform[:nd], self.index)
        C, P = _kept[r][None, "cells"], np.asarray(grid.points)
        v = np.asarray(grid.point_data[expr], float)
        skin, ghost, rims = self._body(grid, C)
        ok = np.isfinite(v)[C].all(axis=1)
        revolve = s.get("revolve") if m.axisymmetric else None
        mirror = m.axisymmetric and not revolve and s.get("mirror") is not False
        lit, plane, lines, title = nd == 3 or bool(revolve), None, None, s.get("title") or _title(
            r, expr, self.index % max(len(r.times), 1))
        if deform and kind != "slice":
            U = np.zeros((len(P), 3))
            U[:, :nd] = np.nan_to_num(np.array([grid.point_data[d] for d in deform[:nd]]).T)
            big = np.abs(U[np.unique(skin[0])]).max() if nd == 3 else np.hypot(U[:, 0], U[:, 1]).max()
            scale = deform[nd] if len(deform) > nd and deform[nd] else 0.1 * m.geometry.size / max(big, 1e-300)
            P = P + float(scale) * U / unit
        lo, hi = (np.nanmin(v), np.nanmax(v)) if np.isfinite(v).any() else (0.0, 1.0)

        def contours(ds):   # lines on a surface, or isosurfaces in a body
            a = lo if s.get("vmin") is None else m.number(s["vmin"])
            b = hi if s.get("vmax") is None else m.number(s["vmax"])
            at = np.linspace(a, b, int(levels) + 2)[1:-1] if np.ndim(levels) == 0 else [m.number(q) for q in levels]
            corners = (ds.triangulate().faces.reshape(-1, 4) if isinstance(ds, pv.PolyData) else
                       ds.cells.reshape(-1, 5))[:, 1:]          # triangles, or the tetrahedra of a body
            made = pv.PolyData()
            for at, out in contour_parts(ds.point_data[expr], at, corners, ds.points, a, b, np.ndim(levels) > 0):
                part = ds if out is None else ds.extract_points(~out, adjacent_cells=False)
                part = part.contour(at, scalars=expr)
                made = part if made.n_points == 0 else made.merge(part, merge_points=False)
            return made

        if nd == 2:
            field = _part(pv, P, C[ok], {expr: v})
            if levels and not revolve and field.n_points:
                lines = contours(field)
            if revolve:
                field = _revolved(pv, field, revolve)
            if mirror and field.n_points:
                field = field.merge(field.reflect((1, 0, 0)), merge_points=False)
                if lines is not None and lines.n_points:
                    lines = lines.merge(lines.reflect((1, 0, 0)), merge_points=False)
            ghost, rims = None, rims if deform and not mirror and not revolve else None
        elif kind == "surface" and not levels:
            tri, shared = skin[0], skin[1]
            good = np.isfinite(v)[tri].all(axis=1)
            both = np.bincount(shared, good, shared.max() + 1)[shared] > 1      # an interface with values on both sides
            field = _part(pv, P, tri[good & ~both], {expr: v})
            ghost, rims = None, rims if deform else None
            if field.n_points:
                lo, hi = np.nanmin(field.point_data[expr]), np.nanmax(field.point_data[expr])
        else:
            src = grid if ok.all() else grid.extract_cells(ok)
            if kind == "slice":
                k = "xyz".index(str(s.get("normal") or "z").lower())
                b = np.array(grid.bounds).reshape(3, 2)
                origin = b.mean(axis=1)
                if s.get("position") not in (None, ""):
                    origin[k] = m.number(s["position"]) / unit
                field = src.slice(normal="xyz"[k], origin=origin)
                lit, plane = False, (k, origin, b)
                if field.n_points:
                    lo, hi = np.nanmin(field.point_data[expr]), np.nanmax(field.point_data[expr])
                    lines = contours(field) if levels else None
                label, f = _length_unit(m.geometry.size)
                title += f"   {'xyz'[k]} = {origin[k] * unit * f:.4g} {label}"
            else:
                field = contours(src)
        cmap = s.get("cmap") or CMAPS.get(expr, "viridis")
        style = {"field": dict(scalars=expr, cmap=cmap, show_scalar_bar=False, lighting=lit,
                               ambient=0.8, diffuse=0.25,       # so that shade does not read as another value
                               show_edges=bool(s.get("mesh")), edge_color=COLORS["muted"], line_width=1),
                 "lines": dict(color=COLORS["ink"], line_width=1, opacity=0.6, lighting=False),
                 "ghost": dict(color=COLORS["line"], opacity=0.16),
                 "rims": dict(color=COLORS["navy_soft"], line_width=1, opacity=0.55, lighting=False)}
        key = (kind, expr, nd, bool(deform), bool(np.size(levels) and np.any(levels)), str(s.get("normal") or "z"),
               cmap, bool(s.get("mesh")), mirror, revolve)
        return dict(field=field, lines=lines, ghost=ghost, rims=rims, style=style, key=key, range=(lo, hi), plane=plane,
                    title=title, flat=nd == 2 and not revolve, bounds=np.array(grid.bounds))

    def _put(self, name, ds, **style):
        if ds is None or ds.n_points == 0:
            if name in self._actors:
                self._actors[name].SetVisibility(False)
        elif name not in self._actors:
            self._data[name] = ds
            self._actors[name] = self.p.add_mesh(ds, name=name, reset_camera=False, render=False, **style)
        else:
            self._data[name].copy_from(ds, deep=False)
            self._actors[name].SetVisibility(True)

    def draw(self):
        """Bring the picture up to date. Only a new body moves the camera: a new time, range or slice
        position leaves it where it is."""
        if self.result is None or not self.spec.get("expr"):
            self._wipe()
            return self.p.render()
        try:
            new = self._parts()
            if new["key"] != self._key:
                self._wipe()
                self._key = new["key"]
            for name in ("ghost", "rims", "field", "lines"):
                self._put(name, new[name], **new["style"][name])
        except Exception as e:                                  # noqa: BLE001
            self._wipe(str(e) if isinstance(e, ExprError) else f"This view could not be drawn. {_first(e)}.")
            return self.p.render()
        self.message = ""
        m, s = self.result.model, self.spec
        lo = new["range"][0] if s.get("vmin") is None else m.number(s["vmin"])
        hi = new["range"][1] if s.get("vmax") is None else m.number(s["vmax"])
        hi = hi if hi > lo else lo + max(abs(lo), 1e-30) * 1e-9
        if "field" in self._actors:
            self._actors["field"].mapper.scalar_range = (float(lo), float(hi))
            if self._bar is None:
                from ..plots import _label
                # VTK writes a bar's own title over its numbers when it lies flat, so the label is a text of its own
                self._bar = self.p.add_scalar_bar(title="", mapper=self._actors["field"].mapper, vertical=False,
                                                  position_x=0.22, position_y=0.02, width=0.56, height=0.09, n_labels=5,
                                                  color=COLORS["ink"], label_font_size=13, render=False)
                text = self.p.add_text(_label(self.result, s["expr"]), position=(0.5, 0.125), viewport=True, font_size=7,
                                       color=COLORS["ink"], name="bar_label", render=False)
                text.GetTextProperty().SetJustificationToCentered()
            # enough digits to tell the ends of a narrow range apart
            digits = math.ceil(math.log10(max(abs(lo), abs(hi), 1e-300) / (hi - lo))) + 3
            self._bar.SetLabelFormat(f"%.{min(max(digits, 4), 10)}g")
            self._bar.SetNumberOfLabels(5 if self.p.window_size[0] >= 520 and digits <= 6 else 3)
        self._note(new["title"])
        if new["plane"] and self.handle:
            self._place_handle(*new["plane"])
        shape = (tuple(np.round(new["bounds"], 9)), new["flat"])
        if shape != self._shape:
            self._shape, self.flat = shape, new["flat"]
            self.steer()
            self.perspective(not self.flat)
            self.look()
        self.p.render()

    # ---- the slice plane as a handle
    def _place_handle(self, k, origin, bounds):
        if self._widget is None:
            w = self._widget = self.p.add_plane_widget(
                self._dragged, normal="xyz"[k], origin=origin, bounds=bounds.ravel(), factor=1.0, color=COLORS["orange"],
                assign_to_axis="xyz"[k], origin_translation=False, outline_translation=False, test_callback=False,
                interaction_event="always")
            orange = [c / 255 for c in _rgba(COLORS["orange"])[:3]]
            for prop, opacity in ((w.GetOutlineProperty(), 0.0), (w.GetSelectedOutlineProperty(), 0.0),
                                  (w.GetEdgesProperty(), 1.0), (w.GetSelectedPlaneProperty(), 0.25)):
                prop.SetColor(*orange)
                prop.SetOpacity(opacity)
            w.GetEdgesProperty().SetLineWidth(2)
            w.AddObserver("StartInteractionEvent", lambda *a: setattr(self, "_drag", True))
            w.AddObserver("EndInteractionEvent", self._dropped)
        elif not self._drag:
            self._widget.SetOrigin(*origin)

    def _dragged(self, normal, origin):
        k = "xyz".index(str(self.spec.get("normal") or "z").lower())
        self.spec["position"] = float(origin[k]) * self.result.model.geometry.unit
        self.draw()

    def _dropped(self, *a):
        self._drag = False
        if self.moved and self.spec.get("position") is not None:
            self.moved({"position": float(f"{self.spec['position']:.4g}")})


def render_png(source, path, result=None, size=(900, 650), view=None, **options):
    """Write a picture without a screen and without Qt. ``source`` is a ``Model`` (the shape with its named
    faces; options ``names``, ``edges``, ``highlight=(kind, names)``, ``revolve``), a ``Result`` (the options are
    the keys of a plot description such as ``expr``, ``kind``, ``normal``), a plot description itself together
    with ``result=``, or a dataset from ``to_pyvista`` (options go to PyVista's ``add_mesh``). ``view`` is one of
    iso, +x, -x, +y, -y, +z, -z."""
    pv = _pv()
    p = pv.Plotter(off_screen=True, window_size=[int(size[0]), int(size[1])])
    try:
        if isinstance(source, dict) or hasattr(source, "states"):
            spec = {**source, **options} if isinstance(source, dict) else options
            res = result if isinstance(source, dict) else source
            if res is None:
                raise ExprError("a plot description needs its result: render_png(spec, path, result=result)")
            scene = FieldScene(p)
            scene.index = int(spec.pop("time", -1))
            scene.set_result(res)
            scene.set_view(spec)
            if scene.message:
                raise ExprError(scene.message)
        elif hasattr(source, "geometry"):
            scene = ShapeScene(p)
            scene.labels, scene.edges = options.get("names", True), options.get("edges", False)
            scene.marked = tuple(options.get("highlight") or ("", []))
            scene.build(shape_parts(source, revolve=options.get("revolve")))
        else:
            scene = _Scene(p)
            if "boundary" in source.cell_data.keys() and "scalars" not in options:
                options = {"scalars": "boundary", "cmap": list(PALETTE), "show_scalar_bar": False, **options}
            p.add_mesh(source, **options)
            scene.flat = bool(np.ptp(np.asarray(source.points)[:, 2]) == 0)
            scene.look()
        if view:
            scene.look(view)
        p.screenshot(str(path))
    finally:
        p.close()
    return Path(path)


# ---- the widgets

def _plain(error):
    """An error as one sentence for the user, never a traceback."""
    return str(error) if isinstance(error, ExprError) else f"The shape could not be meshed. {_first(error)}."


class _Mesher(_Thread):
    """Meshes a model and works out what the shape view draws, away from the window's own thread."""
    done = _signal(int, object, str)

    def __init__(self, job, model, revolve):
        super().__init__()
        self.job, self.model, self.revolve = job, model, revolve

    def run(self):
        try:
            from ..model import KERNEL
            with KERNEL:                                        # one user of the mesher at a time
                parts = shape_parts(self.model, self.revolve)
            self.done.emit(self.job, parts, "")
        except Exception as e:                                  # noqa: BLE001
            self.done.emit(self.job, None, _plain(e))


STEER = (("in", "Zoom in", ""), ("out", "Zoom out", ""), ("fit", "Fit", "Bring the whole shape into view"),
         ("left", "Turn left", "The front goes to the left, as when you drag it there"),
         ("right", "Turn right", "The front goes to the right, as when you drag it there"),
         ("up", "Tilt up", "The front goes up, to see more of the underside"),
         ("down", "Tilt down", "The front goes down, to see more of the top"))


def _steer_icon(kind):
    """A drawing for one of the buttons beside the picture: a magnifier, or an arrow around an axis."""
    pm = QtGui.QPixmap(40, 40)
    pm.setDevicePixelRatio(2)
    pm.fill(QtCore.Qt.GlobalColor.transparent)
    p, P = QtGui.QPainter(pm), QtCore.QPointF
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    pen = QtGui.QPen(QtGui.QColor(COLORS["navy_soft"]), 1.7)
    pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    if kind in ("in", "out"):
        p.drawEllipse(P(8.5, 8.5), 5.8, 5.8)
        p.drawLine(P(12.8, 12.8), P(17.2, 17.2))
        p.drawLine(P(5.9, 8.5), P(11.1, 8.5))
        if kind == "in":
            p.drawLine(P(8.5, 5.9), P(8.5, 11.1))
    else:                                                       # drawn as Turn right, then mirrored or laid on its side
        p.translate(10, 10)
        p.scale(-1 if kind == "left" else 1, -1 if kind == "up" else 1)
        p.rotate(90 if kind in ("up", "down") else 0)
        p.setPen(QtGui.QPen(QtGui.QColor(COLORS["off"]), 1.3, QtCore.Qt.PenStyle.DotLine))
        p.drawLine(P(0, -8.5), P(0, 8.5))
        p.setPen(pen)
        p.drawArc(QtCore.QRectF(-8, -4.5, 16, 9), 150 * 16, 190 * 16)       # the near half of a ring around the axis
        p.setBrush(pen.color())
        p.drawPolygon([P(8.6, -3.6), P(9.0, 2.0), P(4.4, 0.0)])
    p.end()
    return QtGui.QIcon(pm)


class _Column(_Widget):
    """The buttons of ``STEER`` under each other. In a low pane they get lower, icons included, so that the pane
    can be as low as its picture allows."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(38)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Ignored)
        self.box = QtWidgets.QVBoxLayout(self)
        self.box.setContentsMargins(3, 0, 3, 0)
        self.box.setSizeConstraint(QtWidgets.QLayout.SizeConstraint.SetNoConstraint)
        self.buttons = {}
        for key, name, tip in STEER:
            b = self.buttons[key] = QtWidgets.QPushButton(name if key == "fit" else "")
            if key != "fit":
                b.setIcon(_steer_icon(key))
                b.setAutoRepeat(True)
                b.setAutoRepeatDelay(400)
                b.setAutoRepeatInterval(120)
            b.setStyleSheet("padding: 0px;")
            b.setFixedWidth(32)
            b.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)    # a click leaves the field that is being typed in alone
            b.setToolTip(f"{name}. {tip}." if tip else name)
            b.setAccessibleName(name)
            if key == "left":
                self.gap = QtWidgets.QSpacerItem(1, 8)
                self.box.addItem(self.gap)
            self.box.addWidget(b)
        self.box.addStretch(1)

    def resizeEvent(self, event):                               # noqa: N802
        n, high = len(self.buttons), self.height()
        space = 2 if high >= 28 * n + 2 * n + 8 else 1
        k = max(14, min(28, (high - space * (n + 1) - 4 * space) // n))
        self.box.setSpacing(space)
        self.gap.changeSize(1, 4 * space)
        for b in self.buttons.values():
            b.setFixedHeight(k)
            b.setIconSize(QtCore.QSize(min(20, k - 4), min(20, k - 4)))
        self.box.invalidate()
        super().resizeEvent(event)


class _View(_Widget):
    """A small toolbar over a 3D picture, and buttons beside it that turn and zoom. Where the 3D view cannot be
    used it is a line of text saying why, and every call does nothing, so the window never falls over because of it."""

    def __init__(self, parent=None):
        super().__init__(parent)
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self.bar = QtWidgets.QHBoxLayout()
        self.bar.setContentsMargins(6, 4, 6, 4)
        self.bar.setSpacing(6)
        box.addLayout(self.bar)
        self.info = QtWidgets.QLabel(why_not())
        self.info.setProperty("role", "hint")
        self.info.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        self.plotter = self.scene = None
        if why_not():
            self.info.setWordWrap(True)
            self.info.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            box.addWidget(self.info, 1)
            return
        from pyvistaqt import QtInteractor
        self.plotter = QtInteractor(self, auto_update=False)
        self.plotter.setMinimumSize(160, 120)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(0)
        row.addWidget(self.plotter, 1)
        row.addWidget(self._steering())
        box.addLayout(row, 1)
        self.scene = self._scene()
        self.plotter.installEventFilter(self)
        self.sides = QtWidgets.QPushButton("Look from")
        self.sides.setToolTip("Look at the shape from one of the standard sides")
        menu = QtWidgets.QMenu(self.sides)
        for key, text in (("iso", "A corner"), ("+x", "+x"), ("-x", "-x"), ("+y", "+y"), ("-y", "-y"),
                          ("+z", "+z, the top"), ("-z", "-z, the bottom")):
            menu.addAction(text, lambda key=key: self.look(key))
        self.sides.setMenu(menu)
        self.perspective = QtWidgets.QCheckBox("Perspective")
        self.perspective.setToolTip("Far parts look smaller. Untick for a parallel view that keeps sizes.")
        self.perspective.setChecked(True)
        self.perspective.toggled.connect(lambda on: self.scene and self.scene.perspective(on))
        for w in (self.sides, *self._tools(), self.perspective):
            self.bar.addWidget(w)
        self.bar.addWidget(self.info, 1)
        QtWidgets.QApplication.instance().aboutToQuit.connect(self.shutdown)

    def _tools(self):
        return ()

    def _steering(self):
        """The column of buttons beside the picture. They repeat while they are held down."""
        press = {"in": lambda s: s.zoom(ZOOM), "out": lambda s: s.zoom(1 / ZOOM), "fit": lambda s: s.fit(),
                 "left": lambda s: s.turn(left=TURN), "right": lambda s: s.turn(left=-TURN),
                 "up": lambda s: s.turn(up=TURN), "down": lambda s: s.turn(up=-TURN)}
        column = _Column(self)
        self.buttons = column.buttons
        for key, b in self.buttons.items():
            b.clicked.connect(lambda _=False, key=key: self.scene and press[key](self.scene))
        return column

    def eventFilter(self, obj, event):                          # noqa: N802
        """Keys never reach the picture: VTK has its own (q and e end the application, 3 turns on stereo)
        and none of them belong in this window. The mouse is passed on and also offered to ``_mouse``."""
        if obj is self.plotter and self.scene is not None:
            kind = event.type()
            if kind in (QtCore.QEvent.Type.KeyPress, QtCore.QEvent.Type.KeyRelease):
                return True
            E = QtCore.QEvent.Type
            if kind in (E.MouseMove, E.MouseButtonPress, E.MouseButtonRelease):
                ratio, at = self.plotter.devicePixelRatioF(), event.position()
                self._mouse(kind, event, (at.x() * ratio, (self.plotter.height() - 1 - at.y()) * ratio))
            elif kind == E.Leave:
                self._left()
        return super().eventFilter(obj, event)

    def _mouse(self, kind, event, at):
        """A mouse event over the picture, with its place in pixels from the lower left corner."""

    def _left(self):
        """The pointer has left the picture."""

    def look(self, view=None):
        """Turn to a named view: iso, +x, -x, +y, -y, +z or -z."""
        if self.scene:
            self.scene.look(view)

    def _say(self, text, problem=False):
        self.info.setProperty("role", "problem" if problem else "hint")
        self.info.style().unpolish(self.info)
        self.info.style().polish(self.info)
        self.info.setText(text)
        self.info.setToolTip(text)

    def _follow_scene(self):
        """A flat shape is shown without perspective, and it has no other sides to turn to. The tools follow."""
        for w in (self.sides, *(self.buttons[k] for k in ("left", "right", "up", "down"))):
            if self.scene.flat:
                w.setDown(False)                                # a button that is held while it goes would never let go
            w.setVisible(not self.scene.flat)
        self.perspective.blockSignals(True)
        self.perspective.setChecked(not self.scene.p.camera.parallel_projection)
        self.perspective.blockSignals(False)

    def frame(self):
        """The picture as an array, or None where there is no 3D view."""
        return self.scene.frame() if self.scene else None

    def shutdown(self):
        """Let go of the 3D window. The owner calls this before the application ends."""
        plotter, self.plotter, self.scene = self.plotter, None, None
        if plotter is not None:
            plotter.close()

    def closeEvent(self, event):                                # noqa: N802
        self.shutdown()
        super().closeEvent(event)


class ShapeView(_View):
    """The shape of a model with its named faces. Hovering names the boundary under the pointer, a click emits
    ``picked`` and ``highlight`` lights up the boundaries or domains of the selected tree node."""
    picked = _signal(str, str)          # "boundary" or "domain", name
    built = _signal()                   # the shape of the last set_model is on screen
    failed = _signal(str)               # it could not be meshed: one sentence saying why

    def __init__(self, parent=None):
        self.model, self._job, self._worker, self._down, self._size, self._at = None, 0, None, None, None, (0, 0)
        super().__init__(parent)
        if self.scene is None:
            return
        self._hover = QtCore.QTimer(self)
        self._hover.setSingleShot(True)
        self._hover.setInterval(40)
        self._hover.timeout.connect(self._point)

    def _mouse(self, kind, event, at):
        left = event.button() == QtCore.Qt.MouseButton.LeftButton
        if kind == QtCore.QEvent.Type.MouseMove:
            self._at = at
            self._hover.start()
        elif kind == QtCore.QEvent.Type.MouseButtonPress and left:
            self._down = at
        elif left:                      # a drag turns the shape, only a click on the spot picks
            down, self._down = self._down, None
            still = down is not None and max(abs(at[0] - down[0]), abs(at[1] - down[1])) <= 3
            hit = self.scene.name_at(*at) if self.scene.parts and still else None
            if hit:
                self.picked.emit(*hit)

    def _left(self):
        self._hover.stop()
        if self.scene.parts and not self.busy():
            self._say(self.scene.parts["summary"])

    def _scene(self):
        return ShapeScene(self.plotter)

    def _tools(self):
        self.edges, self.labels, self.revolve = (QtWidgets.QCheckBox(t) for t in ("Mesh", "Names", "Revolve"))
        self.edges.setToolTip("Show the edges of the mesh")
        self.labels.setToolTip("Write every boundary name on its face")
        self.revolve.setToolTip("Sweep the section around its axis to see the real body")
        self.revolve.hide()
        self.edges.toggled.connect(lambda on: self.scene and self.scene.show_edges(on))
        self.labels.toggled.connect(lambda on: self.scene and self.scene.show_names(on))
        self.revolve.toggled.connect(lambda on: self.set_model(self.model))
        return self.edges, self.labels, self.revolve

    def set_model(self, model):
        """Show a model's shape, or nothing for None. Meshing runs in a thread: the picture follows when it
        is done, and a model set in the meantime wins."""
        self.model, self._job = model, self._job + 1
        if self.scene is None:
            return
        self.revolve.setVisible(bool(model is not None and model.axisymmetric))
        if model is None:
            self.scene.clear()
            self._size = None
            return self._say("")
        self._say("Meshing...")
        if self._worker is None:
            self._start()

    def _start(self):
        revolve = 270 if self.model.axisymmetric and self.revolve.isChecked() else None
        self._worker = _Mesher(self._job, self.model, revolve)
        self._worker.done.connect(self._meshed)
        self._worker.start()

    def _meshed(self, job, parts, error):
        self._worker.wait()
        self._worker = None
        if self.scene is None or self.model is None:
            return
        if job != self._job:            # the model changed while this one was meshing: mesh the newer one
            return self._start()
        if error:
            self.scene.clear(error)
            self._size = None
            self._say(error, problem=True)
            return self.failed.emit(error)
        size = (parts["solid"], tuple(np.round(parts["faces"].bounds, 6)))
        self.scene.build(parts, keep_camera=size == self._size)
        self._size = size
        self._follow_scene()
        self._say(parts["summary"])
        self.built.emit()

    def busy(self):
        """True while a mesh is being made."""
        return self._worker is not None

    def highlight(self, kind, names_):
        """Light up boundaries (kind "boundary") or domains (kind "domain") by name. An empty list clears."""
        if self.scene:
            self.scene.highlight(kind, names_)

    def _point(self):
        """Name what is under the pointer, in the info line and beside the pointer."""
        pressed = QtWidgets.QApplication.mouseButtons() != QtCore.Qt.MouseButton.NoButton
        if self.scene is None or not self.scene.parts or pressed:
            return
        hit = self.scene.name_at(*self._at)
        self._say(f"{hit[0].capitalize()} {hit[1]}" if hit else self.scene.parts["summary"])
        if hit and self.plotter.underMouse():
            QtWidgets.QToolTip.showText(QtGui.QCursor.pos(), hit[1], self.plotter)
        else:
            QtWidgets.QToolTip.hideText()

    def shutdown(self):
        self._job += 1
        if self._worker is not None:
            self._worker.done.disconnect(self._meshed)
            self._worker.wait()
            self._worker = None
        super().shutdown()


class FieldView(_View):
    """A result in 3D. ``set_view`` takes the same plot description as ``plots.make``: ``expr``, ``kind`` (surface
    or slice), ``normal``, ``position``, ``levels`` (isosurfaces with kind surface), ``cmap``, ``vmin``, ``vmax``,
    ``deform``, ``title``. Dragging the slice plane emits ``view_changed`` with the new ``position`` in metres.
    Ask ``can_show(result, spec)`` first: other kinds stay with Matplotlib."""
    view_changed = _signal(dict)        # the keys of the view that the user changed in the picture

    def _scene(self):
        return FieldScene(self.plotter, handle=True, moved=self.view_changed.emit)

    def _update(self, call, value):
        if self.scene:
            flat = self.scene.flat
            call(value)
            if flat != self.scene.flat:
                self._follow_scene()
            hint = "Drag the plane to move the slice" if self.scene._widget is not None else ""
            self._say(self.scene.message or hint, problem=bool(self.scene.message))

    def set_result(self, result):
        """Show another result, or nothing for None. The view and the time stay as they are."""
        self._update(lambda r: self.scene.set_result(r), result)

    def set_view(self, spec):
        self._update(lambda s: self.scene.set_view(s), spec)

    def set_time(self, index):
        """Go to a stored time. Only the values change: the camera stays where it is."""
        self._update(lambda i: self.scene.set_time(i), index)
