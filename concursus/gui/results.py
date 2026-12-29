"""The Results workspace: the campaign of kept runs, a list of views, one to four panes of pictures with
one time bar, and the numbers.

A view is one plot description, the same dict the model file keeps under ``plots`` and ``concursus plot``
accepts. Everything drawn here goes through ``plots.make``, so a picture in a pane and its CLI twin agree."""
from __future__ import annotations

import copy
import csv
import json
import re
from collections import OrderedDict
from datetime import datetime
from functools import partial
from pathlib import Path

import numpy as np
from matplotlib.backend_bases import NavigationToolbar2
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from PySide6 import QtCore, QtGui, QtWidgets

from .. import campaign, plots
from ..expr import ExprError
from ..physics.base import Param
from . import style
from .runner import quote

Qt = QtCore.Qt
KIND_LABELS = {"field": "Heat map", "slice": "Slice through 3D", "surface": "Surface of 3D",
               "profile": "Line graph along a cut", "point": "Value at a point over time",
               "history": "Outputs over time", "geometry": "Shape", "sweep_map": "Sweep map"}
KINDS_FOR_DIM = {1: ("profile", "point", "history", "geometry"), 2: ("field", "profile", "point", "history", "geometry"),
                 3: ("slice", "surface", "profile", "point", "history", "geometry")}
COLOURED = ("field", "slice", "surface")        # kinds with a colour scale; they follow the time bar
RANGES = (("all", "All times"), ("time", "This time"), ("custom", "Custom"))
LAYOUTS = (("1", "One pane"), ("2h", "Two panes side by side"), ("2v", "Two panes stacked"), ("4", "Four panes"))
CELLS = {"1": [(0, 0)], "2h": [(0, 0), (0, 1)], "2v": [(0, 0), (1, 0)], "4": [(0, 0), (0, 1), (1, 0), (1, 1)]}
STATUS_MARK = {"done": "ok", "stopped": "warning", "failed": "error", "running": "running"}
# keys left out of the form: the workspace sets them itself, or they only matter when a run saves its pictures
HANDLED = ("kind", "vmin", "vmax", "time", "show", "animate", "file")
ROLE_ID, ROLE_LABEL, MEMORY = Qt.ItemDataRole.UserRole, Qt.ItemDataRole.UserRole + 1, -1


def _fmt_time(t):
    return "0 s" if t == 0 else plots._fmt_time(t)


# ---- views as plain data, and their pictures (no Qt here)

class View:
    """One entry of the views list: the plot description, its tick, and whether the model file keeps it."""

    count = 0

    def __init__(self, spec, show=True, kept=False):
        self.spec, self.show, self.kept = dict(spec), bool(show), kept
        View.count += 1
        self.serial = View.count        # what a row of the list carries, so that a drag cannot lose the view
        self.range = "custom" if "vmin" in spec or "vmax" in spec else "all"
        self.follow = False             # a line graph that shows only the time on the time bar
        self.default = False            # offered by the window, not yet touched


def view_kind(spec, dim=None):
    kind = spec.get("kind", "auto")
    return {1: "profile", 2: "field", 3: "surface"}.get(dim, "field") if kind == "auto" else kind


def view_label(spec, dim=None):
    if spec.get("title"):
        return str(spec["title"])
    kind = view_kind(spec, dim)
    label = KIND_LABELS.get(kind, kind)
    if kind == "history" and spec.get("names"):
        return f"{label}: {', '.join(map(str, spec['names']))}"
    if kind == "sweep_map":
        return f"{label}: {spec['output']}" if spec.get("output") else label
    return f"{spec['expr']}, {label[0].lower()}{label[1:]}" if spec.get("expr") is not None else label


def default_views(result):
    """What to show when the model file lists no plots: one view per field, and the outputs over time."""
    specs = [{"expr": f} for f in result.model.shown_fields()[:6]]
    if len(result.history["t"]) > 1 and len(result.history) > 1:
        specs.append({"kind": "history"})
    views = [View(s, show=(i == 0 or s.get("kind") == "history")) for i, s in enumerate(specs)]
    for v in views:
        v.default = True
    return views


def new_spec(kind, result, runs=()):
    """A starting description for a view added by hand."""
    m = result.model if result else None
    first = next(iter(m.fields), None) if m else None
    if kind == "sweep_map":
        swept = [r for r in runs if r.sweep]
        names = list(dict.fromkeys(k for r in swept for k in r.values))
        outs = list(dict.fromkeys(k for r in swept for k in r.outputs))
        spec = {"kind": kind, "sweep": swept[-1].sweep if swept else "", "output": outs[0] if outs else "",
                "x": names[0] if names else ""}
        return {**spec, "y": names[1]} if len(names) > 1 else spec
    if kind in ("history", "geometry"):
        return {"kind": kind}
    spec = {"expr": first, "kind": kind}
    if kind == "slice":
        spec["normal"] = "z"
    if kind == "point" and m:
        lo, hi = (np.array(b[: m.dim]) * m.geometry.unit for b in m.geometry.bbox)
        spec["at"] = [float(f"{v:.4g}") for v in (lo + hi) / 2]
    return spec


def _local_params(kind):
    """The keys plots.make accepts, for the form, while concursus.schema is not there."""
    P = Param
    expr = P("expr", "Quantity", "", help="A field, a derived quantity or an expression of them")
    title = P("title", "Title", "", kind="text", optional=True, help="Leave empty for the usual title")
    levels = P("levels", "Contour lines", 0, kind="int", optional=True, help="How many lines to draw on top. 0 for none")
    deform = P("deform", "Deformed by", "", kind="vector", optional=True,
               help="Displacement names and a scale, for example ux, uy, 50")
    table = {
        "field": [expr, levels,
                  P("arrows", "Arrows", "", kind="vector", optional=True, help="Two quantities, for example u, v"),
                  P("streamlines", "Streamlines", "", kind="vector", optional=True,
                    help="Two quantities, for example u, v"),
                  deform, P("mesh", "Show the mesh", False, kind="flag", optional=True),
                  P("mirror", "Show both halves", True, kind="flag", optional=True, help="For a model around an axis"),
                  P("cmap", "Colours", "", kind="choice", optional=True,
                    choices=("", "viridis", "inferno", "plasma", "magma", "cividis", "coolwarm", "turbo", "Greys")),
                  P("region", "Only in", "", kind="name", optional=True, help="A domain name. Empty for the whole model"),
                  title],
        "slice": [expr, P("normal", "Cut across", "z", kind="choice", choices=("x", "y", "z")),
                  P("position", "Position", "", unit="m", optional=True, help="Where the cut is. Empty for the middle"),
                  levels, title],
        "surface": [expr, deform, title],
        "profile": [expr,
                    P("start", "From", "", unit="m", kind="vector", optional=True, help="Empty for one corner of the model"),
                    P("end", "To", "", unit="m", kind="vector", optional=True, help="Empty for the opposite corner"),
                    P("times", "Stored times", "", kind="vector", optional=True,
                      help="Numbers of the stored times to draw, from 0. Empty for a spread of them"), title],
        "point": [expr, P("at", "At", "", unit="m", kind="vector", help="The coordinates of the point"), title],
        "history": [P("names", "Outputs", "", kind="names", optional=True, help="Empty for every named output"),
                    P("normalise", "Scale each to 1", False, kind="flag", optional=True), title],
        "geometry": [title],
    }
    return table.get(kind, [expr, title])


def _sweep_params(runs):
    swept = [r for r in runs if r.sweep]
    sweeps = tuple(dict.fromkeys(r.sweep for r in swept))
    names = tuple(dict.fromkeys(k for r in swept for k in r.values))
    outs = tuple(dict.fromkeys(k for r in swept for k in r.outputs))
    return [Param("sweep", "Sweep", "", kind="choice", choices=sweeps),
            Param("output", "Output", "", kind="choice", choices=outs),
            Param("x", "Along", "", kind="choice", choices=names, help="The swept name on the horizontal axis"),
            Param("y", "And across", "", kind="choice", choices=("",) + names, optional=True,
                  help="A second swept name gives a coloured grid"),
            Param("title", "Title", "", kind="text", optional=True)]


def view_params(kind, runs=()):
    """The settings of one kind of view: from concursus.schema when it is there, else the local table."""
    if kind == "sweep_map":
        return _sweep_params(runs)
    try:
        from ..schema import plot_params
        params = list(plot_params(kind))
    except Exception:                                           # noqa: BLE001
        params = _local_params(kind)
    return [p for p in params if p.name not in HANDLED and (p.name != "expr" or kind != "geometry")]


def cli_twin(spec, folder=None, model_file="model.yaml", index=None):
    """The command line that draws the same picture."""
    if spec.get("kind") == "sweep_map":
        return f"concursus runs {quote(str(model_file))} --table"
    parts = ["concursus", "plot", quote(str(folder)) if folder else "<run folder>"]
    if spec.get("expr") is not None:
        parts += ["--expr", quote(str(spec["expr"]))]
    if spec.get("kind", "auto") != "auto":
        parts += ["--kind", str(spec["kind"])]
    if index is not None:
        parts += ["--time", str(index)]
    for k, v in spec.items():
        if k in ("expr", "kind", "time", "show", "animate") or v is None:
            continue
        text = str(v).lower() if isinstance(v, bool) else str(v)
        if isinstance(v, (list, tuple)):
            text = "+".join(map(str, v))
        parts += ["--option", quote(f"{k}={text}")]
    return " ".join(parts)


def range_at(result, expr, region=None, index=-1):
    """Smallest and largest value of a quantity at one stored time."""
    if result.times:
        result.at(index)
    if hasattr(result, "span"):
        return result.span(expr, region)
    v = result.system.sample([expr], region, n=3 if result.model.dim < 3 else 2)[2][expr]
    return float(np.nanmin(v)), float(np.nanmax(v))


def field_range(result, expr, region=None):
    """Smallest and largest value of a quantity over every stored time."""
    if hasattr(plots, "field_range"):
        return plots.field_range(result, expr, region)
    found = [range_at(result, expr, region, i) for i in range(len(result.times))] or [range_at(result, expr, region)]
    return float(np.nanmin([f[0] for f in found])), float(np.nanmax([f[1] for f in found]))


def figure(result, spec, limits=None):
    """One view as a matplotlib figure, drawn by plots.make. ``limits`` are the colour limits the window
    worked out, for example over all times or over two runs that are compared."""
    spec = {k: v for k, v in spec.items() if v is not None}
    lo, hi = limits or (None, None)
    if view_kind(spec, result.model.dim) in COLOURED:
        spec.update({k: v for k, v in (("vmin", lo), ("vmax", hi)) if v is not None})
    return plots.make(result, spec)


def _axis(values):
    """Swept values as numbers for an axis, and how each distinct one is written: (numbers, {number: text}).
    Words that are not numbers are placed in the order they come."""
    from ..expr import numeric
    try:
        nums = [float(v) if isinstance(v, (int, float)) else float(numeric(str(v), {})) for v in values]
    except Exception:                                           # noqa: BLE001
        seen = list(dict.fromkeys(map(str, values)))
        return np.array([seen.index(str(v)) for v in values], float), {float(i): t for i, t in enumerate(seen)}
    return np.array(nums), {n: v if isinstance(v, str) else f"{n:.4g}" for n, v in zip(nums, values)}


def sweep_figure(runs, spec):
    """A named output against one swept name as a line graph, or against two as a coloured grid."""
    _, plt = plots._plt()
    out, x, y, name = spec.get("output"), spec.get("x"), spec.get("y"), spec.get("sweep")
    if not out or not x:
        raise ExprError("pick an output and a swept name for the sweep map")
    rows = [r for r in runs if r.sweep and (not name or r.sweep == name) and out in r.outputs and x in r.values
            and (not y or y in r.values)]
    if not rows:
        raise ExprError(f"no kept run of a sweep has the output '{out}' with a value of '{x}'")
    xs, xt = _axis([r.values[x] for r in rows])
    v = np.array([r.outputs[out] if isinstance(r.outputs[out], (int, float)) else np.nan for r in rows], float)
    fig = plt.figure(figsize=(6.4, 4.2))
    ax = fig.add_subplot(111)
    if not y or y == x:
        order = np.argsort(xs, kind="stable")
        ax.plot(xs[order], v[order], marker="o")
        if any(not isinstance(r.values[x], (int, float)) for r in rows) and len(xt) <= 12:
            ax.set_xticks(list(xt), list(xt.values()))
        ax.set_ylabel(out)
        ax.grid(alpha=0.3)
    else:
        ys, yt = _axis([r.values[y] for r in rows])
        ux, uy = np.unique(xs), np.unique(ys)
        Z = np.full((len(uy), len(ux)), np.nan)
        Z[np.searchsorted(uy, ys), np.searchsorted(ux, xs)] = v
        im = ax.pcolormesh(np.arange(len(ux)), np.arange(len(uy)), np.ma.masked_invalid(Z), shading="nearest")
        ax.set_xticks(range(len(ux)), [xt[u] for u in ux])
        ax.set_yticks(range(len(uy)), [yt[u] for u in uy])
        if Z.size <= 48:
            for (j, i), z in np.ndenumerate(Z):
                if np.isfinite(z):
                    ax.text(i, j, f"{z:.4g}", ha="center", va="center", fontsize=8,
                            bbox=dict(fc="w", ec="none", alpha=0.6, pad=1))
        ax.set_ylabel(y)
        fig.colorbar(im, ax=ax, label=out)
    ax.set_xlabel(x)
    ax.set_title(spec.get("title") or (f"{out}, sweep {name}" if name else out), fontsize=10)
    return fig


def outputs_over_time(result):
    """{name: one value per stored time}. Taken from the history of every step when there is one."""
    names = [o["name"] for o in result.output_specs()]
    h, n = result.history, len(result.times)
    if not names:
        return {}
    if n > 1 and len(h["t"]) > 1 and all(k in h for k in names):
        t = np.array(h["t"])
        rows = [int(np.argmin(np.abs(t - s))) for s in result.times]
        return {k: [h[k][i] for i in rows] for k in names}
    out = {k: [] for k in names}
    for i in range(max(n, 1)):
        if n:
            result.at(i)
        for k, v in result.outputs().items():
            out[k].append(v)
    return out


def _plain(v):
    """A copy made of plain dicts, lists and numbers, whatever YAML classes the value came in."""
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    for t in (bool, int, float, str):
        if isinstance(v, t):
            return t(v)
    return v if v is None else v.item() if hasattr(v, "item") else str(v)


def _number(text):
    """A number when the text is one, so that the file gets 0.01 and not "0.01"."""
    if isinstance(text, list):
        while text and text[-1] in ("", None):      # a vector with its last fields left empty
            text = text[:-1]
        return [_number(x) for x in text]
    for cast in (int, float):
        try:
            return cast(text) if isinstance(text, str) else text
        except ValueError:
            pass
    return text


class _Stepping:
    """A result that lets the window breathe during a long export: every change of time first handles
    what the window has waiting."""

    def __init__(self, result, tick):
        self._result, self._tick = result, tick

    def __getattr__(self, name):
        return getattr(self._result, name)

    def at(self, i):
        self._tick(i)
        self._result.at(i)
        return self


# ---- small widgets

class StandInForm(QtWidgets.QWidget):
    """A plain form over a list of Param with the face of gui.forms.ParamForm, used when that cannot be had."""
    edited = QtCore.Signal(str, object)

    def __init__(self, params, values, parent=None, names=None, domains=None, boundaries=None, dim=None, options=None):
        super().__init__(parent)
        self.params, self.values, self.options = {p.name: p for p in params}, {}, dict(options or {})
        self.names, self.places = names or [], list(domains or []) + list(boundaries or [])
        self.editors, self.notes = {}, {}
        form = QtWidgets.QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        for p in params:
            cell = QtWidgets.QWidget()
            box = QtWidgets.QVBoxLayout(cell)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(2)
            w = self.editors[p.name] = self._editor(p)
            note = self.notes[p.name] = QtWidgets.QLabel()
            note.setProperty("role", "problem")
            note.setWordWrap(True)
            note.hide()
            box.addWidget(w)
            box.addWidget(note)
            label = QtWidgets.QLabel(f"{p.label} ({p.unit})" if p.unit else p.label)
            for x in (label, w):
                x.setToolTip(p.help)
            form.addRow(label, cell)
        self.set_values(values)

    def _editor(self, p):
        if p.kind == "flag":
            w = QtWidgets.QCheckBox()
            w.clicked.connect(lambda on, p=p: self._emit(p.name, None if on == bool(p.default) else on))
            return w
        options = (list(p.choices) if p.kind == "choice" else self.options.get(p.name, self.places) if p.kind == "name"
                   else self.names if p.name == "expr" else None)
        if options is not None:
            w = QtWidgets.QComboBox()
            w.setMinimumContentsLength(8)
            w.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            if p.kind == "choice":
                for c in ([""] if p.optional and "" not in options else []) + options:
                    w.addItem(str(c) or "(not set)", c)
                w.activated.connect(lambda i, p=p, w=w: self._emit(p.name, w.itemData(i) or None))
            else:
                w.setEditable(True)
                w.addItems([str(o) for o in options])
                w.setFont(style.mono_font())
                w.activated.connect(lambda i, p=p, w=w: self._emit(p.name, self._parse(p, w.currentText())))
                w.lineEdit().editingFinished.connect(lambda p=p, w=w: self._emit(p.name, self._parse(p, w.currentText())))
            return w
        w = QtWidgets.QLineEdit()
        if p.kind != "text":
            w.setFont(style.mono_font())
        w.editingFinished.connect(lambda p=p, w=w: self._emit(p.name, self._parse(p, w.text())))
        return w

    def _parse(self, p, text):
        text = text.strip()
        if not text:
            return None
        if p.kind in ("vector", "names"):
            return [_number(x.strip()) for x in text.split(",") if x.strip()]
        if p.kind == "int":
            try:
                return int(float(text))
            except ValueError:
                self.set_problem(p.name, "This needs a whole number.")
                return self.values.get(p.name)
        return text if p.kind in ("text", "name") else _number(text)

    def _emit(self, key, value):
        if value == self.values.get(key):
            return
        self.set_problem(key, None)
        if value is None:
            self.values.pop(key, None)
        else:
            self.values[key] = value
        self.edited.emit(key, value)

    def set_values(self, values):
        self.values = dict(values or {})
        for name, w in self.editors.items():
            p, v = self.params[name], self.values.get(name)
            block = QtCore.QSignalBlocker(w)
            if isinstance(w, QtWidgets.QCheckBox):
                w.setChecked(bool(p.default if v is None else v))
            elif isinstance(w, QtWidgets.QComboBox) and not w.isEditable():
                w.setCurrentIndex(max(w.findData(v if v is not None else (p.default if not p.optional else "")), 0))
            else:
                text = "" if v is None else ", ".join(map(str, v)) if isinstance(v, (list, tuple)) else str(v)
                w.setEditText(text) if isinstance(w, QtWidgets.QComboBox) else w.setText(text)
            del block

    def set_problem(self, key, message):
        if key in self.notes:
            self.notes[key].setText(message or "")
            self.notes[key].setVisible(bool(message))


def form_class():
    try:
        from .forms import ParamForm
        return ParamForm
    except Exception:                                           # noqa: BLE001
        return StandInForm


def _view3d():
    """The 3D viewer module when it can be used here, else None."""
    try:
        from . import view3d
        return view3d if view3d.available() else None
    except Exception:                                           # noqa: BLE001
        return None


def free_closed_figures():
    """Delete the hidden windows that pyplot made for figures which are closed by now. Closing a figure
    does not remove its window under PySide, and the window keeps the whole figure in memory."""
    from matplotlib._pylab_helpers import Gcf
    alive = {id(getattr(m, "window", None)) for m in Gcf.get_all_fig_managers()}
    for w in QtWidgets.QApplication.topLevelWidgets():
        if type(w).__module__.startswith("matplotlib.") and id(w) not in alive and not w.isVisible():
            w.deleteLater()


def _take_over(fig, dpi):
    """Make a figure from plots.make ready for a canvas of the window. pyplot keeps a hidden window of its
    own for every figure it makes. The figure is closed there, so nothing of it stays once the pane lets go
    of it, and it gets the text size of the screen."""
    import matplotlib.pyplot as plt
    plt.close(fig)
    if hasattr(fig, "_axobservers"):                            # the closed window must not hear from the figure again
        fig._axobservers = type(fig._axobservers)()
    if hasattr(fig, "_original_dpi"):                           # what a screen of higher density scales up from
        fig._original_dpi = dpi
    fig.set_dpi(dpi)
    try:
        fig.set_layout_engine("tight")
    except Exception:                                           # noqa: BLE001
        pass
    return fig


def _hand_over(canvas, fig):
    """Put another figure into a canvas that is on screen, and draw it before anything can be painted. The old
    picture stays in sight until the new one is ready, so playing a run does not flicker."""
    canvas.drawRectangle(None)                                  # a zoom box that was being dragged belongs to the old one
    ratio = canvas.device_pixel_ratio
    fig.set_canvas(canvas)
    fig.set_dpi(fig.dpi * ratio)
    fig.set_size_inches(canvas.width() * ratio / fig.dpi, canvas.height() * ratio / fig.dpi, forward=False)
    canvas.figure = fig
    canvas.draw()


class _Nav(NavigationToolbar2):
    """Zoom and pan of matplotlib without its toolbar. The pane has three small buttons instead."""

    def draw_rubberband(self, event, x0, y0, x1, y1):
        h = self.canvas.figure.bbox.height
        self.canvas.drawRectangle([int(v) for v in (x0, h - y0, x1 - x0, y0 - y1)])

    def remove_rubberband(self):
        self.canvas.drawRectangle(None)


def _limits(ax):
    if getattr(ax, "name", "") == "3d":
        return ("3d", ax.elev, ax.azim)
    return (tuple(ax.get_xlim()), tuple(ax.get_ylim()))


class Pane(QtWidgets.QFrame):
    """One place for a picture: a thin head with the view's name and the zoom tools, then one canvas, or
    two side by side when a second run is compared."""
    hover = QtCore.Signal(object, int, float, float)     # pane, which canvas, x and y under the cursor

    def __init__(self, parent=None):
        super().__init__(parent)
        self.view, self.key, self.results, self.canvases, self.navs = None, None, [], [], []
        self._home, self._mode, self.widget3d = [], "", None
        self.shown3d, self.tries3d = [None, None, None], 0
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        head = QtWidgets.QHBoxLayout()
        head.setContentsMargins(6, 2, 2, 0)
        self.title = QtWidgets.QLabel()
        self.title.setProperty("role", "section")
        self.title.setMinimumWidth(20)
        self.title.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        head.addWidget(self.title, 1)
        self.tools = []
        for text, tip, slot, check in (("Zoom", "Drag a box to look closer", lambda: self.set_mode("zoom"), True),
                                       ("Pan", "Drag the picture", lambda: self.set_mode("pan"), True),
                                       ("Home", "Back to the whole picture", self.home, False)):
            b = QtWidgets.QPushButton(text)
            b.setProperty("role", "quiet")
            b.setCheckable(check)
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(slot)
            head.addWidget(b)
            self.tools.append(b)
        box.addLayout(head)
        self.body = QtWidgets.QWidget()
        box.addWidget(self.body, 1)
        self.show_message("")

    def _swap(self, body):
        old = self.body
        if self.widget3d is not None and self.widget3d.parent() is old:
            self.widget3d.setParent(None)
        self.layout().replaceWidget(old, body)
        body.show()                     # now, or the pane is seen without it until the event loop gets to it
        self.body = body
        old.hide()
        old.deleteLater()               # the replaced canvases go, and their figures with them
        free_closed_figures()
        self.canvases, self.navs, self.captions = [], [], []
        for b in self.tools:
            b.setVisible(False)

    def show_message(self, text):
        body = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(body)
        label = QtWidgets.QLabel(text)
        label.setProperty("role", "hint")
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(label)
        self.message = label
        self._swap(body)
        self._home = []

    def show_widget(self, widget):
        """Show another widget in place of the canvases: the 3D viewer."""
        body = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(body)
        box.setContentsMargins(0, 0, 0, 0)
        self._swap(body)
        box.addWidget(widget)
        widget.show()
        self.widget3d, self._home = widget, []

    def show_figures(self, figs, captions=(), keep_zoom=False, dpi=100):
        """Put one figure, or two side by side, in place of what was shown. With ``keep_zoom`` a part the
        user zoomed into stays in sight when the picture is drawn again for another time. ``dpi`` sets the
        size of the text on screen, whatever the matplotlib settings of this computer say."""
        was = [_limits(c.figure.axes[0]) if c.figure.axes else None for c in self.canvases]
        zoomed = [w if keep_zoom and k < len(self._home) and w != self._home[k] else None for k, w in enumerate(was)]
        captions, home, mode = list(captions) if any(captions) else [], [], self._mode
        self.set_mode("")                   # the old zoom tools let go of the canvases
        for k, fig in enumerate(figs):
            _take_over(fig, dpi)
            ax = fig.axes[0] if fig.axes else None
            home.append(_limits(ax) if ax else None)
            z = zoomed[k] if k < len(zoomed) else None
            if z and ax is not None and (z[0] == "3d") == (home[-1][0] == "3d"):
                ax.view_init(z[1], z[2]) if z[0] == "3d" else (ax.set_xlim(z[0]), ax.set_ylim(z[1]))
        flat = any(h and h[0] != "3d" for h in home)
        if len(figs) == len(self.canvases) and len(captions) == len(self.captions):
            for canvas, fig in zip(self.canvases, figs):
                _hand_over(canvas, fig)
            for label, text in zip(self.captions, captions):
                label.setText(text)
            free_closed_figures()
        else:
            self._lay_out(figs, captions, flat)
        for k, canvas in enumerate(self.canvases):
            canvas.mpl_connect("motion_notify_event", partial(self._moved, k))
        self.navs, self._home = [_Nav(c) for c in self.canvases], home
        for b in self.tools:
            b.setVisible(flat)
        self.set_mode(mode if flat else "")

    def _lay_out(self, figs, captions, flat):
        """New canvases for these figures, each with its caption above it, in place of what the pane held. Each
        picture is drawn once: everything that has a say in its size comes first, the zoom tools of a ``flat``
        picture too."""
        body = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(body)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        canvases, labels = [], []
        for k, fig in enumerate(figs):
            canvas = FigureCanvasQTAgg(fig)
            canvas.setMinimumSize(60, 40)
            canvas.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
            col = QtWidgets.QVBoxLayout()
            col.setSpacing(0)
            if k < len(captions):
                cap = QtWidgets.QLabel(captions[k])
                cap.setProperty("role", "hint")
                cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
                col.addWidget(cap)
                labels.append(cap)
            col.addWidget(canvas, 1)
            row.addLayout(col, 1)
            canvases.append(canvas)
        self._swap(body)
        self.canvases, self.captions = canvases, labels
        for b in self.tools:
            b.setVisible(flat)
        self.layout().activate()
        body.layout().activate()
        for c in canvases:
            c.draw()                                            # what cannot be drawn is known here, as in _hand_over
            c._draw_pending = False                             # its new size asked Matplotlib to do the same later

    def set_mode(self, mode):
        """Switch zoom or pan on. Asking for the mode that is on switches it off."""
        mode = "" if mode == self._mode else mode
        for nav in self.navs:
            now = "" if nav.mode.name == "NONE" else nav.mode.name.lower()
            if now != mode:
                (nav.zoom if (mode or now) == "zoom" else nav.pan)()
        self._mode = mode
        self.tools[0].setChecked(mode == "zoom")
        self.tools[1].setChecked(mode == "pan")

    def home(self):
        for c, h in zip(self.canvases, self._home):
            if h and h[0] != "3d" and c.figure.axes:
                c.figure.axes[0].set_xlim(h[0])
                c.figure.axes[0].set_ylim(h[1])
                c.draw_idle()

    def _moved(self, k, event):
        fig = self.canvases[k].figure if k < len(self.canvases) else None
        if fig is not None and fig.axes and event.inaxes is fig.axes[0] and event.xdata is not None:
            self.hover.emit(self, k, float(event.xdata), float(event.ydata))

    def clear(self):
        self.view = self.key = None
        self.results = []
        self.title.setText("")
        self.show_message("")


class TimeBar(QtWidgets.QWidget):
    """First, Back, Play, Next, Last, a slider over the stored times and a speed choice, for all panes."""
    moved = QtCore.Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.times, self.frequencies, self.waiting = [], [], lambda: False
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.first, self.back, self.play, self.next, self.last = (QtWidgets.QPushButton(t) for t in
                                                                   ("First", "Back", "Play", "Next", "Last"))
        for b, slot in ((self.first, lambda: self.set_index(0)), (self.back, lambda: self.step(-1)),
                        (self.play, self.toggle), (self.next, lambda: self.step(1)),
                        (self.last, lambda: self.set_index(len(self.times) - 1))):
            b.setProperty("role", "quiet")
            b.clicked.connect(slot)
            row.addWidget(b)
        self.slider = QtWidgets.QSlider(Qt.Orientation.Horizontal)
        self.slider.setMinimumWidth(80)
        self.slider.valueChanged.connect(self._slid)
        row.addWidget(self.slider, 1)
        self.label = QtWidgets.QLabel()
        self.label.setMinimumWidth(150)
        row.addWidget(self.label)
        self.speed = QtWidgets.QComboBox()
        for text, fps in (("Slow", 2), ("Normal", 5), ("Fast", 12)):
            self.speed.addItem(text, fps)
        self.speed.setCurrentIndex(1)
        self.speed.setToolTip("How fast Play steps through the stored times")
        self.speed.activated.connect(lambda _: self.timer.setInterval(self.interval()))
        row.addWidget(self.speed)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.clock = QtCore.QElapsedTimer()
        self.set_times([])

    def interval(self):
        return int(1000 / self.speed.currentData())

    def fps(self):
        return int(self.speed.currentData())

    def set_times(self, times, frequencies=(), index=None):
        self.stop()
        self.times, self.frequencies = list(times), list(frequencies)
        n = len(self.times)
        block = QtCore.QSignalBlocker(self.slider)
        self.slider.setRange(0, max(n - 1, 0))
        self.slider.setValue(max(n - 1, 0) if index is None else index)
        del block
        self.setEnabled(n > 1)
        self._text()

    def index(self):
        return self.slider.value()

    def set_index(self, i):
        self.slider.setValue(min(max(int(i), 0), max(len(self.times) - 1, 0)))

    def step(self, by):
        self.set_index(self.index() + by)

    def _slid(self, i):
        self._text()
        self.moved.emit(i)

    def _text(self):
        n, i = len(self.times), self.index()
        if self.frequencies and i < len(self.frequencies):
            self.label.setText(f"Mode {i + 1} of {n}, {self.frequencies[i]:.5g} Hz")
        else:
            self.label.setText(f"t = {_fmt_time(self.times[i])}, {i + 1} of {n}" if n > 1 else "")

    def toggle(self):
        if self.timer.isActive():
            return self.stop()
        if len(self.times) < 2:
            return
        if self.index() >= len(self.times) - 1:
            self.set_index(0)
        self.play.setText("Pause")
        self.clock.start()
        self.timer.start(self.interval())

    def stop(self):
        self.timer.stop()
        self.play.setText("Play")

    def _tick(self):
        if self.waiting():              # the last frame is not drawn yet: let it finish first
            return
        due = max(1, round(self.clock.restart() / self.interval()))     # slow drawing skips frames
        i = min(self.index() + due, len(self.times) - 1)
        self.set_index(i)
        if i >= len(self.times) - 1:
            self.stop()


class _LabelDelegate(QtWidgets.QStyledItemDelegate):
    """Renaming a run in its row: the editor holds only the label, not the number in front of it."""
    renamed = QtCore.Signal(object, str)

    def createEditor(self, parent, option, index):
        if index.column() != 0 or index.data(ROLE_ID) in (None, MEMORY):
            return None
        return QtWidgets.QLineEdit(parent)

    def setEditorData(self, editor, index):
        editor.setText(index.data(ROLE_LABEL) or "")

    def setModelData(self, editor, model, index):
        self.renamed.emit(index.data(ROLE_ID), editor.text().strip())


class _ViewsList(QtWidgets.QListWidget):
    """The list of views. A drag changes the order and says so."""
    reordered = QtCore.Signal()

    def dropEvent(self, event):
        super().dropEvent(event)
        self.reordered.emit()


def _layout_icon(mode, widget):
    """A small drawing of a pane layout, in the text colour of the window."""
    pm = QtGui.QPixmap(36, 36)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setPen(QtGui.QPen(widget.palette().color(QtGui.QPalette.ColorRole.WindowText), 1.2))
    rows, cols = (2 if mode in ("2v", "4") else 1), (2 if mode in ("2h", "4") else 1)
    w, h = 14 / cols, 12 / rows
    for i in range(rows):
        for j in range(cols):
            p.drawRect(QtCore.QRectF(2 + j * w, 3 + i * h, w - 1.5, h - 1.5))
    p.end()
    return QtGui.QIcon(pm)


def _fill_table(table, cols, rows):
    table.setSortingEnabled(False)
    table.clear()
    table.setColumnCount(len(cols))
    table.setRowCount(len(rows))
    table.setHorizontalHeaderLabels([str(c) for c in cols])
    for i, row in enumerate(rows):
        for j, c in enumerate(cols):
            v = row.get(c)
            item = QtWidgets.QTableWidgetItem("" if v is None else f"{v:.6g}" if isinstance(v, float) else str(v))
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            table.setItem(i, j, item)
    table.resizeColumnsToContents()


def _run_name(run):
    return f"run {run.id} {run.label}".strip()


def _short(v):
    return f"{v:.4g}" if isinstance(v, float) else str(v)


def _kept_tip(view):
    return "Kept in the model file" if view.kept else "Only in this window. Tick Keep to write it to the file."


def _when(started):
    try:
        t = datetime.fromisoformat(started)
        return t.strftime("%H:%M") if t.date() == datetime.now(t.tzinfo).date() else t.strftime("%d %b")
    except (TypeError, ValueError):
        return ""


# ---- the workspace

class ResultsWorkspace(QtWidgets.QWidget):
    """Runs and views on the left, the form of the selected view in the middle, pictures or numbers on
    the right."""

    def __init__(self, document, parent=None):
        super().__init__(parent)
        self.document = document
        self.result, self.run, self.folder, self.label = None, None, None, ""
        self.compare = None             # (run, result) of the second run shown beside the first
        self.views, self.index = [], 0
        self._runs, self._memory, self._loaded, self._ranges = [], None, OrderedDict(), {}
        self._busy, self._mode, self._path = False, "auto", getattr(document, "path", None)
        self._text = getattr(document, "text", None)
        self._form, self._form_key, self._view3d, self._hover = None, None, None, None
        self._draw = QtCore.QTimer(self, singleShot=True)
        self._draw.timeout.connect(self._redraw)
        self._sync = QtCore.QTimer(self, singleShot=True, interval=150)
        self._sync.timeout.connect(self._document_changed)
        self._hover_timer = QtCore.QTimer(self, singleShot=True, interval=40)
        self._hover_timer.timeout.connect(self._hover_now)
        self._build()
        self.timebar.waiting = self._draw.isActive
        if hasattr(document, "changed"):
            document.changed.connect(self._sync.start)
        self._sync_views()
        self.refresh_runs()

    # ---- building the widgets
    def _build(self):
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.split = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        self.split.addWidget(self._build_left())
        self.split.addWidget(self._build_form())
        self.split.addWidget(self._build_right())
        self.split.setSizes([290, 330, 660])
        self.split.setStretchFactor(2, 1)
        for i in range(3):
            self.split.setCollapsible(i, i < 2)
        outer.addWidget(self.split)

    def _heading(self, text):
        label = QtWidgets.QLabel(text)
        label.setProperty("role", "heading")
        return label

    def _build_left(self):
        left = QtWidgets.QSplitter(Qt.Orientation.Vertical)
        top = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(top)
        box.setContentsMargins(8, 8, 4, 4)
        box.addWidget(self._heading("Runs"))
        self.no_runs = QtWidgets.QLabel("No runs kept yet. Press Run.")
        self.no_runs.setProperty("role", "hint")
        self.no_runs.setWordWrap(True)
        box.addWidget(self.no_runs)
        self.runs = QtWidgets.QTreeWidget()
        self.runs.setHeaderLabels(["Run", "Changed", "Time", "Compare"])
        self.runs.headerItem().setToolTip(3, "Tick a second run to see it beside the selected one")
        self.runs.setRootIsDecorated(False)
        self.runs.setIndentation(10)
        self.runs.setUniformRowHeights(True)
        self.runs.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.runs.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.EditKeyPressed
                                  | QtWidgets.QAbstractItemView.EditTrigger.DoubleClicked)
        head = self.runs.header()
        head.setStretchLastSection(False)
        for c in (0, 1):
            head.setSectionResizeMode(c, QtWidgets.QHeaderView.ResizeMode.Stretch)
        for c in (2, 3):
            head.setSectionResizeMode(c, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self._delegate = _LabelDelegate(self.runs)
        self._delegate.renamed.connect(self._rename)
        self.runs.setItemDelegate(self._delegate)
        self.runs.currentItemChanged.connect(self._run_picked)
        self.runs.itemChanged.connect(self._run_ticked)
        self.runs.customContextMenuRequested.connect(self._run_menu)
        box.addWidget(self.runs, 1)
        left.addWidget(top)

        low = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(low)
        box.setContentsMargins(8, 4, 4, 8)
        box.addWidget(self._heading("Views"))
        self.no_views = QtWidgets.QLabel("Views appear here once there is a result.")
        self.no_views.setProperty("role", "hint")
        self.no_views.setWordWrap(True)
        box.addWidget(self.no_views)
        self.views_list = _ViewsList()
        self.views_list.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.InternalMove)
        self.views_list.setToolTip("Tick a view to show it. Drag to change the order.")
        self.views_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.views_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.views_list.currentRowChanged.connect(self._view_picked)
        self.views_list.itemChanged.connect(self._view_ticked)
        self.views_list.reordered.connect(self._views_moved)
        box.addWidget(self.views_list, 1)
        row = QtWidgets.QHBoxLayout()
        self.add_button = QtWidgets.QPushButton("Add a view")
        self.add_menu = QtWidgets.QMenu(self.add_button)
        self.add_menu.aboutToShow.connect(self._fill_add_menu)
        self.add_button.setMenu(self.add_menu)
        self.duplicate_button = QtWidgets.QPushButton("Duplicate")
        self.duplicate_button.clicked.connect(self.duplicate_view)
        self.delete_button = QtWidgets.QPushButton("Delete")
        self.delete_button.clicked.connect(self.delete_view)
        for b in (self.add_button, self.duplicate_button, self.delete_button):
            row.addWidget(b)
        row.addStretch(1)
        box.addLayout(row)
        left.addWidget(low)
        left.setSizes([330, 380])
        left.setMinimumWidth(200)
        return left

    def _build_form(self):
        column = QtWidgets.QWidget()
        column.setMinimumWidth(220)
        outer = QtWidgets.QVBoxLayout(column)
        outer.setContentsMargins(0, 0, 0, 0)
        area = QtWidgets.QScrollArea()
        area.setWidgetResizable(True)
        host = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(host)
        box.setContentsMargins(8, 8, 8, 8)
        self.form_title = self._heading("View")
        self.form_title.setWordWrap(True)
        box.addWidget(self.form_title)
        self.form_hint = QtWidgets.QLabel("Select a view to change what it shows.")
        self.form_hint.setProperty("role", "hint")
        self.form_hint.setWordWrap(True)
        box.addWidget(self.form_hint)
        self.form_body = QtWidgets.QWidget()
        body = QtWidgets.QVBoxLayout(self.form_body)
        body.setContentsMargins(0, 0, 0, 0)
        self.top_form = top = QtWidgets.QFormLayout()
        self.kind_box = QtWidgets.QComboBox()
        self.kind_box.activated.connect(self._kind_picked)
        top.addRow("Kind", self.kind_box)
        self.range_box = QtWidgets.QComboBox()
        for key, text in RANGES:
            self.range_box.addItem(text, key)
        self.range_box.setToolTip("All times keeps one colour scale while the time changes")
        self.range_box.activated.connect(self._range_picked)
        top.addRow("Colour range", self.range_box)
        pair = QtWidgets.QHBoxLayout()
        self.range_min, self.range_max = QtWidgets.QLineEdit(), QtWidgets.QLineEdit()
        for w, tip in ((self.range_min, "Lowest value of the colour scale"),
                       (self.range_max, "Highest value of the colour scale")):
            w.setFont(style.mono_font())
            w.setToolTip(tip)
            w.editingFinished.connect(self._range_typed)
            pair.addWidget(w)
        top.addRow("From, to", pair)
        body.addLayout(top)
        self.follow_box = QtWidgets.QCheckBox("Only the time on the time bar")
        self.follow_box.setToolTip("Draw one curve, for the time the time bar shows, instead of a spread of times")
        self.follow_box.clicked.connect(self._follow_ticked)
        body.addWidget(self.follow_box)
        self.keep_box = QtWidgets.QCheckBox("Keep this view in the model file")
        self.keep_box.clicked.connect(self._keep_ticked)
        body.addWidget(self.keep_box)
        self.form_slot = QtWidgets.QVBoxLayout()
        self.form_slot.setContentsMargins(0, 6, 0, 0)
        body.addLayout(self.form_slot)
        box.addWidget(self.form_body)
        box.addStretch(1)
        self.form_body.hide()
        area.setWidget(host)
        outer.addWidget(area, 1)
        foot = QtWidgets.QVBoxLayout()                          # the CLI twin stays in sight under the form
        foot.setContentsMargins(8, 0, 8, 8)
        foot.setSpacing(2)
        label = QtWidgets.QLabel("Command line")
        label.setProperty("role", "section")
        foot.addWidget(label)
        row = QtWidgets.QHBoxLayout()
        self.twin = QtWidgets.QLineEdit(readOnly=True)
        self.twin.setFont(style.mono_font(11))
        self.twin.setToolTip("The command that draws this picture without the window")
        copy_button = QtWidgets.QPushButton("Copy")
        copy_button.setProperty("role", "quiet")
        copy_button.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(self.twin.text()))
        row.addWidget(self.twin, 1)
        row.addWidget(copy_button)
        foot.addLayout(row)
        outer.addLayout(foot)
        return column

    def _build_right(self):
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setMinimumWidth(320)
        page = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(page)
        box.setContentsMargins(6, 6, 6, 4)
        box.setSpacing(4)
        bar = QtWidgets.QHBoxLayout()
        self.layout_buttons = {}
        for mode, tip in LAYOUTS:
            b = QtWidgets.QToolButton()
            b.setIcon(_layout_icon(mode, self))
            b.setToolTip(tip)
            b.setAccessibleName(tip)
            b.setCheckable(True)
            b.setAutoRaise(True)
            b.clicked.connect(partial(self.set_layout, mode))
            bar.addWidget(b)
            self.layout_buttons[mode] = b
        bar.addStretch(1)
        self.rotate = QtWidgets.QCheckBox("Rotate in 3D")
        self.rotate.setToolTip("Show surface and slice views in the 3D view, with buttons to turn, tilt and zoom")
        self.rotate.clicked.connect(lambda: self.schedule(0))
        self.rotate.hide()
        bar.addWidget(self.rotate)
        self.save_button = QtWidgets.QPushButton("Save pictures")
        self.save_button.setToolTip("Write every ticked view as a PNG file into a folder")
        self.save_button.clicked.connect(lambda: self.save_pictures())
        self.animation_button = QtWidgets.QPushButton("Save animation")
        self.animation_button.setToolTip("Write a GIF of the selected view over the stored times")
        self.animation_button.clicked.connect(lambda: self.save_animation())
        self.vtk_button = QtWidgets.QPushButton("Export VTK")
        self.vtk_button.setToolTip("Write the solved fields as files for ParaView")
        self.vtk_button.clicked.connect(lambda: self.export_vtk())
        for b in (self.save_button, self.animation_button, self.vtk_button):
            bar.addWidget(b)
        box.addLayout(bar)
        grid_host = QtWidgets.QWidget()
        self.grid = QtWidgets.QGridLayout(grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(4)
        self.panes = [Pane() for _ in range(4)]
        for p in self.panes:
            p.hover.connect(self._hovered)
        box.addWidget(grid_host, 1)
        self.timebar = TimeBar()
        self.timebar.moved.connect(self.set_time)
        box.addWidget(self.timebar)
        self.status = QtWidgets.QLabel("")
        self.status.setProperty("role", "hint")
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.status.setMinimumWidth(50)
        self.status.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        box.addWidget(self.status)
        self.tabs.addTab(page, "Pictures")
        self.tabs.addTab(self._build_numbers(), "Numbers")
        self._arrange("1")
        self.caution = QtWidgets.QLabel("")         # above both tabs, so that it is seen with every picture and number
        self.caution.setProperty("role", "caution")
        self.caution.setWordWrap(True)
        self.caution.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.caution.hide()
        host = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(host)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        box.addWidget(self.caution)
        box.addWidget(self.tabs, 1)
        return host

    def _build_numbers(self):
        page = QtWidgets.QSplitter(Qt.Orientation.Vertical)
        top = QtWidgets.QSplitter(Qt.Orientation.Horizontal)
        one = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(one)
        box.setContentsMargins(8, 8, 4, 4)
        self.numbers_title = self._heading("Outputs and balances")
        box.addWidget(self.numbers_title)
        self.numbers = QtWidgets.QPlainTextEdit(readOnly=True)
        self.numbers.setFont(style.mono_font())
        self.numbers.setLineWrapMode(QtWidgets.QPlainTextEdit.LineWrapMode.NoWrap)
        box.addWidget(self.numbers, 1)
        top.addWidget(one)
        self.over_time_part = two = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(two)
        box.setContentsMargins(4, 8, 8, 4)
        box.addWidget(self._heading("Outputs over time"))
        self.over_time = QtWidgets.QTableWidget()
        box.addWidget(self.over_time, 1)
        top.addWidget(two)
        page.addWidget(top)

        mid = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(mid)
        box.setContentsMargins(8, 4, 8, 4)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._heading("Every kept run"), 1)
        self.csv_button = QtWidgets.QPushButton("Save table as CSV")
        self.csv_button.clicked.connect(lambda: self.save_table())
        row.addWidget(self.csv_button)
        box.addLayout(row)
        self.table = QtWidgets.QTableWidget()
        self.table.setAlternatingRowColors(True)
        box.addWidget(self.table, 1)
        page.addWidget(mid)

        self.sweep_part = low = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(low)
        box.setContentsMargins(8, 4, 8, 8)
        row = QtWidgets.QHBoxLayout()
        head = self._heading("Sweep map")
        head.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Preferred)
        row.addWidget(head)
        self.sweep_boxes = {}
        for key, text in (("sweep", "Sweep"), ("output", "Output"), ("x", "Along"), ("y", "And across")):
            w = self.sweep_boxes[key] = QtWidgets.QComboBox()
            w.setMinimumContentsLength(6)
            w.activated.connect(lambda _: self._draw_sweep_map())
            row.addWidget(QtWidgets.QLabel(text))
            row.addWidget(w, 1)
        box.addLayout(row)
        self.sweep_pane = Pane()
        self.sweep_pane.hover.connect(self._hovered)
        box.addWidget(self.sweep_pane, 1)
        page.addWidget(low)
        page.setSizes([240, 200, 300])
        return page

    # ---- messages
    def say(self, text):
        self.status.setText(str(text))
        self.status.setToolTip(str(text))

    def _selected(self):
        i = self.views_list.currentRow()
        return self.views[i] if 0 <= i < len(self.views) else None

    def _dim(self):
        return self.result.model.dim if self.result is not None else None

    # ---- runs
    def refresh_runs(self):
        """Read the campaign of the document's model file again and show it, newest run on top."""
        self._path = getattr(self.document, "path", None)
        try:
            self._runs = campaign.list_runs(self._path) if self._path else []
        except Exception as e:                                  # noqa: BLE001
            self._runs = []
            self.say(f"The kept runs could not be read: {e}")
        if self.run is not None:        # the shown run may have been renamed or deleted meanwhile
            self.run = next((r for r in self._runs if r.id == self.run.id), None)
            self.folder = self.run.folder if self.run else self.folder
        cmp_id = self.compare[0].id if self.compare else None
        if cmp_id is not None and not any(r.id == cmp_id for r in self._runs):
            self.compare = None
        block = QtCore.QSignalBlocker(self.runs)
        self.runs.clear()
        groups, edited = {}, campaign.edits(self._runs)
        if self._memory is not None:
            item = QtWidgets.QTreeWidgetItem(self.runs, [self._memory[1], "", "", ""])
            item.setIcon(0, style.mark("ok"))
            item.setData(0, ROLE_ID, MEMORY)
            item.setToolTip(0, "A result held in memory. It is not in the campaign.")
        for r in reversed(self._runs):
            parent = self.runs
            if r.sweep:
                if r.sweep not in groups:
                    g = groups[r.sweep] = QtWidgets.QTreeWidgetItem(self.runs, [f"Sweep {r.sweep}", "", "", ""])
                    g.setFlags(Qt.ItemFlag.ItemIsEnabled)
                    g.setFirstColumnSpanned(True)
                    g.setExpanded(True)
                parent = groups[r.sweep]
            changed = ", ".join([f"{k}={_short(v)}" for k, v in r.values.items()]
                                + ([campaign.edits_text(edited[r.id])] if r.id in edited else []))
            item = QtWidgets.QTreeWidgetItem(parent, [f"{r.id} {r.label}".strip(), changed, _when(r.started), ""])
            item.setIcon(0, style.mark("warning" if r.warnings and r.status == "done" else STATUS_MARK.get(r.status, "off")))
            item.setData(0, ROLE_ID, r.id)
            item.setData(0, ROLE_LABEL, r.label)
            item.setToolTip(0, f"Run {r.id}, {r.status}, {r.seconds:.3g} s" + (f". {r.error}" if r.error else "")
                            + "".join(f". Warning: {w}" for w in r.warnings))
            item.setToolTip(1, "\n".join([f"{k} = {_short(v)}" for k, v in r.values.items()]
                                         + ([campaign.edits_text(edited[r.id], 40), "compared with the run before it"]
                                            if r.id in edited else [])))
            item.setToolTip(2, r.started)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
            if (r.folder / "states.npz").exists():
                item.setCheckState(3, Qt.CheckState.Unchecked)
        for name, g in groups.items():
            g.setText(0, f"Sweep {name}, {g.childCount()} run{'s' if g.childCount() != 1 else ''}")
        del block
        self._mark_rows()
        empty = self.runs.topLevelItemCount() == 0
        self.no_runs.setVisible(empty)
        self.runs.setVisible(not empty)
        self._fill_campaign()
        if any(view_kind(v.spec) == "sweep_map" for v in self.views):
            self.schedule()

    def _mark_rows(self):
        """Select the row of the shown run and tick the row of the compared one, without loading anything."""
        memory = self.run is None and self._memory is not None and self.result is self._memory[0]
        want = MEMORY if memory else self.run.id if self.run is not None else None
        cmp_id = self.compare[0].id if self.compare else None
        block, it, found = QtCore.QSignalBlocker(self.runs), QtWidgets.QTreeWidgetItemIterator(self.runs), None
        while it.value():
            item = it.value()
            if want is not None and item.data(0, ROLE_ID) == want:
                found = item
            if item.data(3, Qt.ItemDataRole.CheckStateRole) is not None:
                on = cmp_id is not None and item.data(0, ROLE_ID) == cmp_id
                item.setCheckState(3, Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            it += 1
        self.runs.setCurrentItem(found)
        del block

    def _run_of(self, item):
        rid = item.data(0, ROLE_ID) if item is not None else None
        return next((r for r in self._runs if r.id == rid), None)

    def _run_picked(self, item, _=None):
        if item is None or self._busy:
            return
        if item.data(0, ROLE_ID) == MEMORY and self._memory is not None:
            if self.result is not self._memory[0]:
                self._show(self._memory[0], None, None, self._memory[1])
            return
        run = self._run_of(item)
        if run is not None and (self.run is None or run.id != self.run.id):
            self.show_run(run.folder)

    def _run_ticked(self, item, column):
        if column != 3:
            return
        run = self._run_of(item)
        self.set_compare(run.folder if run and item.checkState(3) == Qt.CheckState.Checked else None)

    def _run_menu(self, pos):
        item = self.runs.itemAt(pos)
        run = self._run_of(item)
        if run is None:
            return
        menu = QtWidgets.QMenu(self)
        menu.addAction("Rename", lambda: self.runs.editItem(item, 0))
        menu.addAction("Delete", lambda: self._ask_delete(run))
        menu.exec(self.runs.viewport().mapToGlobal(pos))

    def _rename(self, run_id, label):
        run = next((r for r in self._runs if r.id == run_id), None)
        if run is None or label == run.label:
            return
        try:
            new = campaign.rename_run(run.folder, label)
            if run.folder in self._loaded:
                self._loaded[Path(new or run.folder)] = self._loaded.pop(run.folder)
        except Exception as e:                                  # noqa: BLE001
            self.say(f"The run could not be renamed: {e}")
        QtCore.QTimer.singleShot(0, self.refresh_runs)          # not while the row's editor is still closing

    def _ask_delete(self, run):
        box = QtWidgets.QMessageBox.question(self, "Delete a run",
                                             f"Delete run {run.id} {run.label} and its saved result for good?")
        if box == QtWidgets.QMessageBox.StandardButton.Yes:
            self.delete_run(run.folder)

    def delete_run(self, folder):
        """Remove a kept run from the campaign and from the list."""
        folder = Path(folder)
        try:
            campaign.delete_run(folder)
        except Exception as e:                                  # noqa: BLE001
            return self.say(f"The run could not be deleted: {e}")
        self._loaded.pop(folder, None)
        if self.compare and self.compare[0].folder == folder:
            self.compare = None
        gone = self.run is not None and self.run.folder == folder
        if gone:
            self._show(None, None, None, "")
        self.refresh_runs()
        if gone:
            self._show_newest()
        self.schedule()

    def _load(self, folder):
        folder = Path(folder)
        if folder in self._loaded:
            self._loaded.move_to_end(folder)
            return self._loaded[folder]
        QtWidgets.QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = campaign.load(folder)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._loaded[folder] = result
        while len(self._loaded) > 4:    # a result holds a mesh and every stored state: keep only a few
            old, gone = self._loaded.popitem(last=False)
            self._ranges = {k: v for k, v in self._ranges.items() if k[0] != id(gone)}
        return result

    def show_run(self, folder):
        """Load one kept run, or any saved result folder, and show it. Says why in the status line if it
        cannot be opened, and returns whether it could."""
        folder = Path(folder)
        if not any(r.folder == folder for r in self._runs):
            self.refresh_runs()
        run = next((r for r in self._runs if r.folder == folder), None)
        try:
            result = self._load(folder)
        except Exception as e:                                  # noqa: BLE001
            why = run.error if run is not None and run.error and run.status == "failed" else e
            self.say(f"This run cannot be shown: {why}")
            return False
        self._show(result, run, folder, _run_name(run) if run else folder.name)
        return True

    def set_result(self, result, label=""):
        """Show a Result held in memory. It gets a row of its own on top of the runs."""
        self._memory = (result, label or "Latest result")
        self._show(result, None, None, self._memory[1])
        self.refresh_runs()

    def set_compare(self, folder):
        """Show a second kept run beside the selected one in every pane, or stop that with None."""
        run = next((r for r in self._runs if folder is not None and r.folder == Path(folder)), None)
        self.compare = None
        if run is not None and self.run is not None and run.id == self.run.id:
            self.say("That is the run already shown. Tick another run to compare.")
        elif run is not None:
            try:
                self.compare = (run, self._load(run.folder))
            except Exception as e:                              # noqa: BLE001
                self.say(f"This run cannot be compared: {e}")
        self._mark_rows()
        self.schedule()

    def _show(self, result, run, folder, label):
        self.timebar.stop()
        self.result, self.run, self.folder, self.label = result, run, folder, label
        if self.compare and (run is None or self.compare[0].id == run.id):
            self.compare = None
        n = len(result.times) if result is not None else 0
        self.index = max(n - 1, 0)
        if result is not None and (not self.views or all(v.default for v in self.views)):
            self.views = [] if self._file_plots() else default_views(result)
            self._sync_views(force=True)
        self.timebar.set_times(*((result.times, result.frequencies) if result is not None else ([], ())))
        if result is not None and result.model.dim == 3 and self._view3d is None:
            self._view3d = _view3d() or False
        self.rotate.setVisible(bool(self._view3d) and result is not None and result.model.dim == 3)
        for p in self.panes:
            p.key = None
        self._fill_views()
        self._show_form()
        self._fill_numbers()
        doubts = list(getattr(result, "warnings", None) or [])
        self.caution.setText("Check this result. " + " ".join(doubts) if doubts else "")
        self.caution.setVisible(bool(doubts))
        self._mark_rows()
        self.say(f"Showing {label}." if result is not None else "")
        self.schedule(0)

    def showEvent(self, event):
        super().showEvent(event)
        if self.result is None and not self._busy:              # open on the newest run that has a result
            QtCore.QTimer.singleShot(0, self._show_newest)

    def _show_newest(self):
        if self.result is None and self.isVisible():
            run = next((r for r in reversed(self._runs) if (r.folder / "states.npz").exists()), None)
            if run is not None:
                self.show_run(run.folder)

    # ---- the views list
    def _file_plots(self):
        """The plots list of the model file as plain dicts, or None while the file cannot be read."""
        text = getattr(self.document, "text", None)
        try:
            if isinstance(text, str):
                from ..yamlio import load
                spec = load(text) if text.strip() else {}
                plots_ = spec.get("plots") if isinstance(spec, dict) else None
            else:
                plots_ = self.document.get(("plots",))
        except Exception:                                       # noqa: BLE001
            return None
        return [_plain(p) for p in plots_ or [] if isinstance(p, dict)]

    def _sync_views(self, force=False):
        """Bring the kept views in line with the model file. Views that are not kept stay where they are."""
        file = self._file_plots()
        if file is None:
            return
        kept = [v for v in self.views if v.kept]
        if not force and [v.spec for v in kept] == file:
            return
        fresh = []
        for i, spec in enumerate(file):
            old = kept[i] if i < len(kept) else None
            v = View(spec, show=spec.get("show", True), kept=True)
            if old is not None and old.range != "custom" and v.range != "custom":
                v.range, v.follow = old.range, old.follow
            fresh.append(v)
        out, it = [], iter(fresh)
        for v in self.views:
            if not v.kept:
                out.append(v)
            else:
                nxt = next(it, None)
                if nxt is not None:
                    out.append(nxt)
        last = max((i for i, v in enumerate(out) if v.kept), default=-1) + 1
        out[last:last] = list(it)
        sel = self.views_list.currentRow()
        self.views = out
        self._fill_views(sel)
        self._show_form()
        self.schedule()

    def _document_changed(self):
        text, was = getattr(self.document, "text", None), self._text
        self._text = text
        if getattr(self.document, "path", None) != self._path:
            if text != was:             # another model was opened: nothing shown here belongs to it
                self.views, self._memory, self.compare = [], None, None
                self._loaded.clear()
                self._ranges.clear()
                self._show(None, None, None, "")
                self._sync_views(force=True)
            self.refresh_runs()         # the same model under a new name has a campaign of its own
            if self.isVisible():
                self._show_newest()
            return
        self._sync_views()

    def _fill_views(self, select=None):
        select = self.views_list.currentRow() if select is None else select
        block = QtCore.QSignalBlocker(self.views_list)
        self.views_list.clear()
        for v in self.views:
            item = QtWidgets.QListWidgetItem(view_label(v.spec, self._dim()))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if v.show else Qt.CheckState.Unchecked)
            item.setData(ROLE_ID, v.serial)
            item.setToolTip(_kept_tip(v))
            self.views_list.addItem(item)
        if self.views:
            self.views_list.setCurrentRow(min(max(select, 0), len(self.views) - 1))
        del block
        self.no_views.setVisible(not self.views)
        self.add_button.setEnabled(self.result is not None)
        for b in (self.duplicate_button, self.delete_button):
            b.setEnabled(bool(self.views))

    def _view_picked(self, row):
        self._show_form()
        self.schedule()

    def _view_ticked(self, item):
        v = next((v for v in self.views if v.serial == item.data(ROLE_ID)), None)
        show = item.checkState() == Qt.CheckState.Checked
        if v is None or v.show == show:
            return
        v.show, v.default = show, False
        if v.kept:                      # the file remembers a hidden view with show: false
            self._set_key(v, "show", None if show else False)
        self.schedule()

    def _views_moved(self):
        before = [v.spec for v in self.views if v.kept]
        by = {v.serial: v for v in self.views}
        order = [by.get(self.views_list.item(i).data(ROLE_ID)) for i in range(self.views_list.count())]
        if None in order or len(order) != len(self.views):      # the drag lost a row: show the list as it was
            return self._fill_views()
        self.views = order
        if [v.spec for v in self.views if v.kept] != before:
            self._write_plots()
        self._show_form()
        self.schedule()

    def _fill_add_menu(self):
        self.add_menu.clear()
        r = self.result
        if r is None:
            return
        timed = len(r.times) > 1 and not r.frequencies
        for kind in KINDS_FOR_DIM[r.model.dim]:
            act = self.add_menu.addAction(KIND_LABELS[kind], partial(self.add_view, kind))
            if kind in ("point", "history") and not timed:
                act.setEnabled(False)
                act.setToolTip("This needs a time-dependent result")
        act = self.add_menu.addAction(KIND_LABELS["sweep_map"], partial(self.add_view, "sweep_map"))
        act.setEnabled(any(run.sweep for run in self._runs))
        self.add_menu.setToolTipsVisible(True)

    def add_view(self, kind):
        """Add a view of this kind after the selected one, ticked and selected."""
        row = self.views_list.currentRow() + 1 if self.views else 0
        self.views.insert(row, View(new_spec(kind, self.result, self._runs)))
        for v in self.views:
            v.default = False
        self._fill_views(row)
        self._show_form()
        self.schedule()

    def duplicate_view(self):
        v = self._selected()
        if v is None:
            return
        twin = View({k: x for k, x in copy.deepcopy(v.spec).items() if k != "show"})
        twin.range, twin.follow = v.range, v.follow
        row = self.views_list.currentRow() + 1
        self.views.insert(row, twin)
        self._fill_views(row)
        self._show_form()
        self.schedule()

    def delete_view(self):
        v = self._selected()
        if v is None:
            return
        row = self.views_list.currentRow()
        if v.kept:
            self._keep(v, False)
        self.views.remove(v)
        self._fill_views(row)
        self._show_form()
        self.schedule()

    # ---- writing kept views to the model file
    def _file_index(self, view):
        return sum(1 for v in self.views[: self.views.index(view)] if v.kept)

    def _edit(self, fn, *args):
        try:
            fn(*args)
            return True
        except Exception as e:                                  # noqa: BLE001
            self.say(f"The model file could not be changed: {e}")
            return False

    def _write_plots(self):
        """Write the whole plots list as the kept views have it."""
        want = [copy.deepcopy(v.spec) for v in self.views if v.kept]
        if want:
            self._edit(self.document.set, ("plots",), want)
        elif self._file_plots():
            self._edit(self.document.remove, ("plots",))

    def _settle(self):
        """After a small edit: if the file does not say what the kept views say, write the list whole."""
        file = self._file_plots()
        if file is not None and file != [v.spec for v in self.views if v.kept]:
            self._write_plots()

    def _keep(self, view, on):
        d = self.document
        if self._file_plots() is None:
            return self.say("The model file text cannot be read as it stands. Fix it in the text editor, then keep the view.")
        if on:
            view.kept, view.default = True, False
            if not view.show:
                view.spec["show"] = False
            k, spec = self._file_index(view), copy.deepcopy(view.spec)
            if not self._file_plots():
                self._edit(d.set, ("plots",), [spec])
            else:
                self._edit(d.insert, ("plots", k), spec)
        else:
            k = self._file_index(view)
            view.kept = False
            view.spec.pop("show", None)
            if sum(v.kept for v in self.views) == 0:
                self._edit(d.remove, ("plots",))
            else:
                self._edit(d.remove, ("plots", k))
        self._settle()

    def _set_key(self, view, key, value):
        """Change one key of a view. None removes it. A kept view is written through at once."""
        if value is None:
            if key not in view.spec:
                return
            view.spec.pop(key)
        else:
            if view.spec.get(key) == value and key in view.spec:
                return
            view.spec[key] = value
        view.default = False
        if view.kept:
            path = ("plots", self._file_index(view), key)
            if value is None:
                self._edit(self.document.remove, path)
            else:
                self._edit(self.document.set, path, copy.deepcopy(value))
            self._settle()

    # ---- the form of the selected view
    def _show_form(self):
        v = self._selected()
        self.form_body.setVisible(v is not None)
        self.form_hint.setVisible(v is None)
        if v is None:
            self.form_title.setText("View")
            self._form_key = None
            return
        dim = self._dim()
        kind = view_kind(v.spec, dim)
        self.form_title.setText(view_label(v.spec, dim))
        kinds = list(KINDS_FOR_DIM.get(dim) or [k for k in KIND_LABELS if k != "sweep_map"])
        if kind == "sweep_map":
            kinds = ["sweep_map"]
        if kind not in kinds:
            kinds.append(kind)
        block = QtCore.QSignalBlocker(self.kind_box)
        self.kind_box.clear()
        for k in kinds:
            self.kind_box.addItem(KIND_LABELS.get(k, k), k)
        self.kind_box.setCurrentIndex(kinds.index(kind))
        del block
        m = self.result.model if self.result is not None else None
        names = list(m.derived_names()) if m else list(getattr(self.document, "names", lambda: [])() or [])
        key = (id(v), kind, tuple(names), len(self._runs) if kind == "sweep_map" else 0)
        if key != self._form_key:
            if self._form is not None:
                self.form_slot.removeWidget(self._form)
                self._form.hide()
                self._form.deleteLater()
            params = view_params(kind, self._runs)
            outs = [o["name"] for o in self.result.output_specs()] if m else []
            more = dict(names=names, domains=m.geometry.domains() if m else [],
                        boundaries=m.geometry.boundaries() if m else [],
                        dim=4 if kind == "surface" else 3, options={"region": m.geometry.domains()} if m else {})
            if kind == "history":
                more["options"] = {"names": outs, "expr": outs}
            try:
                self._form = form_class()(params, dict(v.spec), None, **more)
            except Exception:                                   # noqa: BLE001
                self._form = StandInForm(params, dict(v.spec), None, **more)
            self._form.edited.connect(self._form_edited)
            self.form_slot.addWidget(self._form)
            self._form_key = key
        else:
            self._form.set_values(dict(v.spec))
        self.top_form.setRowVisible(1, kind in COLOURED)
        self.top_form.setRowVisible(2, kind in COLOURED and v.range == "custom")
        self.range_box.setCurrentIndex([k for k, _ in RANGES].index(v.range))
        for w, k in ((self.range_min, "vmin"), (self.range_max, "vmax")):
            end = v.spec.get(k)
            w.setText("" if end is None else f"{end:.6g}" if isinstance(end, float) else str(end))
        self.follow_box.setVisible(kind == "profile")
        self.follow_box.setChecked(v.follow)
        self.follow_box.setEnabled("times" not in v.spec)
        self.keep_box.setChecked(v.kept)
        self.keep_box.setEnabled(kind != "sweep_map" and hasattr(self.document, "set"))
        self.keep_box.setToolTip("A sweep map is made from the kept runs, so the model file cannot hold it"
                                 if kind == "sweep_map" else
                                 "Writes the view under plots in the model file, so every run draws it")
        self._show_twin()

    def _show_twin(self):
        v = self._selected()
        if v is None:
            return self.twin.setText("")
        kind = view_kind(v.spec, self._dim())
        n = len(self.result.times) if self.result is not None else 0
        spec = {k: x for k, x in v.spec.items() if v.range == "custom" or k not in ("vmin", "vmax")}
        timed = (kind in COLOURED and self.index != n - 1) or (kind == "profile" and v.follow and "times" not in spec)
        index = self.index if timed and n > 1 else None
        self.twin.setText(cli_twin(spec, self.folder, self._path or "model.yaml", index))
        self.twin.setCursorPosition(0)

    def _after_edit(self, relabel=True):
        v = self._selected()
        if v is not None and relabel:
            label = view_label(v.spec, self._dim())
            self.form_title.setText(label)
            block = QtCore.QSignalBlocker(self.views_list)
            self.views_list.currentItem().setText(label)
            del block
        self._show_twin()
        self.schedule()

    def _form_edited(self, key, value):
        v = self._selected()
        if v is None:
            return
        value = _plain(value)
        value = value if key in ("expr", "title", "file") else _number(value)
        self._set_key(v, str(key), None if value in ("", []) else value)
        if key == "times":
            self.follow_box.setEnabled("times" not in v.spec)
        self._after_edit()

    def _kind_picked(self, i):
        v, kind = self._selected(), self.kind_box.itemData(i)
        if v is None or kind == view_kind(v.spec, self._dim()):
            return
        self._set_key(v, "kind", kind)
        if kind in ("history", "geometry") and "expr" in v.spec:
            self._set_key(v, "expr", None)
        elif kind not in ("history", "geometry", "sweep_map") and v.spec.get("expr") is None and self.result is not None:
            self._set_key(v, "expr", next(iter(self.result.model.fields), None))
        self._show_form()
        self._after_edit()

    def _range_picked(self, i):
        v = self._selected()
        if v is None or view_kind(v.spec, self._dim()) not in COLOURED:
            return
        v.range, v.default = self.range_box.itemData(i), False
        if v.range == "custom":         # start from the range the picture has now
            try:
                lo, hi = (self._limits_of(v, "all")
                          or range_at(self.result, v.spec.get("expr"), v.spec.get("region"), self.index))
            except Exception:                                   # noqa: BLE001
                lo = hi = None
            for key, x in (("vmin", lo), ("vmax", hi)):
                if key not in v.spec and x is not None:
                    self._set_key(v, key, float(f"{x:.6g}"))
        else:
            for key in ("vmin", "vmax"):
                self._set_key(v, key, None)
        self._show_form()
        self._after_edit(False)

    def _range_typed(self):
        v = self._selected()
        if v is None or v.range != "custom":
            return
        for w, key in ((self.range_min, "vmin"), (self.range_max, "vmax")):
            text = w.text().strip()
            try:
                value = float(text) if text else None
            except ValueError:
                w.setProperty("problem", "true")
                w.style().polish(w)
                self.say("The colour range needs two plain numbers.")
                continue
            if w.property("problem"):
                w.setProperty("problem", None)
                w.style().polish(w)
            self._set_key(v, key, value)
        self._after_edit(False)

    def _follow_ticked(self, on):
        v = self._selected()
        if v is not None:
            v.follow, v.default = bool(on), False
            self._show_twin()
            self.schedule()

    def _keep_ticked(self, on):
        v = self._selected()
        if v is None:
            return
        self._keep(v, bool(on))
        self.keep_box.setChecked(v.kept)
        self.views_list.currentItem().setToolTip(_kept_tip(v))

    # ---- panes and drawing
    def set_layout(self, mode):
        """How many panes and how they sit: '1', '2h' side by side, '2v' stacked, '4', or 'auto' to follow
        the number of ticked views."""
        self._mode = mode
        self.schedule(0)

    def _arrange(self, mode):
        cells = CELLS[mode]
        for m, b in self.layout_buttons.items():
            b.setChecked(m == mode)
        if getattr(self, "_arranged", None) == mode:
            return
        self._arranged = mode
        for p in self.panes:
            self.grid.removeWidget(p)
        for k, p in enumerate(self.panes):
            if k < len(cells):
                self.grid.addWidget(p, *cells[k])
            else:
                p.clear()
            p.setVisible(k < len(cells))
        for i in range(2):
            self.grid.setRowStretch(i, 1 if any(c[0] == i for c in cells) else 0)
            self.grid.setColumnStretch(i, 1 if any(c[1] == i for c in cells) else 0)
        self.grid.activate()                    # the panes get their sizes before their pictures are drawn

    def visible_views(self):
        """The views that get a pane, and the layout: ticked views in list order, the selected one always."""
        sel, shown = self._selected(), [v for v in self.views if v.show]
        wanted = [v for v in self.views if v.show or v is sel]
        auto = "1" if len(wanted) <= 1 else "2v" if self.compare else "2h" if len(wanted) == 2 else "4"
        mode = self._mode if self._mode in CELLS else auto      # two runs side by side need wide panes
        n = len(CELLS[mode])
        chosen = shown[:n]
        if sel is not None and sel not in chosen:
            chosen = chosen[: n - 1] + [sel]
        return chosen, mode

    def schedule(self, ms=30):
        """Ask for a redraw soon. Typing in a form never waits for a picture."""
        self._draw.start(ms)

    def redraw_now(self):
        """Draw at once what is waiting to be drawn."""
        self._draw.stop()
        self._redraw()

    def set_time(self, index):
        """Show stored time, or mode, number ``index`` in every pane."""
        n = len(self.result.times) if self.result is not None else 0
        index = min(max(int(index), 0), max(n - 1, 0))
        if self.timebar.index() != index:
            return self.timebar.set_index(index)
        if index != self.index:
            self.index = index
            self._show_twin()
            self.schedule(0 if self.timebar.timer.isActive() else 15)

    def _index_for(self, result):
        """The stored time of another result that is nearest to the one on the time bar."""
        if result is self.result or not result.times or self.result is None or not self.result.times:
            return min(self.index, max(len(result.times) - 1, 0))
        if result.frequencies or self.result.frequencies:
            return min(self.index, len(result.times) - 1)
        return int(np.argmin(np.abs(np.array(result.times) - self.result.times[self.index])))

    def _both(self):
        return [self.result] + ([self.compare[1]] if self.compare else [])

    def _limits_of(self, view, mode=None):
        """The colour limits of a view, the same for both runs when two are compared. None leaves it to
        the picture."""
        mode = mode or view.range
        kind, expr, region = view_kind(view.spec, self._dim()), view.spec.get("expr"), view.spec.get("region")
        if kind not in COLOURED or self.result is None or expr in (None, ""):
            return None
        if mode == "custom":
            return (view.spec.get("vmin"), view.spec.get("vmax"))
        results = self._both()
        if mode == "time" or all(len(r.times) < 2 for r in results):
            if len(results) < 2:
                return None
            found = [range_at(r, expr, region, self._index_for(r)) for r in results]
        else:
            found = []
            for r in results:
                key = (id(r), str(expr), str(region))
                if key not in self._ranges:
                    self.say("Finding the colour range over all times.")
                    self._ranges[key] = field_range(r, expr, region)
                found.append(self._ranges[key])
        return (min(f[0] for f in found), max(f[1] for f in found))

    def _spec_for(self, view, result):
        """The description handed to plots.make for one run: the view plus the time on the time bar."""
        kind = view_kind(view.spec, result.model.dim)
        spec = {k: v for k, v in view.spec.items() if k not in ("show", "vmin", "vmax")}
        i = self._index_for(result)
        if kind in COLOURED:
            spec["time"] = i
        elif kind == "profile" and view.follow and "times" not in spec:
            spec["time"] = i
        return spec

    def _key(self, view):
        kind = view_kind(view.spec, self._dim())
        timed = kind in COLOURED or (kind == "profile" and view.follow)
        stamp = [(r.id, r.status, len(r.outputs)) for r in self._runs] if kind == "sweep_map" else None
        return (id(view), json.dumps(view.spec, sort_keys=True, default=str), view.range, view.follow, id(self.result),
                id(self.compare[1]) if self.compare else 0, self.index if timed else -1, self.rotate.isChecked(),
                str(stamp))

    def _redraw(self):
        if self._busy:
            return self.schedule(200)
        chosen, mode = self.visible_views()
        self._arrange(mode)
        for k, pane in enumerate(self.panes[: len(CELLS[mode])]):
            view = chosen[k] if k < len(chosen) else None
            if view is None:
                if pane.view is not None or pane.key != "empty":
                    pane.clear()
                    pane.key = "empty"
                    pane.message.setText("Tick a view to show it here." if self.views else
                                         "No result to show yet. Press Run." if self.result is None else "")
                continue
            key = self._key(view)
            if pane.key == key:
                continue
            same = pane.view is view and pane.key is not None and pane.key[4:6] == key[4:6]
            pane.view, pane.key = view, key
            pane.title.setText(view_label(view.spec, self._dim()))
            pane.title.setToolTip(pane.title.text())
            try:
                self._draw_pane(pane, view, same)
            except Exception as e:                              # noqa: BLE001
                pane.show_message(f"That cannot be drawn: {e}" if isinstance(e, ExprError) else
                                  f"That cannot be drawn with these settings ({e}).")
        if self.timebar.timer.isActive():                       # what was drawn while a run plays is on screen before
            for canvas in (c for p in self.panes for c in p.canvases):      # the next moment is drawn
                canvas.repaint()
        if self.status.text().startswith("Finding the colour range"):
            self.say("")

    def _draw_pane(self, pane, view, keep_zoom=False):
        import matplotlib.pyplot as plt
        kind = view_kind(view.spec, self._dim())
        if kind == "sweep_map":
            pane.results = []
            return pane.show_figures([sweep_figure(self._runs, view.spec)], keep_zoom=keep_zoom, dpi=self._dpi(1))
        if self.result is None:
            return pane.show_message("No result to show yet. Press Run.")
        results = self._both()
        limits = self._limits_of(view)
        if self.rotate.isChecked() and self._view3d and kind in ("surface", "slice") and len(results) == 1:
            if self._draw_3d(pane, view, limits):
                return
        figs = []
        try:
            for r in results:
                figs.append(figure(r, self._spec_for(view, r), limits))
        except Exception:
            for f in figs:
                plt.close(f)
            raise
        if len(figs) == 2 and kind not in COLOURED + ("geometry",) and figs[0].axes and figs[1].axes:
            lo, hi = zip(*(f.axes[0].get_ylim() for f in figs))         # line graphs share their value axis
            for f in figs:
                f.axes[0].set_ylim(min(lo), max(hi))
        captions = [self.label, _run_name(self.compare[0])] if len(figs) == 2 else ()
        pane.results = results
        pane.show_figures(figs, captions, keep_zoom, self._dpi(len(figs)))

    def _dpi(self, across=1):
        """Smaller text for small pictures, so four panes stay readable in a small window."""
        host, cells = self.grid.parentWidget(), CELLS[self._arranged]
        w = host.width() / (max(c[1] for c in cells) + 1) / across
        h = host.height() / (max(c[0] for c in cells) + 1)
        return 100 if w >= 420 and h >= 300 else 80 if w >= 260 else 64

    def _draw_3d(self, pane, view, limits):
        """The optional 3D viewer in place of the matplotlib picture. False means: draw the usual way."""
        try:
            spec = self._spec_for(view, self.result)
            if limits and None not in limits:
                spec.update(vmin=limits[0], vmax=limits[1])
            if not getattr(self._view3d, "can_show", lambda r, s: True)(self.result, spec):
                return False
            w = pane.widget3d
            if w is None:
                w = self._view3d.FieldView()
                if hasattr(w, "view_changed"):                  # the slice plane was dragged in the picture
                    w.view_changed.connect(partial(self._changed_in_3d, pane))
            if w.parent() is not pane.body:
                pane.show_widget(w)
                pane.shown3d, pane.tries3d = [None, None, None], 0
            size = getattr(getattr(w, "plotter", None), "window_size", None) or (w.width(), w.height())
            if min(size) < 2 and pane.tries3d < 8:              # the viewer needs a size before it can fit
                pane.tries3d += 1
                pane.key = None
                self.schedule(30)
                return True
            now = [self.result, {k: v for k, v in spec.items() if k != "time"}, self.index]
            same = [pane.shown3d[0] is now[0], pane.shown3d[1] == now[1], pane.shown3d[2] == now[2]]
            for call, value, done in zip((w.set_result, w.set_view, w.set_time), now, same):
                if not done:
                    call(value)
            if pane.shown3d[0] is None and hasattr(w, "look"):   # fit once more when the first picture is on screen
                QtCore.QTimer.singleShot(80, w, lambda: w.isVisible() and w.look())
            pane.shown3d, pane.results = now, []
            return True
        except Exception as e:                                  # noqa: BLE001
            self.rotate.setChecked(False)
            self.say(f"The 3D viewer could not show this view: {e}")
            return False

    def _changed_in_3d(self, pane, changes):
        view = pane.view
        if view is None or view not in self.views:
            return
        for key, value in dict(changes).items():
            self._set_key(view, str(key), float(f"{value:.6g}") if isinstance(value, float) else _plain(value))
        if pane.widget3d is not None:                           # the viewer shows this already: no second draw
            pane.shown3d[1] = {k: v for k, v in self._spec_for(view, self.result).items() if k != "time"}
        pane.key = self._key(view)
        if view is self._selected():
            self._show_form()

    # ---- the value under the cursor
    def _hovered(self, pane, k, x, y):
        self._hover = (pane, k, x, y)
        self._hover_timer.start()

    def _hover_now(self):
        if self._hover is None or self._busy:
            return
        pane, k, x, y = self._hover
        if k >= len(pane.canvases) or not pane.canvases[k].figure.axes:
            return
        ax = pane.canvases[k].figure.axes[0]
        (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
        x, y = (0.0 if abs(v) < 1e-6 * abs(b - a) else v for v, a, b in ((x, x0, x1), (y, y0, y1)))
        text = f"{ax.get_xlabel() or 'x'} = {x:.4g}, {ax.get_ylabel() or 'y'} = {y:.4g}"
        try:
            value = self._value_at(pane, k, x, y)
            if value is not None and np.isfinite(value[1]):
                text += f", {value[0]} = {value[1]:.6g}"
        except Exception:                                       # noqa: BLE001
            pass
        self.say(text)

    def _value_at(self, pane, k, x, y):
        """(name, value) of the view's quantity under the cursor of a heat map or a slice, else None."""
        view = pane.view
        if view is None or k >= len(pane.results):
            return None
        r = pane.results[k]
        m, spec = r.model, view.spec
        kind = view_kind(spec, m.dim)
        if kind not in ("field", "slice") or spec.get("deform") or spec.get("expr") in (None, ""):
            return None
        f = plots._length_unit(m.geometry.size)[1]
        if kind == "field":
            at = [abs(x) / f if m.axisymmetric else x / f, y / f]
        else:
            n = "xyz".index(spec.get("normal", "z"))
            i, j = [q for q in range(3) if q != n]
            lo, hi = (np.array(b) * m.geometry.unit for b in m.geometry.bbox)
            at = [0.0, 0.0, 0.0]
            at[i], at[j] = x / f, y / f
            at[n] = m.number(spec["position"]) if "position" in spec else (lo[n] + hi[n]) / 2
        if r.times:
            r.at(self._index_for(r))
        return str(spec["expr"]), r.value(spec["expr"], at)

    # ---- saving pictures, an animation and VTK files
    def _start(self, text):
        if self._busy or self.result is None:
            return False
        self.timebar.stop()
        self._busy = True
        self.split.widget(0).setEnabled(False)
        self.split.widget(1).setEnabled(False)
        self.timebar.setEnabled(False)
        for b in (self.save_button, self.animation_button, self.vtk_button):
            b.setEnabled(False)
        self.say(text)
        QtWidgets.QApplication.processEvents()
        return True

    def _end(self, text):
        self._busy = False
        self.split.widget(0).setEnabled(True)
        self.split.widget(1).setEnabled(True)
        self.timebar.setEnabled(self.result is not None and len(self.result.times) > 1)
        for b in (self.save_button, self.animation_button, self.vtk_button):
            b.setEnabled(True)
        if self.result is not None and self.result.times:
            self.result.at(self.index)
        free_closed_figures()
        self.say(text)

    def _stepping(self, what):
        n = max(len(self.result.times), 1)

        def tick(i):
            self.say(f"{what}: time {i % n + 1} of {n}")
            QtWidgets.QApplication.processEvents()
        return _Stepping(self.result, tick)

    def _ask_folder(self, title):
        start = str(self.folder or (Path(self._path).parent if self._path else Path.cwd()))
        return QtWidgets.QFileDialog.getExistingDirectory(self, title, start) or None

    def _ask_file(self, title, name, filter_):
        start = str(Path(self.folder or (Path(self._path).parent if self._path else Path.cwd())) / name)
        return QtWidgets.QFileDialog.getSaveFileName(self, title, start, filter_)[0] or None

    def save_pictures(self, folder=None):
        """Write every ticked view as a PNG file into a folder. Returns the files written."""
        if self.result is None:
            self.say("There is no result to save pictures of.")
            return []
        folder = folder or self._ask_folder("Folder for the pictures")
        if not folder or not self._start("Saving pictures."):
            return []
        import matplotlib.pyplot as plt
        folder, files, skipped = Path(folder), [], []
        try:
            folder.mkdir(parents=True, exist_ok=True)
            for v in [v for v in self.views if v.show]:
                kind = view_kind(v.spec, self._dim())
                name = str(v.spec.get("file") or (v.spec["expr"] if v.spec.get("expr") is not None else kind))
                name = re.sub(r"[^\w.+-]+", "_", name.replace("*", "x")).strip("_") or kind
                path, k = folder / f"{name}.png", 1
                while path in files:
                    k += 1
                    path = folder / f"{name}_{k}.png"
                try:
                    if kind == "sweep_map":
                        fig = sweep_figure(self._runs, v.spec)
                        fig.savefig(path, dpi=140, bbox_inches="tight")
                        plt.close(fig)
                    else:
                        spec = self._spec_for(v, self.result)
                        lo, hi = self._limits_of(v) or (None, None)
                        spec.update({key: x for key, x in (("vmin", lo), ("vmax", hi)) if x is not None})
                        plots.save_plot(self.result, spec, path)
                    files.append(path)
                except Exception as e:                          # noqa: BLE001
                    skipped.append(f"{view_label(v.spec, self._dim())} ({e})")
                QtWidgets.QApplication.processEvents()
        finally:
            text = "No picture was saved."
            if files:
                text = f"Saved {len(files)} picture{'s' if len(files) != 1 else ''} in {folder}."
            self._end(text + (f" Left out: {'; '.join(skipped)}." if skipped else ""))
        return files

    def save_animation(self, path=None):
        """Write a GIF of the selected view over the stored times. Returns the file, or None."""
        v, r = self._selected(), self.result
        if v is None or r is None:
            return self.say("Select a view of a result first.")
        kind = view_kind(v.spec, r.model.dim)
        if len(r.times) < 2 or kind not in COLOURED + ("profile",):
            return self.say("This view does not change with time, so there is nothing to animate.")
        name = re.sub(r"[^\w.+-]+", "_", str(v.spec.get("file") or v.spec.get("expr") or kind)).strip("_") or kind
        path = path or self._ask_file("Save the animation", f"{name}.gif", "GIF animation (*.gif)")
        if not path or not self._start("Saving the animation."):
            return None
        out = None
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            spec = {k: x for k, x in self._spec_for(v, r).items() if k not in ("time", "times")}
            lo, hi = self._limits_of(v) or (None, None)
            if kind != "profile" and lo is not None and hi is not None:
                spec.update(vmin=lo, vmax=hi)
            out = plots.animate(self._stepping("Saving the animation"), spec, Path(path).with_suffix(".gif"),
                                fps=self.timebar.fps())
        except Exception as e:                                  # noqa: BLE001
            self._end(f"The animation could not be saved: {e}")
        else:
            self._end(f"Saved the animation {out}.")
        return out

    def export_vtk(self, path=None):
        """Write the solved fields as VTK files for ParaView. Returns the file to open there, or None."""
        r = self.result
        if r is None:
            return self.say("There is no result to export.")
        path = path or self._ask_file("Export for ParaView", "fields.vtu", "VTK files (*.vtu *.pvd)")
        if not path or not self._start("Writing VTK files."):
            return None
        out = None
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            out = type(r).to_vtk(self._stepping("Writing VTK files"), Path(path))
        except Exception as e:                                  # noqa: BLE001
            self._end(f"The VTK files could not be written: {e}")
        else:
            self._end(f"Saved {out}. Open it in ParaView.")
        return out

    # ---- numbers
    def _summary(self):
        try:
            return json.loads((Path(self.folder) / "summary.json").read_text()) if self.folder else {}
        except (OSError, ValueError):
            return {}

    def _fill_numbers(self):
        r, lines, over = self.result, [], {}
        self.numbers_title.setText(f"Outputs and balances of {self.label}" if r is not None and self.label else
                                   "Outputs and balances")
        if r is not None:
            try:
                s = self._summary()
                n = len(r.times)
                over = s.get("outputs") if isinstance(s.get("outputs"), dict) else None
                over = over or outputs_over_time(r)
                if over:
                    lines.append("Outputs" + (" at the last time" if n > 1 and not r.frequencies else ""))
                    lines += [f"  {k} = {v[-1]:.8g}" for k, v in over.items() if v]
                balance = s["balance"] if "balance" in s else ({} if r.frequencies else r.at(max(n - 1, 0)).balance() if n
                                                               else r.balance())
                for f, b in balance.items():
                    lines += ["", f"Balance of {f}", f"  gap = {b['gap']:.1e} of the largest term"]
                    lines += [f"  in through {k} = {v:.6g}" for k, v in b["flows"].items()]
                    lines += [f"  produced = {b['source']:.6g}", f"  stored = {b['stored']:.6g}"]
                if r.frequencies:
                    lines += ["", "Frequencies in Hz"]
                    lines += [f"  mode {i + 1} = {f:.6g}" for i, f in enumerate(r.frequencies)]
                if not lines:
                    lines.append("This model names no outputs. Add them under outputs in the model file.")
            except Exception as e:                              # noqa: BLE001
                lines.append(f"The numbers are not available: {e}")
            if r.times:
                r.at(self.index)
        self.numbers.setPlainText("\n".join(lines).strip("\n"))
        rows = []
        if r is not None and len(r.times) > 1 and not r.frequencies and over:
            n = min(len(r.times), *(len(v) for v in over.values()))
            rows = [{"time": _fmt_time(r.times[i]), **{k: v[i] for k, v in over.items()}} for i in range(n)]
        _fill_table(self.over_time, ["time"] + list(over) if rows else [], rows)
        self.over_time_part.setVisible(bool(rows))

    def table_rows(self):
        """The campaign table: one flat row per kept run with its changed values and outputs."""
        try:
            rows = campaign.table(self._path) if self._path else []
        except Exception:                                       # noqa: BLE001
            rows = [{"id": r.id, "label": r.label, "status": r.status, **r.values, **r.outputs,
                     **({"warning": " ".join(r.warnings)} if r.warnings else {})} for r in self._runs]
        return [r for r in rows if isinstance(r, dict)]

    def _fill_campaign(self):
        rows = self.table_rows()
        cols = list(dict.fromkeys(k for r in rows for k in r))
        _fill_table(self.table, cols, rows)
        self.csv_button.setEnabled(bool(rows))
        swept = [r for r in self._runs if r.sweep]
        self.sweep_part.setVisible(bool(swept))
        params = {p.name: p for p in _sweep_params(self._runs)}
        for key, w in self.sweep_boxes.items():
            was, block = w.currentData(), QtCore.QSignalBlocker(w)
            w.clear()
            for c in params[key].choices:
                w.addItem(str(c) or "(not set)", c)
            names = list(params[key].choices)
            start = len(names) - 1 if key == "sweep" else 2 if key == "y" and len(names) > 2 else 0
            w.setCurrentIndex(names.index(was) if was in names else start)
            del block
        if swept:
            self._draw_sweep_map()

    def _draw_sweep_map(self):
        spec = {"kind": "sweep_map", **{k: w.currentData() for k, w in self.sweep_boxes.items() if w.currentData()}}
        key = json.dumps(spec, sort_keys=True) + str([(r.id, r.status, len(r.outputs)) for r in self._runs])
        if self.sweep_pane.key == key:
            return
        self.sweep_pane.key = key
        try:
            self.sweep_pane.show_figures([sweep_figure(self._runs, spec)])
        except Exception as e:                                  # noqa: BLE001
            self.sweep_pane.show_message(f"That cannot be drawn: {e}")

    def save_table(self, path=None):
        """Write the campaign table as a CSV file. Returns the file, or None."""
        rows = self.table_rows()
        if not rows:
            return self.say("There are no kept runs to put in a table.")
        name = f"{Path(self._path).stem}_runs.csv" if self._path else "runs.csv"
        path = path or QtWidgets.QFileDialog.getSaveFileName(self, "Save the table", str(Path(self._path).parent / name)
                                                             if self._path else name, "CSV table (*.csv)")[0]
        if not path:
            return None
        cols = list(dict.fromkeys(k for r in rows for k in r))
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=cols)
                w.writeheader()
                w.writerows(rows)
        except OSError as e:
            return self.say(f"The table could not be saved: {e}")
        self.say(f"Saved the table {path}.")
        return Path(path)
