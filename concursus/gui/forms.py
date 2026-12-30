"""The settings form of the selected tree node. Every edit is written into the model file text at once.

``ParamForm`` builds one compact form from a list of ``Param``. ``FormPanel`` follows the document's selection,
picks the settings lists that belong to the node and writes each finished edit through ``document.set`` or
``document.remove``, so there is no Apply button and each edit is one Undo step.
"""
from __future__ import annotations

import math
import re
from contextlib import contextmanager
from dataclasses import replace

from PySide6 import QtCore, QtGui, QtWidgets
from shiboken6 import isValid

from .. import units, yamlio
from ..expr import CONSTANTS, ExprError, numeric
from ..geometry import TEMPLATES
from ..materials import LIBRARY
from ..physics import PHYSICS
from ..physics.base import Param
from . import entry, style

Qt = QtCore.Qt
MISSING = object()
LABEL_WIDTH = 118
TAKEN = {"t", "x", "y", "z", "r"}                   # time and the coordinates cannot be parameter names
WORDS = ("auto", "none")                            # what a vector setting accepts in place of components

MATERIAL_PROPS = [
    Param("k", "Thermal conductivity", "", "W/(m K)"), Param("rho", "Density", "", "kg/m3"),
    Param("cp", "Heat capacity", "", "J/(kg K)"), Param("mu", "Viscosity", "", "Pa s"),
    Param("sigma", "Electrical conductivity", "", "S/m"), Param("eps_r", "Relative permittivity", ""),
    Param("mu_r", "Relative permeability", ""), Param("E", "Young's modulus", "", "Pa"),
    Param("nu", "Poisson's ratio", ""), Param("alpha", "Thermal expansion", "", "1/K"),
    Param("beta", "Expansion of a fluid", "", "1/K", "by volume, for buoyancy"),
]

PARAMETER_UNITS = [     # what a parameter may measure: its name in the list of units, and the SI unit
    ("Length", "m"), ("Time", "s"), ("Temperature", "K"), ("Mass", "kg"), ("Speed", "m/s"), ("Flow rate", "m^3/s"),
    ("Pressure or stress", "Pa"), ("Concentration", "mol/m^3"), ("Diffusivity", "m^2/s"), ("Rate", "1/s"), ("Power", "W"),
    ("Heat transfer coefficient", "W/(m^2*K)")]
MORE_UNITS = [          # the same, one step further down in the list, so that it stays short enough for a small screen
    ("Area", "m^2"), ("Volume", "m^3"), ("Force", "N"), ("Density", "kg/m^3"), ("Viscosity", "Pa*s"), ("Heat flux", "W/m^2"),
    ("Heat source", "W/m^3"), ("Thermal conductivity", "W/(m*K)"), ("Heat capacity", "J/(kg*K)"), ("Voltage", "V"),
    ("Current", "A"), ("Frequency", "Hz"), ("Angle", "rad")]

SECTIONS = {    # kind: (title, what the section is for, the line shown while it is missing, the smallest valid entry)
    "parameters": ("Parameters", "Your own named numbers. Use them in any expression.",
                   "This model has no parameters yet.", {}),
    "geometry": ("Shape", "", "No shape is in the model file, so a unit rectangle is used.", {"template": "rectangle"}),
    "materials": ("Materials", "Which material fills each domain.",
                  "No materials are set, so every property must be given in the physics settings.", {}),
    "physics_group": ("Physics", "Each physics is a set of equations solved on this shape, all of them together.",
                      "No physics is in the model file yet.", []),
    "mesh": ("Mesh", "", "No mesh settings are in the model file, so the mesh is chosen automatically.", {}),
    "study": ("Study", "", "No study is in the model file, so one steady solve is run.", {"type": "stationary"}),
    "outputs": ("Outputs", "An output is a named number taken from the result, such as a largest temperature.",
                "No outputs are named yet.", {}),
    "plots": ("Views", "A view is a picture of the result. A run saves each of them.", "No views are listed yet.", []),
    "sweeps": ("Sweeps", "A sweep is a saved list of values to run the model over.", "No sweeps are saved yet.", {}),
}


def schema():
    """The settings lists for everything that is not a physics module."""
    from .. import schema as module
    return module


def as_text(value):
    """How a value from the model file reads in a field."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{value:.12g}"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(as_text(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k}: {as_text(v)}" for k, v in value.items()) + "}"
    return str(value)


def split_list(text):
    """The parts of '[a, f(b, c), d]' between its top-level commas, or None when the text is not a list."""
    t = text.strip()
    if not (t.startswith("[") and t.endswith("]")):
        return None
    parts, depth, cur = [], 0, ""
    for ch in t[1:-1]:
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
            continue
        depth += ch in "([{"
        depth -= ch in ")]}"
        cur += ch
    return parts + [cur.strip()] if cur.strip() or parts else []


def split_items(text):
    """The items of 'u, v' or '[u, v]'. An item that is a plain number becomes that number, since a list
    may hold counts and scales that are used as they are."""
    parts = split_list(text if text.strip().startswith("[") else f"[{text}]") or []
    out = []
    for t in parts:
        if re.fullmatch(r"[+-]?\d+", t):
            out.append(int(t))
        elif re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", t):
            out.append(float(t))
        else:
            out.append(t)
    return out


def is_name(text):
    return bool(re.fullmatch(r"[A-Za-z_]\w*", text or ""))


def kind_of(path):
    """The node kind a path stands for, used when the tree has no node at that path."""
    if not path:
        return "model"
    head, n = path[0], len(path)
    if head == "physics":
        return {1: "physics_group", 2: "physics"}.get(n, "boundary")
    if head == "study":
        return "study" if n == 1 else "step"
    if head in ("materials", "outputs", "plots", "sweeps"):
        return head if n == 1 else head[:-1]
    return head if head in ("parameters", "geometry", "mesh") else "model"


def bc_entry(bc, dim=None, keep=None):
    """A boundary entry with every default written out, since the solver applies few of them itself."""
    out = {"type": bc.name}
    for p in bc.params:
        d = p.default
        if d in ("", None) or p.name == "type":
            continue
        out[p.name] = list(d)[: dim or len(d)] if isinstance(d, (list, tuple)) else d
    return {**out, **(keep or {})}


def run_count(parameters, combine="all"):
    """The line under a sweep's table and whether it is a valid sweep: '5 x 2 = 10 runs' or what stops it."""
    from ..sweep import parse_range
    if not parameters:
        return "Nothing is swept yet.", False
    counts = []
    for name, text in parameters.items():
        try:
            if as_text(text).strip() in ("", "[]"):
                raise ValueError("empty")
            counts.append(len(parse_range(text)))
        except Exception:                                       # noqa: BLE001
            return f"The values of {name} cannot be read. Write 0.05:0.15:5, log:1e-3:1:4 or 1,2,5.", False
    if combine == "paired":
        if len(set(counts)) > 1:
            return ("Taken together needs lists of the same length. These have "
                    + " and ".join(str(c) for c in counts) + " values."), False
        return f"{counts[0]} run{'s' * (counts[0] != 1)}, taken together", True
    total = math.prod(counts)
    lead = " x ".join(str(c) for c in counts) + " = " if len(counts) > 1 else ""
    return f"{lead}{total} run{'s' * (total != 1)}", True


def in_a_sentence(name):
    """A label with a small first letter, unless it starts with an abbreviation such as WLF."""
    return name if name[:2].isupper() else name[:1].lower() + name[1:]


def set_role(widget, role):
    widget.setProperty("role", role)
    return widget


def label(text, role=None, wrap=True):
    w = QtWidgets.QLabel(text)
    w.setWordWrap(wrap)
    if role:
        set_role(w, role)
    return w


def let_shrink(widget, above=150, floor=48):
    """Let long tick boxes, buttons and labels with a long unbreakable word under ``widget`` get narrower than
    their text, so that a wide font cuts a text short instead of pushing the form out of its column."""
    kinds = (QtWidgets.QAbstractButton, QtWidgets.QLabel)
    for w in widget.findChildren(QtWidgets.QWidget):
        unit = w.property("role") == "unit" and isinstance(w, QtWidgets.QLabel)    # it gives way first, it is the least needed
        if isinstance(w, kinds) and w.minimumWidth() == 0 and w.minimumSizeHint().width() > (40 if unit else above):
            w.setMinimumWidth(24 if unit else floor)
            if not w.toolTip() and getattr(w, "text", None):
                w.setToolTip(w.text())


def repolish(widget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def forget_steps(line):
    """Undo and Redo in a line start afresh from the text it shows."""
    line.setModified(False)
    if line.isUndoAvailable() or line.isRedoAvailable():
        pos = line.cursorPosition()
        line.setText(line.text())
        line.setCursorPosition(pos)


def all_selected(line):
    return line.hasSelectedText() and line.selectedText() == line.text()


def of_the_model(w):
    """Whether a widget stands in the form of the model, and not in the settings of a picture on the Results page."""
    while w is not None and not isinstance(w, FormPanel):
        w = w.parentWidget()
    return w is not None


def undo_is_for_the_file(line, e):
    """Whether Undo or Redo pressed in a line is for the model file: when the line has no step of its own to go. While a number
    is half typed the file stays as it is, or that number would end up beside another unit."""
    keys = QtGui.QKeySequence.StandardKey
    if e.type() != QtCore.QEvent.Type.ShortcutOverride or line.isModified() or not of_the_model(line):
        return False
    return (e.matches(keys.Undo) and not line.isUndoAvailable()) or (e.matches(keys.Redo) and not line.isRedoAvailable())


class _Names(QtWidgets.QCompleter):
    """The list of names under a line. Qt keeps the end of the typing from the line while the list is open, so the list goes first.
    The line's window stays the active one, as with the list of units."""

    def eventFilter(self, w, e):
        if e.type() == QtCore.QEvent.Type.FocusOut and w is self.widget() and \
                e.reason() not in (Qt.FocusReason.PopupFocusReason, Qt.FocusReason.ActiveWindowFocusReason):
            self.popup().hide()
        elif e.type() == QtCore.QEvent.Type.WindowActivate and w is not self.widget():
            QtWidgets.QApplication.setActiveWindow(self.widget().window())
        return super().eventFilter(w, e)


class ExprEdit(QtWidgets.QLineEdit):
    """One line for a number, a unit or an expression. It completes the name being typed and reports the text
    when the field loses focus or Enter is pressed."""
    committed = QtCore.Signal(object)

    def __init__(self, names=(), mono=True, parent=None):
        super().__init__(parent)
        if mono:
            self.setFont(style.mono_font())
        self.setMinimumWidth(40)
        self._completer = None
        self._shown, self._refused, self.entered = "", False, False
        if names:
            c = _Names(sorted(set(names), key=str.lower), self)
            c.setWidget(self)
            c.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            c.activated[str].connect(self._insert)
            self._completer = c
            self.textEdited.connect(self._suggest)
        self.editingFinished.connect(self._finish)

    def _finish(self):
        """Report the text, unless it is the one the file gave or that was reported before."""
        if self.text() != self._shown:
            self.settled()
            self.committed.emit(self.text().strip())

    def settled(self):
        """The text has gone to the file. The field forgets its own steps back, which hold the number but not the unit beside it."""
        self._shown, self._refused = self.text(), False
        if of_the_model(self):
            forget_steps(self)

    def refused(self, before):
        """The text cannot be used. It stays to be corrected, and Undo brings back ``before``, which the file still has."""
        now, pos = self.text(), self.cursorPosition()
        with QtCore.QSignalBlocker(self):
            self.setText(before)
            self.selectAll()
            self.insert(now)
            self.setCursorPosition(pos)
        self._shown, self._refused = now, True

    def focusInEvent(self, e):
        self.entered = True
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        to = QtWidgets.QApplication.focusWidget()
        if isinstance(to, UnitButton) and to.hold(self):        # it is still being typed in, a unit is picked for it
            return
        self.entered = False
        super().focusOutEvent(e)
        if e.reason() not in (Qt.FocusReason.PopupFocusReason, Qt.FocusReason.ActiveWindowFocusReason):
            if not self._refused:
                self.settled()
            self.setCursorPosition(0)                           # a text that is too long shows its start, not its end

    def event(self, e):
        """Undo and Redo first go through what is being typed here, and then through the edits of the model file. A text that is
        too long for the field is shown whole while the mouse rests on it."""
        text = self.text() or self.placeholderText()
        if e.type() == QtCore.QEvent.Type.ToolTip and self.fontMetrics().horizontalAdvance(text) > self.width() - 14:
            help_ = self.toolTip() or (self.parentWidget().toolTip() if self.parentWidget() else "")
            QtWidgets.QToolTip.showText(e.globalPos(), "\n".join(t for t in (text, help_) if t), self)
            return True
        if undo_is_for_the_file(self, e):
            e.ignore()
            return False
        return super().event(e)

    def put(self, text):
        """Show a value from the file without disturbing a field that is being typed in."""
        if self.hasFocus() and self.isModified():
            return
        if text == self.text():
            return self.settled()                               # else Redo brings back digits typed before this step of the file
        pos, whole = self.cursorPosition(), self.hasFocus() and all_selected(self)
        self.setText(text)
        self._shown, self._refused = text, False
        self.setCursorPosition(min(pos, len(text)) if self.hasFocus() else 0)
        if whole:
            self.selectAll()

    def _word(self):
        m = re.search(r"[A-Za-z_][\w.]*$", self.text()[: self.cursorPosition()])
        return m.group() if m else ""

    def _suggest(self, _=None):
        c, word = self._completer, self._word()
        if len(word) < 2:
            return c.popup().hide()
        c.setCompletionPrefix(word)
        if c.completionCount() == 0 or (c.completionCount() == 1 and c.currentCompletion() == word):
            return c.popup().hide()
        rect = self.cursorRect()
        rect.setWidth(max(180, c.popup().sizeHintForColumn(0) + 28))
        c.complete(rect)

    def _insert(self, name):
        word = self._word()
        self.setSelection(self.cursorPosition() - len(word), len(word))
        self.insert(name)                                       # as if typed, so that Undo takes it back here
        self._completer.popup().hide()

    def keyPressEvent(self, e):
        c = self._completer
        if c and c.popup().isVisible():
            if e.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab, Qt.Key.Key_Escape):
                return e.ignore()
            if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if c.popup().currentIndex().isValid():
                    return e.ignore()                       # the completer takes the chosen name
                c.popup().hide()
        super().keyPressEvent(e)

    def lines(self):
        return [self]


def successor(w):
    """The widget that stands for ``w`` now, when its form or its row was built again while an event was on its way to it. The
    names of the widgets around it tell the Q of one domain from the Q of the whole module."""
    names, panel = [], w
    while panel is not None and not isinstance(panel, FormPanel):
        names += [panel.objectName()] if ":" in panel.objectName() else []
        panel = panel.parentWidget()
    new = panel.page if panel is not None else None
    for name in reversed(names):                                # the old ones are there until Qt deletes them
        found = [x for x in new.findChildren(QtWidgets.QWidget, name) if x is not w] if new is not None else []
        new = found[-1] if found else None
    return new


class UnitButton(QtWidgets.QToolButton):
    """The unit beside a field, with a list of the common units for what the field measures. Each unit is offered with the
    number as it is, and under Convert with the number that keeps the size. ``picked(unit, convert)`` reports the choice."""
    picked = QtCore.Signal(str, bool)
    NONE = "none"                                               # shown for a parameter without a unit
    NARROW = 88                                                 # a unit that needs more is cut short in a narrow column

    def __init__(self, si, parent=None, step=False):
        """``step`` is for a difference between two temperatures, which cannot be in degrees that count from a zero."""
        super().__init__(parent)
        self.si, self.unit, self.numbers, self.free, self.step = si, "", [], False, step
        self.owner = self.typing = None                         # the line being typed in, and the texts that stand there
        self.lines, self._held = list, None                     # the lines that this unit is for, and the one that was left for it
        set_role(self, "unit")
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)          # Tab goes from number to number, a unit can also be typed
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.clicked.connect(self.open)
        self.show_unit("")

    def minimumSizeHint(self):
        size = super().minimumSizeHint()
        return QtCore.QSize(min(max(size.width(), 48), self.NARROW), size.height())

    def hold(self, line):
        """Whether a line that loses the focus to this button goes on being typed in: a click on its own unit is not the end of
        the number, which would go into the file before a unit is picked for it."""
        if any(own is line for own in self.lines()):
            self._held = line
            return True
        return False

    def mousePressEvent(self, e):
        """Give the focus back to the line the unit is for, and open the list. That happens on the press, as the number just typed
        in another field may change this form before the button is let go."""
        line, self._held = self._held, None
        if line is not None and isValid(line):
            line.setFocus(Qt.FocusReason.OtherFocusReason)
        if e.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(e)
        if self.isVisible():
            return self.open()
        new = successor(self)                                   # the form was built again just now, and its new button is not shown yet
        if new is not None and new.isEnabled():
            QtCore.QTimer.singleShot(0, new, new.open)

    def show_unit(self, unit, numbers=(), able=True, tip=""):
        """``numbers`` stand in the field now. ``able`` off is for a formula, whose units are written inside it."""
        listed = self._offered(unit)
        able = able and (self.free or bool(listed))
        self.unit, self.numbers = unit, list(numbers)
        shown = units.pretty(unit or self.si) or (self.NONE if able else "")
        self.setText(f"{shown} \u25be" if able else shown)
        self.setEnabled(able)
        other = units.pretty((listed[1:] or listed or ["mm"])[0])
        more = f"Click for other units, or type one after the number, as in 5 {other}." if able else \
            "A formula is worked out in SI units. Write units inside it, as in 2[mm]*n." if listed else ""
        self.setToolTip(tip or "\n".join(t for t in (shown, more) if t))       # the unit first, it may be cut short on the button

    def _offered(self, now=""):
        """The units of the list, the SI unit first, and the one in use if it is another."""
        si = self.si
        if self.free:                                           # the list that has the unit, so that GHz goes with Hz and not with 1/s
            si = next((u for _, u in (*PARAMETER_UNITS, *MORE_UNITS) if units.shown(now) in units.offered(u)), None) if now else ""
            if si is None:
                si = units.measure(units.dimension(now))[1] if units.dimension(now) else ""
        listed = [u for u in units.offered(si) if not (self.step and u in units.OFFSET_UNITS)]
        return listed if not now or units.shown(now) in listed else [*listed, units.shown(now)]

    def _add(self, menu, unit, numbers, now, convert):
        text = units.pretty(unit) if unit else self.NONE
        first = "" if self.free else next(iter(units.offered(self.si)), "")
        value = ", ".join(n for n in numbers if n)
        a = menu.addAction(text if not value else f"{value} {text}" if unit else f"{value}, no unit")
        a.setCheckable(not convert)
        a.setChecked(not convert and now is not None and unit == (units.shown(now) or first))
        a.triggered.connect(lambda _=False: self.picked.emit("" if unit == first else unit, convert))

    def choices(self):
        """The list for the unit and the numbers that stand in the field now, also those still being typed."""
        numbers, now = self.numbers, self.unit
        menu = QtWidgets.QMenu(self.owner() if self.owner else self)
        texts, si = self.typing() if self.typing else None, None if self.free else self.si
        if texts and any(texts):
            got = entry.standing(texts, si, now, len(self.lines()) < 2)
            if got is None:
                menu.addAction("A formula has its units written inside it, as in 2[mm]*n.").setEnabled(False)
                return menu
            numbers, now = got
        elif texts:
            numbers = []
        listed = self._offered(now)
        for u in ["", *listed] if self.free else listed:
            self._add(menu, u, numbers, now, False)
        fits, now = now is not None, now or ("" if self.free else self.si)
        others = [u for u in listed if fits and u != units.shown(now) and entry.convertible(now, u)]
        if any(numbers) and others:
            menu.addSeparator()
            sub = menu.addMenu("Convert, same size")
            for u in others:
                try:
                    self._add(sub, u, entry.change(numbers, now, u, True), now, True)
                except (ExprError, ArithmeticError, ValueError):
                    pass
        if self.free:
            menu.addSeparator()
            for kinds, into in ((PARAMETER_UNITS, menu), (MORE_UNITS, None)):
                into = into or menu.addMenu("More")
                for what, unit in kinds:
                    sub = into.addMenu(what)
                    for u in units.offered(unit):
                        self._add(sub, u, numbers, now, False)
        return menu

    def open(self):
        menu = self.choices()
        for m in (menu, *menu.findChildren(QtWidgets.QMenu)):
            m.installEventFilter(self)
        menu.aboutToHide.connect(lambda: QtCore.QTimer.singleShot(0, menu, menu.deleteLater))
        menu.popup(self.mapToGlobal(QtCore.QPoint(0, self.height())))
        return menu

    def eventFilter(self, menu, e):
        """On macOS Qt can make an open list the active window. The line being typed in would then lose the focus when the list
        closes, and its number would go into the file by itself. So the window stays the active one. A press on this button closes
        the list, and does not open it again. A table would close its open cell when this button gets the focus, so it is not told
        while the cell goes on being typed in."""
        if menu is self:
            return e.type() == QtCore.QEvent.Type.FocusIn and self._held is not None
        if e.type() == QtCore.QEvent.Type.WindowActivate:
            QtWidgets.QApplication.setActiveWindow(self.window())
        elif e.type() == QtCore.QEvent.Type.MouseButtonPress and self.rect().contains(self.mapFromGlobal(e.globalPosition().toPoint())):
            menu.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        return False


class Combo(QtWidgets.QComboBox):
    """A combo box that the mouse wheel leaves alone unless it has the focus, and that fits a narrow column."""
    committed = QtCore.Signal(object)

    def __init__(self, items=(), editable=False, blank=None, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(6)
        self.setMinimumWidth(64)                                # several of them share one row of a narrow column
        self.setEditable(editable)
        if blank is not None:
            self.addItem(blank, None)
        for it in items:
            it = it if isinstance(it, (list, tuple)) else (it, it)
            self.addItem(as_text(it[1]), it[0])
            if len(it) > 2 and it[2]:
                self.setItemData(self.count() - 1, it[2], Qt.ItemDataRole.ToolTipRole)
        self.activated.connect(lambda i: self.committed.emit(self.itemData(i) if self.itemData(i) is not None
                                                             or not self.isEditable() else self.itemText(i)))
        if editable:
            self.setInsertPolicy(QtWidgets.QComboBox.InsertPolicy.NoInsert)
            self.lineEdit().editingFinished.connect(lambda: self.committed.emit(self.currentText().strip()))

    def wheelEvent(self, e):
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()

    def put(self, value):
        """Select the item for a value; a value that is not listed gets an item of its own."""
        text = as_text(value)
        if self.isEditable():
            if not (self.hasFocus() and self.lineEdit().isModified()) and text != self.currentText():
                self.setEditText(text)
            return
        i = next((k for k in range(self.count()) if as_text(self.itemData(k)) == text), -1)
        if i < 0 and text:
            self.addItem(text, value)
            i = self.count() - 1
        if i != self.currentIndex():
            self.setCurrentIndex(i)

    def lines(self):
        return [self.lineEdit()] if self.isEditable() else []


class Flag(QtWidgets.QCheckBox):
    committed = QtCore.Signal(object)

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.clicked.connect(lambda on: self.committed.emit(bool(on)))

    def put(self, value):
        self.setChecked(value.strip().lower() in ("true", "yes", "on", "1") if isinstance(value, str) else bool(value))

    def lines(self):
        return []


class LongEdit(QtWidgets.QPlainTextEdit):
    """A few lines of free text, reported when the box loses focus."""
    committed = QtCore.Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTabChangesFocus(True)
        self.setFixedHeight(self.fontMetrics().lineSpacing() * 5 + 14)

    def put(self, text):
        text = text.strip()
        if text == self.toPlainText().strip() or (self.hasFocus() and self.document().isModified()):
            return
        self.setPlainText(text)
        self.document().setModified(False)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.document().setModified(False)
        self.committed.emit(self.toPlainText().strip())

    def lines(self):
        return []


class VectorEdit(QtWidgets.QWidget):
    """Expression fields side by side, one per axis. The first may also hold a word such as auto or none.
    With ``count`` 0 it is one line for a list of any length, written with commas."""
    committed = QtCore.Signal(object)

    def __init__(self, count, names=(), parent=None):
        super().__init__(parent)
        box = QtWidgets.QHBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        self.listed = count == 0
        self.fields = [ExprEdit(names) for _ in range(max(count, 1))]
        for f in self.fields:
            box.addWidget(f)
            f.committed.connect(self._finish)
        self.setFocusProxy(self.fields[0])

    def _finish(self, _=None):
        self.committed.emit(split_items(self.fields[0].text()) if self.listed else [g.text().strip() for g in self.fields])

    def put(self, value):
        texts = [as_text(v) for v in value] if isinstance(value, (list, tuple)) else [as_text(value)]
        if self.listed:
            return self.fields[0].put(", ".join(texts))
        for f, t in zip(self.fields, texts + [""] * len(self.fields)):
            f.put(t)

    def lines(self):
        return list(self.fields)


class NamesEdit(QtWidgets.QWidget):
    """A list of names as check boxes, or as one line of names with commas when no choices are known."""
    committed = QtCore.Signal(object)

    def __init__(self, choices=(), parent=None):
        super().__init__(parent)
        self.grid = QtWidgets.QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(10)
        self.grid.setVerticalSpacing(2)
        self.boxes, self.line = {}, None
        self.columns = 2 if max((len(str(c)) for c in choices), default=0) <= 9 else 1
        if choices:
            for name in choices:
                self._box(name)
        else:
            self.line = ExprEdit()
            self.grid.addWidget(self.line, 0, 0)
            self.line.committed.connect(lambda text: self.committed.emit([t.strip() for t in text.split(",") if t.strip()]))

    def _box(self, name):
        b = QtWidgets.QCheckBox(str(name))
        b.setObjectName(f"name:{name}")
        if b.minimumSizeHint().width() > 96:                    # a long name, or a very wide font
            b.setMinimumWidth(96)
            b.setToolTip(str(name))
        n = len(self.boxes)
        self.grid.addWidget(b, n // self.columns, n % self.columns)
        self.boxes[name] = b
        b.clicked.connect(lambda _=None: self.committed.emit(self.checked()))

    def checked(self):
        return [n for n, b in self.boxes.items() if b.isChecked()]

    def put(self, value):
        value = [value] if isinstance(value, str) else list(value or [])
        if self.line is not None:
            return self.line.put(", ".join(as_text(v) for v in value))
        for v in value:
            if v not in self.boxes:                             # a name the shape does not have is still shown
                self._box(v)
        for n, b in self.boxes.items():
            b.setChecked(n in value)

    def lines(self):
        return [self.line] if self.line is not None else []


class _CellLine(QtWidgets.QStyledItemDelegate):
    """The line in which a cell is typed. It keeps what is being typed in it, whatever happens to the table meanwhile, and goes
    along with its unit button and with Undo the way a field does."""

    def setEditorData(self, line, index):
        if not isinstance(line, QtWidgets.QLineEdit):
            return super().setEditorData(line, index)
        if line.isModified() or line.text() == as_text(index.data()):
            return
        whole = all_selected(line)
        super().setEditorData(line, index)
        if whole:                                               # the next number typed replaces this one
            line.selectAll()

    def eventFilter(self, line, e):
        if isinstance(line, QtWidgets.QLineEdit):
            to = QtWidgets.QApplication.focusWidget() if e.type() == QtCore.QEvent.Type.FocusOut else None
            if isinstance(to, UnitButton) and to.hold(line):
                return True
            if undo_is_for_the_file(line, e):
                e.ignore()
                return True
        return super().eventFilter(line, e)


class _Cells(QtWidgets.QTableWidget):
    """A table in which Tab goes from one cell that can be typed in to the next."""

    def _new(self):
        """The table in place of this one, when the text just handed over has built the form again."""
        new = successor(self.parentWidget()) if not self.isVisible() else None
        return new.table if isinstance(new, NameTable) else None

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        new = self._new()
        if new is not None:                                     # the click counts there
            new.setCurrentCell(self.currentRow(), self.currentColumn())

    def closeEditor(self, line, hint):
        """Tab goes on in the new table. This one would open its own next cell, and take the keyboard along when it is deleted."""
        new, hints = self._new(), QtWidgets.QAbstractItemDelegate.EndEditHint
        if new is None or hint not in (hints.EditNextItem, hints.EditPreviousItem):
            return super().closeEditor(line, hint)
        super().closeEditor(line, hints.NoHint)
        go = QtWidgets.QAbstractItemView.CursorAction
        to = new.moveCursor(go.MoveNext if hint == hints.EditNextItem else go.MovePrevious, Qt.KeyboardModifier.NoModifier)
        if to.isValid():
            QtCore.QTimer.singleShot(0, new, lambda: (new.setCurrentIndex(to), new.edit(to)))

    def moveCursor(self, action, modifiers):
        to, go = super().moveCursor(action, modifiers), QtWidgets.QAbstractItemView.CursorAction
        if action in (go.MoveNext, go.MovePrevious) and to.isValid():
            step, n, wide = 1 if action == go.MoveNext else -1, to.row() * self.columnCount() + to.column(), self.columnCount()
            while 0 <= n < self.rowCount() * wide:
                it = self.item(*divmod(n, wide))
                if it is not None and it.flags() & Qt.ItemFlag.ItemIsEditable:
                    return self.model().index(*divmod(n, wide))
                n += step
        return to


class NameTable(QtWidgets.QWidget):
    """A small table keyed by the name in its first column, with add and remove. A new row has no name until
    one is typed, and nothing is reported for it before that."""
    cell_edited = QtCore.Signal(str, int, str)                  # name, column, new text
    renamed = QtCore.Signal(str, str)                           # old name ('' for a new row), new name
    removed = QtCore.Signal(str)
    unit_picked = QtCore.Signal(str, str, bool)                 # name, unit, whether the number is converted
    LEAST = 62                                                  # the width that a column of numbers keeps in a narrow form

    def __init__(self, headers, parent=None, read_only=(), add_text="Add a row", remove_text="Remove", widths=None):
        """A column with the heading Unit holds the unit of the value before it, as a button with a list."""
        super().__init__(parent)
        self.unit_col = list(headers).index("Unit") if "Unit" in headers else None
        self.read_only, self._keys, self._filling = {*read_only, self.unit_col} - {None}, [], False
        widths = {**({self.unit_col: 74} if self.unit_col else {}), **(widths or {})}
        self.unit_width = widths.get(self.unit_col, 0)
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        self.quantities = lambda name, text: [text]             # the values in a cell that share its unit
        t = self.table = _Cells(0, len(headers))
        t.setItemDelegate(_CellLine(t))
        t.setHorizontalHeaderLabels(list(headers))
        t.verticalHeader().hide()
        t.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        t.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        t.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        t.setTabKeyNavigation(False)
        head = t.horizontalHeader()
        head.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        head.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Interactive)
        head.setHighlightSections(False)
        head.setMinimumSectionSize(36)
        self._fixed = {0, *widths}
        for col, width in {0: 96, **widths}.items():
            head.setSectionResizeMode(col, QtWidgets.QHeaderView.ResizeMode.Interactive)
            t.setColumnWidth(col, width)
        self._room()
        t.itemChanged.connect(self._changed)
        box.addWidget(t)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        self.add_button = self.remove_button = None
        if add_text:
            self.add_button = set_role(QtWidgets.QPushButton(add_text), "quiet")
            self.add_button.clicked.connect(self.add_row)
            row.addWidget(self.add_button)
        if remove_text:
            self.remove_button = set_role(QtWidgets.QPushButton(remove_text), "quiet")
            self.remove_button.clicked.connect(self.remove_current)
            row.addWidget(self.remove_button)
        row.addStretch(1)
        box.addLayout(row)
        self.problem, self._told, self._found = label("", "problem"), "", ""
        self.problem.hide()
        box.addWidget(self.problem)
        self._fit()

    def event(self, e):
        if e.type() in (QtCore.QEvent.Type.Show, QtCore.QEvent.Type.StyleChange, QtCore.QEvent.Type.FontChange) \
                and hasattr(self, "problem"):
            self._fit()
        return super().event(e)

    def _room(self):
        """The table needs its columns, and enough of the ones that stretch to read a number."""
        t = self.table
        t.setMinimumWidth(sum(t.columnWidth(c) if c in self._fixed else self.LEAST for c in range(t.columnCount())) + 2 * t.frameWidth())

    def names(self):
        return [k for k in self._keys if k]

    def _item(self, text, col):
        it = QtWidgets.QTableWidgetItem(text)
        if col in self.read_only:
            it.setFlags(Qt.ItemFlag.ItemIsEnabled)
        if col:
            it.setFont(style.mono_font())
        return it

    def _fit(self):
        """Make the table as high as its rows. The fonts and the header's padding come from the style sheet, which
        reaches the table only when it is shown, so this runs again then."""
        t, heads = self.table, self.table.horizontalHeader()
        t.ensurePolished()
        heads.ensurePolished()
        line = max(t.fontMetrics().lineSpacing(), QtGui.QFontMetrics(style.mono_font()).lineSpacing())
        t.verticalHeader().setDefaultSectionSize(line + 10)
        frame = t.contentsMargins()
        t.setFixedHeight(max(heads.sizeHint().height(), heads.minimumHeight(), 22) + t.rowCount() * (line + 10)
                         + max(frame.top() + frame.bottom(), 2 * t.frameWidth()) + 2)
        t.setVisible(t.rowCount() > 0)                          # an empty table is only its add button
        if self.remove_button is not None:
            self.remove_button.setVisible(t.rowCount() > 0)

    def set_rows(self, rows, tips=None):
        """Show rows of texts, the name first. Cells keep their place when only values changed."""
        rows = [tuple(as_text(c) for c in r) for r in rows]
        keys, t = [r[0] for r in rows], self.table
        at, col, old = t.currentRow(), t.currentColumn(), len(self._keys)
        key = self._keys[at] if 0 <= at < old else None
        self._filling = True
        try:
            if keys == self.names() and "" in self._keys and t.state() != t.State.EditingState:     # only the row without a name goes
                t.removeRow(self._keys.index(""))
                self._keys.remove("")
                self._fit()
            if keys != self.names():
                t.setRowCount(0)
                t.setRowCount(len(rows))
                self._keys = keys
                for r, row in enumerate(rows):
                    for c in range(t.columnCount()):
                        t.setItem(r, c, self._item(row[c] if c < len(row) else "", c))
                self._fit()
                if key is not None and (key in keys or len(keys) >= old):       # Tab goes on from the row that got its name
                    t.setCurrentCell(keys.index(key) if key in keys else min(at, len(keys) - 1), col)
            else:
                for r, row in enumerate(rows):
                    for c in range(t.columnCount()):
                        text = row[c] if c < len(row) else ""
                        if t.item(r, c).text() != text:
                            t.item(r, c).setText(text)
                ed = self._editor()
                if ed is not None and not ed.isModified():
                    forget_steps(ed)
            for r, key in enumerate(keys):
                for c in range(t.columnCount()):
                    t.item(r, c).setToolTip((tips or {}).get((key, c)) or (rows[r][c] if c < len(rows[r]) else ""))
        finally:
            self._filling = False

    def set_units(self, shown):
        """Fill the unit column from {name: (SI unit or None for any, unit, numbers, able, for a temperature difference)}. The
        row in which a number is being typed keeps the unit that this number is typed beside."""
        wide = self.unit_width
        for r, key in enumerate(self._keys):
            if key not in shown:
                self.table.removeCellWidget(r, self.unit_col)
                continue
            if self._typing(key) is not None and self._editor().isModified():
                continue
            si, unit, numbers, able, step = (*shown[key], False)[:5]
            b = self.table.cellWidget(r, self.unit_col)
            if not isinstance(b, UnitButton) or b.objectName() != f"unit:{key}":
                b = UnitButton(si or "")
                b.setObjectName(f"unit:{key}")
                b.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
                b.setProperty("place", "table")
                b.owner = lambda b=b: self._editor() or b
                b.typing = lambda key=key: self._typing(key)
                b.lines = lambda key=key: [] if self._typing(key) is None else [self._editor()]
                b.picked.connect(lambda to, convert, key=key: self._pick(key, to, convert))
                self.table.setCellWidget(r, self.unit_col, b)
                b.installEventFilter(b)                         # after the one of the table, so that it comes first
            b.si, b.free, b.step = si or "", si is None, step
            b.show_unit(unit, numbers, able)
            wide = max(wide, b.fontMetrics().horizontalAdvance(b.text()) + 12)
        self.table.setColumnWidth(self.unit_col, min(wide, 104))
        self._room()

    def _editor(self):
        """The line that is open for typing in the table, or None. One that was closed is there for a moment longer."""
        return next((e for e in self.table.viewport().findChildren(QtWidgets.QLineEdit) if e.isVisible()), None)

    def _typing(self, key):
        """The values of a row that is open for typing now, or None."""
        ed, now = self._editor(), self.table.currentIndex()
        open_ = ed is not None and 0 <= now.row() < len(self._keys) and self._keys[now.row()] == key
        return [t.strip() for t in self.quantities(key, ed.text())] if open_ and now.column() == self.unit_col - 1 else None

    def _pick(self, key, unit, convert):
        """A value that is still being typed takes the unit picked beside it, and is not written without one first."""
        ed = self._editor()
        if self._typing(key) is not None:
            self._filling = True
            self.table.commitData(ed)
            self.table.closeEditor(ed, QtWidgets.QAbstractItemDelegate.EndEditHint.NoHint)
            self._filling = False
        self.unit_picked.emit(key, unit, convert)

    def unit(self, key):
        """The unit that stands beside the value of a row, '' for a plain number."""
        b = self.table.cellWidget(self._keys.index(key), self.unit_col)
        return b.unit if isinstance(b, UnitButton) else ""

    def text(self, key, col):
        return self.table.item(self._keys.index(key), col).text().strip()

    def set_marks(self, marks):
        """Put a status mark in front of the named rows and clear the others."""
        self._filling = True
        for r, key in enumerate(self._keys):
            it = self.table.item(r, 0)
            if it is not None:
                it.setIcon(style.mark(marks[key]) if key in marks else QtGui.QIcon())
        self._filling = False

    def set_problem(self, message):
        """Tell why an edit was refused. It stands there until the file changes. None takes it away."""
        self._told = message or ""
        self._tell()

    def set_found(self, message):
        """Show what the check of the model found here. It comes a moment after an edit and leaves the other message alone."""
        self._found = message or ""
        self._tell()

    def _tell(self):
        text = "\n".join(t for t in (self._told, self._found) if t)
        self.problem.setText(text)
        self.problem.setVisible(bool(text))

    def add_row(self):
        """Open a new row for typing its name."""
        t = self.table
        if "" not in self._keys:
            self._filling = True
            t.insertRow(t.rowCount())
            for c in range(t.columnCount()):
                t.setItem(t.rowCount() - 1, c, self._item("", c))
            self._keys.append("")
            self._filling = False
            self._fit()
        r = self._keys.index("")
        t.setCurrentCell(r, 0)
        t.editItem(t.item(r, 0))

    def remove_current(self):
        r = self.table.currentRow()
        if not 0 <= r < len(self._keys):
            return
        key = self._keys[r]
        if key:
            return self.removed.emit(key)
        self._filling = True
        self.table.removeRow(r)
        del self._keys[r]
        self._filling = False
        self._fit()

    def _changed(self, item):
        if self._filling or not 0 <= item.row() < len(self._keys):
            return
        key, text = self._keys[item.row()], item.text().strip()
        if item.column() == 0:
            if text != key:
                self._filling = True
                item.setText(key)                               # the new name shows once the file has it
                self._filling = False
                if text:
                    self.renamed.emit(key, text)
        elif key:
            self.cell_edited.emit(key, item.column(), text)


class SpeciesEdit(QtWidgets.QWidget):
    """The species of a transport module: a name with its diffusivity, production rate and charge number."""
    committed = QtCore.Signal(object)
    KEYS = {1: "D", 3: "R", 4: "z"}                             # by column; the unit of D stands in column 2
    SI = {"D": "m2/s", "R": "mol/(m3 s)", "z": "1"}
    TIPS = {1: "Diffusivity", 3: "Production rate in mol/(m\u00b3\u00b7s), often a formula such as -k*c",
            4: "Charge number, for species that move in an electric field"}

    def __init__(self, parent=None):
        super().__init__(parent)
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.table = NameTable(("Species", "D", "Unit", "R", "z"), add_text="Add a species", widths={0: 64, 1: 66, 4: 32})
        for col, tip in self.TIPS.items():
            self.table.table.horizontalHeaderItem(col).setToolTip(tip)
        box.addWidget(self.table)
        self.value = {}
        self.table.cell_edited.connect(self._cell)
        self.table.unit_picked.connect(self._pick)
        self.table.renamed.connect(self._rename)
        self.table.removed.connect(lambda name: self.committed.emit({k: v for k, v in self.value.items() if k != name}))

    def put(self, value):
        value = value if isinstance(value, dict) else {}
        self.value = {str(k): (dict(v) if isinstance(v, dict) else {"D": v}) for k, v in value.items()}
        rows, shown = [], {}
        for k, v in self.value.items():
            d = as_text(v.get("D"))
            got = entry.shared([d], self.SI["D"])
            rows.append((k, got[0][0] if got else d, "", v.get("R", ""), v.get("z", "")))
            shown[k] = (self.SI["D"], got[1], got[0], True) if got else (self.SI["D"], "", [], bool(entry.split(d)))
        self.table.set_rows(rows)
        self.table.set_units(shown)

    def _cell(self, name, col, text):
        key = self.KEYS[col]
        if key == "D" and not text:
            self.table.set_problem(f"{name} needs a value for D. Use Remove to take it out.")
            return QtCore.QTimer.singleShot(0, self, lambda: self.put(self.value))
        self._set(name, key, entry.typed(text, self.SI[key], self.table.unit(name) if key == "D" else ""))

    def _pick(self, name, to, convert):
        text = self.table.text(name, 1)
        if not text:                                            # a cleared cell: the number in the file stays
            return self.put(self.value)
        try:
            new = entry.repick([text], self.SI["D"], self.table.unit(name), to, convert)
        except (ExprError, ArithmeticError, ValueError):
            return self.put(self.value)
        self._cell(name, 1, text) if new is None else self._set(name, "D", new[0])

    def _set(self, name, key, text):
        new = {k: dict(v) for k, v in self.value.items()}
        if text:
            new[name][key] = text
        else:
            new[name].pop(key, None)
        self.committed.emit(new)
        QtCore.QTimer.singleShot(0, self, lambda: self.put(self.value))     # the cell shows what was made of it once it is closed

    def _rename(self, old, name):
        if not is_name(name) or name in self.value or name in TAKEN:
            return self.table.set_problem("A species needs a name of its own made of letters, digits and underscores.")
        self.table.set_problem(None)
        if old:
            self.committed.emit({(name if k == old else k): v for k, v in self.value.items()})
        else:
            self.committed.emit({**self.value, name: {"D": "1e-9"}})

    def lines(self):
        return []


class TableEdit(QtWidgets.QWidget):
    """Names with a value each, such as a starting value per field. A value in brackets is a list."""
    committed = QtCore.Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.table = NameTable(("Name", "Value"))
        box.addWidget(self.table)
        self.value = {}
        self.table.cell_edited.connect(lambda name, col, text: self.committed.emit({**self.value, name: self.read(text)}))
        self.table.renamed.connect(self._rename)
        self.table.removed.connect(lambda name: self.committed.emit({k: v for k, v in self.value.items() if k != name}))

    @staticmethod
    def read(text):
        if text.startswith("{"):
            try:
                return yamlio.load(text)
            except Exception:                                   # noqa: BLE001
                return text
        return entry.typed(text) if split_list(text) is None else split_items(text)

    def put(self, value):
        self.value = dict(value) if isinstance(value, dict) else {}
        self.table.set_rows([(k, as_text(v)) for k, v in self.value.items()])

    def _rename(self, old, name):
        if name in self.value:
            return self.table.set_problem(f"There is a row named {name} already.")
        self.table.set_problem(None)
        self.committed.emit({(name if k == old else k): v for k, v in self.value.items()} if old
                            else {**self.value, name: "0"})

    def lines(self):
        return []


class ParamForm(QtWidgets.QWidget):
    """A compact two-column form built from a list of ``Param``: label, editor, unit and a short hint per setting.

    ``edited(key, value)`` fires when a finished edit really changed a value. Values are passed on as typed:
    text for expressions, a bool for a flag, a list for a vector, and None for a cleared field.
    ``options`` may name the choices of a setting: ``{key: [value, ...]}`` or ``{key: [(value, label, tip), ...]}``.
    ``dim`` is the number of space dimensions, which is how many fields a vector gets. ``hints`` off keeps
    the help in the tooltips only, for a form that repeats one help line many times."""
    edited = QtCore.Signal(str, object)
    SHORT = 52                                                  # help up to this length is also shown as a hint line

    def __init__(self, params, values, parent=None, names=None, domains=None, boundaries=None, dim=None, options=None,
                 hints=True):
        super().__init__(parent)
        self.hints = hints
        self.params = {p.name: p for p in params}
        self._values = dict(values or {})
        self._names, self._domains, self._boundaries = list(names or []), list(domains or []), list(boundaries or [])
        self._dim, self._options = dim, dict(options or {})
        self._waiting = set()                                   # emptied fields that a unit was picked for
        self.told = {}                                          # why a choice was refused, until the file changes
        self._editors, self._hints, self._problems, self._local, self._units = {}, {}, {}, {}, {}
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(3)
        grid.setColumnStretch(1, 1)
        for p in params:
            self._add_row(p)
        self.set_values(self._values)
        let_shrink(self)

    # ---- building
    def _add_row(self, p):
        grid, r = self.layout(), self.layout().rowCount()
        ed = self._editors[p.name] = self._editor(p)
        ed.setObjectName(f"field:{p.name}")
        for i, w in enumerate(ed.lines()):
            if w is not ed:
                w.setObjectName(f"field:{p.name}:{i}")
        ed.committed.connect(lambda raw, key=p.name: self._commit(key, raw))
        if isinstance(ed, (ExprEdit, VectorEdit)):
            for line in ed.lines():
                line.textChanged.connect(lambda text, key=p.name, line=line: self._back(key, text, line))
        unit = p.unit or ""
        hint = p.help if p.help and len(p.help) <= self.SHORT and self.hints else ""
        tip = p.help or ""
        if p.kind == "flag":
            grid.addWidget(ed, r, 0, 1, 3)
            span = (0, 3)
        elif p.kind in ("long", "species", "table"):
            grid.addWidget(self._label(p, tip, wide=True), r, 0, 1, 3)
            r += 1
            grid.addWidget(ed, r, 0, 1, 3)
            span, hint = (0, 3), p.help or ""
        else:
            grid.addWidget(self._label(p, tip), r, 0,
                           Qt.AlignmentFlag.AlignTop if p.kind == "names" else Qt.AlignmentFlag.AlignVCenter)
            if unit and p.kind in ("expr", "vector") and units.offered(unit):
                u = self._units[p.name] = UnitButton(unit, step=p.measure == "difference")
                u.setObjectName(f"unit:{p.name}")
                u.owner = lambda ed=ed, u=u: next((w for w in ed.lines() if w.hasFocus()), u)
                u.typing = lambda key=p.name: self._texts(key)
                u.lines = ed.lines
                u.picked.connect(lambda to, convert, key=p.name: self._pick(key, to, convert))
                n = len(ed.lines())                             # the unit gets the width it asks for, the numbers get the rest
                ed.setMinimumWidth(44 * n - 4)
                ed.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, ed.sizePolicy().verticalPolicy())
                if n > 2:                         # three numbers need the room that a longer unit below would take
                    row = QtWidgets.QHBoxLayout()
                    row.setSpacing(4)
                    row.addWidget(ed, 1)
                    row.addWidget(u)
                    grid.addLayout(row, r, 1, 1, 2)
                else:
                    grid.addWidget(ed, r, 1)
                    grid.addWidget(u, r, 2)
            else:
                grid.addWidget(ed, r, 1, 1, 2)
                hint = f"in {unit}. {hint}".strip() if unit else hint
            span = (1, 2)
        ed.setToolTip(tip)
        h = self._hints[p.name] = label(hint, "hint")
        grid.addWidget(h, r + 1, span[0], 1, span[1])           # in its place first, or it opens as a window for a moment
        h.setVisible(bool(hint))
        pr = self._problems[p.name] = label("", "problem")
        pr.setMinimumWidth(48)                                  # a formula without spaces is cut, the form keeps its width
        pr.setObjectName(f"problem:{p.name}")
        pr.hide()
        grid.addWidget(pr, r + 2, span[0], 1, span[1])

    def _label(self, p, tip, wide=False):
        w = label(p.label or p.name)
        w.setToolTip(tip)
        if not wide:
            w.setFixedWidth(LABEL_WIDTH)
        return w

    def choices(self, p):
        """What a choice, ``name`` or ``names`` setting may take, as (value, label, tip) rows. For names the
        setting's own name and help decide whether domains, boundaries or both are meant."""
        if p.name in self._options:
            rows = list(self._options[p.name])
        elif p.choices:
            rows = list(p.choices)
        else:
            text = f"{p.name} {p.label} {p.help}".lower()
            rows = []
            if "domain" in text or "region" in text or p.name == "on":
                rows += self._domains
            if "boundar" in text or "region" in text or p.name == "on":
                rows += self._boundaries
        return [tuple(r) if isinstance(r, (list, tuple)) else (r, r) for r in dict.fromkeys(rows)]

    def _editor(self, p):
        kind, default = p.kind, p.default
        if kind == "flag":
            return Flag(p.label or p.name)
        if kind == "choice":
            return Combo(self.choices(p), blank="not set" if p.optional and default in ("", None) else None)
        if kind == "name":
            rows = self.choices(p)
            ed = Combo(rows or self._names, editable=not rows,
                       blank="not set" if rows and p.optional and default in ("", None) else None)
            if ed.isEditable():
                ed.setCurrentIndex(-1)
                ed.lineEdit().setFont(style.mono_font())
                ed.lineEdit().setPlaceholderText(as_text(default))
            else:
                ed.setPlaceholderText(as_text(default) or "choose")
            return ed
        if kind == "names":
            rows = self.choices(p)
            return NamesEdit([r[0] for r in rows] if len(rows) <= 16 else [])
        if kind == "long":
            ed = LongEdit()
            ed.setPlaceholderText(as_text(default))
            return ed
        if kind == "species":
            return SpeciesEdit()
        if kind == "table":
            return TableEdit()
        if kind == "vector":
            given = self._values.get(p.name)
            axes = isinstance(default, (list, tuple)) or as_text(default).lower() in WORDS \
                or "coordinate" in (p.help or "").lower()
            ed = VectorEdit(max(self._dim or (len(default) if isinstance(default, (list, tuple)) else 3),
                                len(given) if isinstance(given, (list, tuple)) else 0) if axes else 0, self._names)
            holds = list(default) if isinstance(default, (list, tuple)) else [default]
            for f, d in zip(ed.fields, holds):
                f.setPlaceholderText(as_text(d) or ("a, b" if ed.listed else ""))
            return ed
        ed = ExprEdit(self._names if kind in ("expr", "int") else (), mono=kind != "text")
        ed.setPlaceholderText(as_text(default) or ("not set" if p.optional else ""))
        return ed

    # ---- values
    def editor(self, key):
        return self._editors[key]

    def value(self, key):
        return self._values.get(key)

    def set_values(self, values):
        """Show values from the file. A field that is being typed in keeps its text and its caret."""
        self._values = dict(values or {})
        for key in [k for k in self._local if not any(w.hasFocus() for w in self._editors[k].lines())]:
            self._local.pop(key)                                # what could not be used gives way to what the file has
            self.set_problem(key, None)
        for key, ed in self._editors.items():
            p, v = self.params[key], self._values.get(key)
            if isinstance(v, dict) and p.kind not in ("species", "table"):
                ed.put(as_text(v))                              # not something a field can hold: shown, not edited
                ed.setEnabled(False)
                ed.setToolTip("This value is edited in the text editor.")
                continue
            if not ed.isEnabled():
                ed.setEnabled(True)
                ed.setToolTip(p.help or "")
            if key in self._units:
                self._show(key)
            elif p.kind == "flag":
                ed.put(p.default if v is None else v)
            elif p.kind in ("choice", "name"):
                ed.put(p.default if v in (None, "") else v)
            elif p.kind in ("names", "species", "vector", "table"):
                ed.put(v)
            else:
                ed.put(as_text(v))

    def _show(self, key):
        """Show a value with a unit: the number in the field and the unit beside it. Anything that is not one number, or
        several in one unit, is shown as it stands in the file."""
        p, v, ed, u = self.params[key], self._values.get(key), self._editors[key], self._units[key]
        if any(f.hasFocus() and f.isModified() for f in ed.lines()):
            return                                              # the number being typed keeps the unit it is typed beside
        texts = [as_text(x) for x in v] if isinstance(v, (list, tuple)) and p.kind == "vector" else [as_text(v)]
        got = entry.shared(texts, p.unit)
        if not any(texts):                                      # a unit picked for a blank field waits for its number
            unit = u.unit if u.isEnabled() else ""
            self._defaults(p, unit)
            u.show_unit(unit)
        elif got:
            texts = got[0]
            u.show_unit(got[1], texts)
        elif any(entry.split(t) is None for t in texts if t):
            u.show_unit("", able=False)
        else:                                                   # 25[kg] for a length, or 1[mm] beside 2[cm]
            u.show_unit("", tip="These have different units, so each is shown with its own. Pick one for all of them."
                        if len(texts) > 1 else f"This unit does not fit. Pick one for {in_a_sentence(p.label)}.")
        ed.put(texts if p.kind == "vector" else texts[0])

    def _defaults(self, p, unit):
        """The value a blank field stands for, in grey and in the unit beside the field."""
        lines = self._editors[p.name].lines()
        holds = [as_text(d) for d in (p.default if isinstance(p.default, (list, tuple)) else [p.default])]
        got = entry.shared(holds, p.unit)
        if got and any(got[0]):
            try:
                holds = entry.change(got[0], got[1] or p.unit, unit or p.unit, (got[1] or "") != unit)
            except (ExprError, ArithmeticError, ValueError):
                pass
        for f, d in zip(lines, holds):
            if d:
                f.setPlaceholderText(d)

    def _pick(self, key, to, convert):
        """A unit was chosen from the list beside a field: write the number that stands there now in that unit."""
        p, ed, u, texts = self.params[key], self._editors[key], self._units[key], self._texts(key)
        if not any(texts):
            u.show_unit(to)
            for f in ed.lines():
                f._shown = None                                 # the number the file has stood in another unit
            self._waiting.add(key)
            return self._defaults(p, to)
        try:
            new = entry.repick(texts, p.unit, u.unit, to, convert, len(ed.lines()) == 1)
        except (ExprError, ArithmeticError, ValueError):
            return
        for f in ed.lines():
            f.settled()
        if new is not None:                                     # else a formula was typed just now
            texts = new
            u.show_unit(to)
        self._commit(key, texts if p.kind == "vector" else texts[0])

    def _texts(self, key):
        """What stands in the field of a setting with a unit, a text for each number."""
        p, ed = self.params[key], self._editors[key]
        if p.kind == "vector" and ed.listed:
            return [as_text(t) for t in split_items(ed.fields[0].text())] or [""]
        return [f.text().strip() for f in ed.lines()]

    def _canon(self, p, v):
        """A value in a form that compares equal however it was written."""
        if p.kind == "flag":
            v = p.default if v is None else v
            return v.strip().lower() in ("true", "yes", "on", "1") if isinstance(v, str) else bool(v)
        if p.kind in ("choice", "name"):
            return as_text(p.default if v in (None, "") else v)
        if p.kind == "species":
            return {str(k): {a: as_text(b) for a, b in (x if isinstance(x, dict) else {"D": x}).items()}
                    for k, x in (v or {}).items()} or None
        if p.kind == "table":
            return {str(k): as_text(x) for k, x in (v if isinstance(v, dict) else {}).items()} or None
        if isinstance(v, (list, tuple)):
            texts = [as_text(x).strip() for x in v]
            while p.kind == "vector" and texts and not texts[-1]:
                texts.pop()
            return entry.neat(texts) or None
        return entry.neat([as_text(v)])[0] or None

    def _parse(self, p, raw):
        """What a finished edit means: the value to write, or None for a cleared field."""
        if p.kind == "flag":
            return bool(raw)
        if p.kind in ("species", "table"):
            return raw or None
        now = self._units[p.name].unit if p.name in self._units else ""
        if p.kind == "vector" and self._editors[p.name].listed:
            if p.name in self._units:                           # a list may hold plain numbers, which stay numbers
                raw = entry.neat(entry.typed_together([as_text(t) for t in raw], p.unit, now))
                raw = split_items(", ".join(raw))
            return list(raw) or None
        if p.kind in ("vector", "names"):
            texts = [as_text(t).strip() for t in raw]
            if not any(texts):
                return None
            if p.kind == "vector" and not any(texts[1:]) and not isinstance(p.default, (list, tuple)) \
                    and texts[0].lower() in WORDS:
                return texts[0].lower()
            return entry.neat([entry.typed(t, p.unit, now) for t in texts]) if p.kind == "vector" else texts
        text = as_text(raw).strip()
        if not text:
            return None
        if p.kind == "int" or (p.kind == "choice" and isinstance(p.default, int) and not isinstance(p.default, bool)):
            try:
                return int(text)
            except ValueError:
                if p.kind == "int" and not re.search(r"[A-Za-z_]", text):      # a parameter name may stand for a count
                    raise ExprError("Type a whole number.") from None
        if p.kind == "expr" and split_list(text) is not None:
            return split_list(text)
        return entry.typed(text, p.unit or None, now) if p.kind == "expr" else text

    def _commit(self, key, raw):
        p = self.params[key]
        self._waiting.discard(key)
        try:
            new = self._parse(p, raw)
        except ExprError as exc:
            self._local[key] = str(exc)
            if isinstance(self._editors[key], ExprEdit):
                self._editors[key].refused(as_text(self._values.get(key)))
            return self.set_problem(key, str(exc))
        if key in self._local:
            self._local.pop(key)
            self.set_problem(key, None)
        if self._canon(p, new) != self._canon(p, self._values.get(key)):
            if new is None:
                self._values.pop(key, None)
            else:
                self._values[key] = new
            self.edited.emit(key, new)
        if key in self._units:
            self._show(key)

    def _back(self, key, text, line):
        """A text that could not be used was undone, or an emptied field: it shows what the file has again, with its unit."""
        if key in self._local and text == as_text(self._values.get(key)):
            self._local.pop(key)
            self.set_problem(key, None)
            line._shown, line._refused = text, False
        if key in self._waiting and text and not line.isUndoAvailable():
            self._waiting.discard(key)
            self._show(key)

    # ---- problems
    def set_problem(self, key, message):
        """Mark the field of ``key`` as faulty and show the message under it. None clears the mark."""
        if key not in self._editors:
            return
        for w in self._editors[key].lines():
            state = "true" if message else "false"
            if w.property("problem") != state and (message or w.property("problem") is not None):
                w.setProperty("problem", state)
                repolish(w)
        pr = self._problems[key]
        pr.setText(message or "")
        pr.setToolTip(message or "")
        pr.setVisible(bool(message))

    def unused(self):
        """The texts that could not be used, as {name of the setting: message}."""
        return dict(self._local)

    def mark_local(self):
        """Mark the fields with a text that could not be used or a choice that was refused. The file knows nothing of them."""
        for key, message in {**self.told, **self._local}.items():
            self.set_problem(key, message)

    def problem(self, key):
        return self._problems[key].text()


class Page(QtWidgets.QWidget):
    """One built form: a column of headings, hints, forms and buttons."""

    def __init__(self):
        super().__init__()
        self.box = QtWidgets.QVBoxLayout(self)
        self.box.setContentsMargins(12, 10, 12, 14)
        self.box.setSpacing(6)
        self.title = self.general = None

    def add(self, widget):
        self.box.addWidget(widget)
        return widget

    def heading(self, text, sub=""):
        self.title = self.add(label(text, "heading"))
        if sub:
            self.add(label(sub, "hint"))
        self.general = self.add(label("", "problem"))
        self.general.setObjectName("problem:general")
        self.general.hide()
        return self.title

    def section(self, text):
        self.box.addSpacing(8)
        return self.add(label(text, "section"))

    def hint(self, text):
        return self.add(label(text, "hint"))

    def mono(self, text):
        w = self.add(label(text))
        w.setFont(style.mono_font())
        w.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        return w

    def row(self, *widgets, stretch=None):
        lay = QtWidgets.QHBoxLayout()
        lay.setSpacing(6)
        for i, w in enumerate(widgets):
            lay.addWidget(w, 1 if i == stretch else 0)
        if stretch is None:
            lay.addStretch(1)
        self.box.addLayout(lay)
        return lay

    def button(self, text, slot, role=None, name=None):
        b = QtWidgets.QPushButton(text)
        if role:
            set_role(b, role)
        b.setObjectName(name or f"button:{text}")
        b.clicked.connect(lambda _=False: slot())
        self.row(b)
        return b

    def set_general(self, messages):
        if self.general is not None:
            self.general.setText("\n".join(messages))
            self.general.setVisible(bool(messages))


def settings(document):
    """Every setting the forms of this model show, as {text: (path of the tree node, key)}, for a search by name.
    The text is where the setting stands, its label and the name it has in the file."""
    s, out = schema(), {}

    def params(node):
        entry = document.get(node.path) if node.path else document.spec
        entry = entry if isinstance(entry, dict) else {}
        if node.kind == "model":
            return s.TOP
        if node.kind == "parameters":
            return [Param(as_text(k), as_text(k), "") for k in entry]
        if node.kind == "geometry":
            return s.geometry_params(entry["template"]) if "template" in entry else \
                [Param(as_text(k), as_text(k), "") for k in entry.get("params") or {}]
        if node.kind == "material":
            return s.MATERIAL
        if node.kind == "physics":
            return [p for p in s.physics_params(entry.get("type")) if p.name not in ("type", "boundaries", "per_domain", "initial")]
        if node.kind == "boundary":
            of = as_text(document.get(node.path[:2] + ("type",)))
            return next((b.params for b in s.bc_types(of) if b.name == entry.get("type")), [])
        if node.kind == "mesh":
            return [p for p in s.MESH if p.name != "refine"]
        if node.kind in ("study", "step") and "steps" not in entry:
            return s.study_params(entry.get("type", "stationary"))
        if node.kind == "output":
            return s.output_params(entry.get("kind", "average"))
        if node.kind == "plot":
            return s.plot_params(entry.get("kind", "auto"))
        return [p for p in s.SWEEP if p.name != "parameters"] if node.kind == "sweep" else []

    todo = [(document.nodes(), "")]
    while todo:
        node, lead = todo.pop()
        here = f"{lead}{node.label}" if node.path else ""
        if here:
            out[here] = (node.path, None)
        try:
            found = list(params(node))
        except Exception:                                       # noqa: BLE001  (odd text in the file)
            found = []
        for p in found:
            text = p.label if not p.label or p.label == p.name else f"{p.label} ({p.name})"
            out[f"{here or 'Model'} > {text or p.name}"] = (node.path, p.name)
        todo += [(c, f"{here} > " if here else "") for c in node.children]
    return out


class FormPanel(QtWidgets.QScrollArea):
    """The settings form in the middle column. It shows the node selected in the tree, refreshes when the file
    changes and writes every finished edit into the file text as one Undo step."""
    NARROW, WIDE = 300, 392                                     # how narrow the column can get: as the form needs, between these

    def __init__(self, document, parent=None):
        super().__init__(parent)
        self.document = document
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumWidth(self.NARROW)
        self._host = QtWidgets.QWidget()
        self._box = QtWidgets.QVBoxLayout(self._host)
        self._box.setContentsMargins(0, 0, 0, 0)
        self.setWidget(self._host)
        self.page, self.error, self.kind = None, None, "model"
        self._path, self._quiet, self._signature = (), 0, None
        self._targets, self._tables, self._refreshers, self._parts, self._own = {}, set(), [], [], None
        document.selected.connect(self.show_node)
        document.changed.connect(self._on_changed)
        document.problems_changed.connect(self._show_problems)
        self.show_node(tuple(getattr(document, "selection", ()) or ()))

    def eventFilter(self, w, e):
        """The column cannot get narrower than the form in it, which would cut its right edge."""
        if w is self.widget() and e.type() == QtCore.QEvent.Type.LayoutRequest:
            need = w.minimumSizeHint().width() + self.verticalScrollBar().sizeHint().width() + 2 * self.frameWidth()
            self.setMinimumWidth(min(max(need, self.NARROW), self.WIDE))
        return super().eventFilter(w, e)

    # ---- following the document
    def show_node(self, path):
        """Build the form of the node at ``path``."""
        self._path = tuple(path or ())
        self._rebuild(keep_place=False)

    def focus_setting(self, key):
        """Put the cursor into the field of one setting and bring it into view. False when the form has no such field."""
        if self.page is None or not key:
            return False
        for table in self.page.findChildren(NameTable):         # named values stand in rows, not in fields
            if key in table.names():
                table.table.setCurrentCell(table.names().index(key), 1)
                table.table.scrollToTop()                       # it is as high as its rows, so nothing should move
                table.table.setFocus(Qt.FocusReason.ShortcutFocusReason)
                return True
        path = self.document.selection
        name = f"material:{path[-1]}" if key == "base" and path else f"field:{key}"
        field = self.page.findChild(QtWidgets.QWidget, name)
        if field is None:
            return False
        inner = field if field.focusPolicy() != Qt.FocusPolicy.NoFocus else \
            next((w for w in field.findChildren(QtWidgets.QWidget) if w.focusPolicy() != Qt.FocusPolicy.NoFocus), field)
        inner.setFocus(Qt.FocusReason.ShortcutFocusReason)
        QtCore.QTimer.singleShot(0, field, lambda: self.ensureWidgetVisible(field, 0, 60))
        return True

    def _on_changed(self):
        if self._quiet or self.page is None:
            return
        if self._sig() != self._signature:
            return self._rebuild()
        for part in (*self.page.findChildren(NameTable), *self.page.findChildren(ParamForm)):
            part.set_problem(None) if isinstance(part, NameTable) else part.told.clear()
        for fn in self._refreshers:
            fn()
        self._show_problems()

    def _sig(self):
        doc = self.document
        if getattr(doc, "spec", MISSING) is None:
            return None
        return (self._path, tuple(self._domains()), tuple(self._boundaries()), *(repr(p()) for p in self._parts))

    def _rebuild(self, keep_place=True):
        focus = self._focus_key() if keep_place else None
        place = self.verticalScrollBar().value() if keep_place else 0
        old, self.page = self.page, None
        if old is not None:                                     # an edit still open in the old form is written as it goes
            self._box.removeWidget(old)
            old.hide()
            old.deleteLater()
        self._targets, self._tables, self._refreshers, self._parts, self._own = {}, set(), [], [], None
        page, self.error = Page(), None
        try:
            self._build(page)
        except Exception as exc:                                # noqa: BLE001
            self.error = exc
            page = Page()
            page.heading("Settings")
            page.hint(f"This form could not be built: {exc}. The entry can still be edited in the text editor.")
            self._refreshers, self._parts, self._targets = [], [], {}
        page.box.addStretch(1)
        let_shrink(page)
        self.page = page
        self._box.addWidget(page)
        self._signature = self._sig()
        if focus:
            self._restore_focus(focus)
        if place:
            self.verticalScrollBar().setValue(place)
            QtCore.QTimer.singleShot(0, self, lambda: self.verticalScrollBar().setValue(place))
        self._show_problems()

    def typing(self):
        """Whether something in this form is half typed."""
        w = QtWidgets.QApplication.focusWidget()
        return w is not None and self.isAncestorOf(w) and (isinstance(w, QtWidgets.QLineEdit) and w.isModified()
                                                           or isinstance(w, LongEdit) and w.document().isModified())

    def refused(self):
        """What to say of a text that stands in this form and could not be used, or ''."""
        forms = self.page.findChildren(ParamForm) if self.page is not None else []
        return next((f"{f.params[k].label}: {message}" for f in forms for k, message in f.unused().items()), "")

    def flush(self):
        """Hand over a number that is still being typed, as leaving its field would, before the file is saved, checked or run."""
        w, page = QtWidgets.QApplication.focusWidget(), self.page
        kinds = (QtWidgets.QLineEdit, QtWidgets.QPlainTextEdit, Combo)
        if page is None or w is None or not page.isAncestorOf(w) or not isinstance(w, kinds):
            return
        key, pos = self._focus_key(), w.cursorPosition() if isinstance(w, QtWidgets.QLineEdit) else 0
        w.clearFocus()
        if QtWidgets.QApplication.focusWidget() is None:
            self._restore_focus(key)
        table = QtWidgets.QApplication.focusWidget()
        if isinstance(table, _Cells) and w is not table and table.currentIndex().isValid():     # the cell goes on being typed in
            table.edit(table.currentIndex())
            line = QtWidgets.QApplication.focusWidget()
            if isinstance(line, QtWidgets.QLineEdit):
                line.setCursorPosition(min(pos, len(line.text())))

    def _focus_key(self):
        """Where the cursor is: the names of the widgets around it, and its place in the line or the table."""
        w = QtWidgets.QApplication.focusWidget()
        if w is None or self.page is None or not self.page.isAncestorOf(w):
            return None
        chain, cur, place = [], w, None
        if isinstance(w, QtWidgets.QLineEdit):
            fresh = isinstance(w, ExprEdit) and not w.entered   # it is on its way in, and its text is not selected yet
            place = (0, len(w.text())) if fresh else (w.cursorPosition(), 0) if not w.hasSelectedText() else \
                (w.selectionStart(), len(w.selectedText()))
        while cur is not None and cur is not self.page:
            if ":" in cur.objectName():
                chain.append(cur.objectName())
            if isinstance(cur, NameTable):
                place = cur.table.currentRow(), cur.table.currentColumn()
            cur = cur.parentWidget()
        return chain[::-1], place

    def _restore_focus(self, key):
        chain, place = key
        cur = self.page
        for name in chain:
            cur = cur.findChild(QtWidgets.QWidget, name) if cur is not None else None
        if cur is None or cur is self.page:
            return
        table = cur if isinstance(cur, NameTable) else cur.findChild(NameTable)
        if table is not None:
            table.table.setCurrentCell(*(place or (-1, -1)))
            return table.table.setFocus()
        cur.setFocus()
        if place is not None and isinstance(cur, QtWidgets.QLineEdit):
            start, n = min(place[0], len(cur.text())), place[1]
            cur.setSelection(start, n) if n else cur.setCursorPosition(start)
            if isinstance(cur, ExprEdit):
                cur.entered = True

    def _show_problems(self):
        """Put each problem of this node under the field at its path, and the rest under the heading."""
        if self.page is None:
            return
        for fn in self._targets.values():
            fn(None)
        for form in self.page.findChildren(ParamForm):
            form.mark_local()
        try:
            problems = list(self.document.problems_at(self._path))
        except Exception:                                       # noqa: BLE001
            problems = []
        found, general = {}, []
        for p in problems:
            where = tuple(p.path)
            if self._own is not None and not self._own(where):
                continue
            for n in range(len(where), len(self._path) - 1, -1):
                if where[:n] in self._targets:
                    text = f"{where[n]}: {p.message}" if where[:n] in self._tables and n < len(where) else p.message
                    found.setdefault(where[:n], []).append(text)
                    break
            else:
                general.append(p.message)
        for key, texts in found.items():
            self._targets[key]("\n".join(dict.fromkeys(texts)))
        self.page.set_general(list(dict.fromkeys(general))[:4])

    # ---- reading the document
    def _get(self, path, default=None):
        v = self.document.get(tuple(path), MISSING)
        return default if v is MISSING or v is None else v

    def _has(self, path):
        return self.document.get(tuple(path), MISSING) is not MISSING

    def _list(self, name):
        try:
            return list(getattr(self.document, name)() or [])
        except Exception:                                       # noqa: BLE001
            return []

    def _domains(self):
        return self._list("domains")

    def _boundaries(self):
        return self._list("boundaries")

    def _names(self):
        return self._list("names")

    def _node(self, path):
        try:
            todo = [self.document.nodes()]
        except Exception:                                       # noqa: BLE001
            return None
        while todo:
            n = todo.pop()
            if tuple(n.path) == path:
                return n
            todo.extend(n.children)
        return None

    def _dim(self):
        geo = self._get(("geometry",), {})
        if not isinstance(geo, dict):
            return None
        if geo.get("template") in TEMPLATES:
            return {"1D": 1, "2D": 2, "Axisymmetric": 2, "3D": 3}.get(TEMPLATES[geo["template"]].group)
        if "shapes" in geo:
            try:
                return int(geo.get("dim", 2))
            except (TypeError, ValueError):
                return None
        return 3 if "step" in geo else (2 if not geo else None)

    def _table(self):
        """Names that stand for plain numbers: the parameters and the dimensions of the shape."""
        geo = self._get(("geometry",), {})
        geo = geo if isinstance(geo, dict) else {}
        given = geo.get("params") or {}
        t = TEMPLATES.get(geo.get("template", "rectangle" if not geo else None))
        dims = {k: given.get(k, d) for k, (d, _) in t.params.items()} if t else dict(given)
        params = self._get(("parameters",), {})
        params = params if isinstance(params, dict) else {}
        return {**params, **{k: v for k, v in dims.items() if as_text(v).strip() != k or k not in params}}

    def _physics_names(self):
        return [as_text(p.get("name") or p.get("type")) for p in self._get(("physics",), []) if isinstance(p, dict)]

    def _quantities(self):
        """Solved fields and derived quantities, the fields first."""
        if hasattr(self.document, "quantities"):
            return self._list("quantities")
        skip = set(self._table()) | set(CONSTANTS)
        return [n for n in self._names() if n not in skip]

    def _first_field(self):
        return next(iter(self._quantities()), "1")

    # ---- writing
    def _try(self, fn, *args):
        try:
            return fn(*args) is not False                       # the document says why under Problems when it refuses
        except Exception as exc:                                # noqa: BLE001
            if self.page is not None:
                self.page.set_general([f"That could not be written: {exc}"])
            return False

    def _write(self, path, value):
        """One finished edit: the value goes into the file, and None takes the key out."""
        path = tuple(path)
        if value is None:
            return not self._has(path) or self._try(self.document.remove, path)
        return self._try(self.document.set, path, value)

    @contextmanager
    def _one_step(self, text):
        """Several writes that undo as one."""
        stack = getattr(self.document, "undo_stack", None)
        self._quiet += 1
        if stack is not None:
            stack.beginMacro(text)
        try:
            yield
        finally:
            if stack is not None:
                stack.endMacro()
            self._quiet -= 1
            self._on_changed()

    def _remove_tidy(self, path, floor):
        """Take a key out, and then every parent above ``floor`` that is left empty."""
        path = tuple(path)
        with self._one_step("Remove a setting"):
            self._write(path, None)
            while len(path) - 1 > floor and self._get(path[:-1], MISSING) in ({}, [], MISSING):
                path = path[:-1]
                self._write(path, None)

    def _rename_key(self, path, new):
        """Rewrite only the key of an entry, so that its value, its place and its comment stay as they are."""
        doc, old, path = self.document, str(path[-1]), tuple(path)
        try:
            span = doc.span(path)
        except Exception:                                       # noqa: BLE001
            span = None
        if span:
            lines = doc.text.split("\n")
            pat = re.compile(r"(?<![\w.\-'\"])(['\"]?)" + re.escape(old) + r"\1(?=\s*:(\s|$))")
            if 0 <= span[0] < len(lines) and len(pat.findall(lines[span[0]])) == 1:
                lines[span[0]] = pat.sub(lambda m: new, lines[span[0]], count=1)
                text = "\n".join(lines)
                try:
                    parent = yamlio.load(text)
                    for k in path[:-1]:
                        parent = parent[k]
                    fine = new in parent and old not in parent
                except Exception:                               # noqa: BLE001
                    fine = False
                if fine:
                    return self._try(doc.set_text, text)
        parent = self._get(path[:-1])
        if not isinstance(parent, dict) or old not in parent:
            return False
        return self._try(doc.set, path[:-1], {(new if k == old else k): v for k, v in parent.items()})

    def _write_diff(self, path, old, new):
        """Write a changed mapping as its smallest edits: one renamed key, or the entries that differ."""
        if not (isinstance(old, dict) and isinstance(new, dict)) or not self._has(path):
            return self._write(path, new)
        gone, come = [k for k in old if k not in new], [k for k in new if k not in old]
        if len(gone) == 1 and len(come) == 1 and as_text(old[gone[0]]) == as_text(new[come[0]]):
            return self._rename_key((*path, gone[0]), come[0])
        todo = [((*path, k), None, None) for k in gone] + [((*path, k), old.get(k), new[k]) for k in new
                                                            if as_text(old.get(k, MISSING)) != as_text(new[k])]
        if len(todo) == 1:
            return self._write(todo[0][0], None) if todo[0][2] is None else self._write_diff(*todo[0])
        with self._one_step("Edit"):
            for p, a, b in todo:
                self._write(p, b) if b is None else self._write_diff(p, a, b)

    def _add(self, path, value, select=True):
        """Add an entry and show its form."""
        path = tuple(path)
        if self._try(self.document.set, path, value) and select:
            self.document.select(path)

    def _fresh(self, stem, taken):
        n = 1
        while f"{stem}{n}" in taken:
            n += 1
        return f"{stem}{n}"

    # ---- parts shared by the forms
    def _form(self, page, params, base, name, values=None, options=None, write=None, where=None, special=None,
              hints=True):
        """A ParamForm over the mapping at ``base``. Edits go to ``base + (key,)``, unless ``write`` takes them
        all or ``special`` has a writer for that key."""
        base = tuple(base)
        where = where or (lambda key: (*base, key))
        read = values or (lambda: self._get(base, {}) if isinstance(self._get(base, {}), dict) else {})
        form = ParamForm(params, read(), names=self._names(), domains=self._domains(), boundaries=self._boundaries(),
                         dim=self._dim(), options=options, hints=hints)
        form.setObjectName(f"form:{name}")
        nested = {p.name for p in params if p.kind in ("table", "species")}

        def put(key, value):
            if key in (special or {}):
                return special[key](value)
            if key in nested and value is not None:
                return self._write_diff(where(key), self._get(where(key)), value)
            return self._write(where(key), value)
        form.edited.connect(write or put)
        self._refreshers.append(lambda: form.set_values(read()))
        for p in params:
            self._targets[where(p.name)] = lambda message, key=p.name: form.set_problem(key, message)
        self._parts.append(lambda: [p.name for p in params])
        page.add(form)
        return form

    def _off(self, page, path, kind):
        """For a section that is not in the file: one line on what that means and a button that adds it."""
        self._parts.append(lambda: self._get(path, MISSING) is MISSING)
        if self._get(path, MISSING) is not MISSING:
            return False
        _, _, missing, entry = SECTIONS[kind]
        page.hint(missing)
        page.button("Add to the model", lambda: self._write(path, entry), "primary", "button:add")
        return True

    def _adder(self, page, text, rows, add, name):
        """A combo of choices with a button beside it that adds the chosen one."""
        combo = Combo(rows)
        combo.setObjectName(f"choose:{name}")
        b = QtWidgets.QPushButton(text)
        b.setObjectName(f"button:{name}")
        if text == "Add to the model":
            set_role(b, "primary")
        b.clicked.connect(lambda _=False: combo.count() and add(combo.currentData()))
        page.row(combo, b, stretch=0)
        return combo, b

    def _typed(self, page, base, key, kinds, default, params_of, text, name):
        """A form whose first setting picks a type and whose other settings belong to that type. Changing the
        type also takes out the settings that the new type does not have."""
        def of(kind):
            try:
                return list(params_of(kind) or [])
            except Exception:                                   # noqa: BLE001
                return []
        cur = as_text(self._get((*base, key), default))
        given = of(cur)
        first = next((p for p in given if p.name == key), None)
        first = Param(key, first.label if first else text, default, "", first.help if first else "", kind="choice")
        rest = [p for p in given if p.name != key]

        def change(value):
            keep = {p.name for p in of(as_text(value))}
            drop = [p.name for p in rest if p.name not in keep and self._has((*base, p.name))]
            fill = {}                                           # what the new type cannot do without
            if any(p.name == "at" for p in of(as_text(value))) and not self._has((*base, "at")):
                fill["at"] = ["0"] * (self._dim() or 2)
            if base[0] == "outputs" and value == "inflow" and self._boundaries() \
                    and self._get((*base, "on")) not in self._boundaries():
                fill["on"] = self._boundaries()[0]
            with self._one_step("Change the type"):
                self._write((*base, key), value)
                for d in drop:
                    self._write((*base, d), None)
                for k, v in fill.items():
                    self._write((*base, k), v)
        self._parts.append(lambda: self._get((*base, key), default))
        options = {key: [(k, v, "") for k, v in kinds.items()], **self._choices(base, cur)}
        return self._form(page, [first, *rest], base, name, options=options, special={key: change})

    def _choices(self, base, kind):
        """Choices for settings whose names are not domains or boundaries."""
        outputs = list(self._get(("outputs",), {}) or {})
        if base[0] == "study":
            return {"physics": self._physics_names()}
        if base[0] == "plots" and kind == "history":
            return {"names": outputs, "expr": outputs}
        if base[0] == "outputs" and kind == "inflow" and self._quantities():
            return {"expr": self._quantities()}
        return {}

    # ---- the forms, one per node kind
    def _build(self, page):
        doc, path = self.document, self._path
        if getattr(doc, "spec", MISSING) is None:
            page.heading("Model file")
            page.hint("The model file cannot be read at the moment. Fix the marked line in the text editor "
                      "and the form comes back.")
            return
        node = self._node(path)
        self.kind = kind = node.kind if node is not None else kind_of(path)
        title = (node.label if node is not None else "") or SECTIONS.get(kind, ("",))[0] or as_text(path[-1] if path else "")
        getattr(self, f"_build_{kind}", self._build_other)(page, path, title)

    def _build_other(self, page, path, title):
        page.heading(title or "Settings")
        page.hint("This entry is edited in the text editor.")

    def _build_model(self, page, path, title):
        head = page.heading(as_text(self._get(("name",))) or "Untitled model")
        self._refreshers.append(lambda: head.setText(as_text(self._get(("name",))) or "Untitled model"))
        self._parts.append(lambda: self._dim() == 1)
        top = [replace(p, label="Cross-section area", unit="m2", help="area of the 1D model across its line")
               if p.name == "thickness" and self._dim() == 1 else p for p in schema().TOP]
        self._form(page, top, (), "top", values=lambda: self.document.spec or {})
        keys = {p.name for p in top}
        self._own = lambda where: not where or (len(where) == 1 and where[0] in keys)

    def _build_parameters(self, page, path, title):
        page.heading(title)
        if self._off(page, path, "parameters"):
            return
        page.hint(SECTIONS["parameters"][1])
        table = page.add(NameTable(("Name", "Value", "Unit", "In SI units"), read_only=(3,), add_text="Add a parameter",
                                   widths={0: 84, 3: 96}))
        table.setObjectName("table:parameters")

        def more(name, text):
            """What the value comes to in SI units, with the unit as far as it is known."""
            try:
                from ..dimensions import Names
                m = Names(self.document.spec or {})(name)
                si = units.measure(m.dim)[1] if m.dim is not None and m.sure else ""
                return (f"{numeric(text, self._table()):.6g} {units.pretty(si)}".strip(),)
            except Exception:                                   # noqa: BLE001  (the problem is listed under the table)
                return ("",)

        def rename(old, new):
            if not is_name(new) or new in TAKEN or new in table.names():
                return table.set_problem("A parameter needs a name of its own made of letters, digits and underscores. "
                                         "The names t, x, y, z and r are taken.")
            table.set_problem(None)
            self._rename_key((*path, old), new) if old else self._write((*path, new), "0")
        table.renamed.connect(rename)
        table.removed.connect(lambda name: self._write((*path, name), None))
        self._value_table(table, path, lambda name: None, more=more)
        page.hint("Type a unit after the number, as in 25 mm, or pick one beside it. A number without a unit is taken in SI units.")

    def _value_table(self, table, base, si_of, several=False, more=None, step_of=lambda name: False):
        """Tie a table with the columns name, value and Unit to the mapping at ``base``. ``si_of(name)`` is the SI unit of a
        value, '' for a plain number and None where any unit can stand. ``several`` is for the values of a sweep.
        ``more(name, text)`` gives the cells after the unit, and ``step_of(name)`` tells whether a value is a temperature
        difference. A value that was cleared stays in the file."""
        base = tuple(base)

        def parts(text, by_hand=False, si=None):
            return entry.swept(text, by_hand, si) if several else ([text], lambda new: new[0])
        table.quantities = lambda name, text: parts(text, True, si_of(name))[0]

        def raw():
            value = self._get(base, {})
            return {as_text(k): ", ".join(as_text(x) for x in v) if several and isinstance(v, (list, tuple)) else as_text(v)
                    for k, v in value.items()} if isinstance(value, dict) else {}

        def fill():
            rows, shown = [], {}
            for name, text in raw().items():
                si = si_of(name)
                texts, build = parts(text)
                got = entry.shared(texts, si)
                rows.append((name, build(got[0]) if got else text, "", *(more(name, text) if more else ())))
                shown[name] = (si, got[1], got[0], True, step_of(name)) if got else \
                    (si, "", [], all(entry.split(t) for t in texts), step_of(name))
            table.set_rows(rows)
            table.set_units(shown)

        def edit(name, _, text):
            if not text:
                table.set_problem(f"{name} needs a value. Use Remove to take it out.")
                return later()
            table.set_problem(None)
            texts, build = parts(text, True, si_of(name))
            read = entry.typed_together(texts, si_of(name), table.unit(name))
            self._write((*base, name), text if read == [t.strip() for t in parts(text)[0]] else build(read))
            later()

        def later():
            """Show what the file has now. The cell is still open while its text is handed over, and keeps it until it is closed."""
            fill()
            QtCore.QTimer.singleShot(0, table, fill)

        def pick(name, to, convert):
            text = table.text(name, table.unit_col - 1)
            texts, build = parts(text, True, si_of(name))
            if not any(t.strip() for t in texts):               # a cleared cell: the number in the file stays
                return later()
            try:
                new = entry.repick(texts, si_of(name), table.unit(name), to, convert)
            except (ExprError, ArithmeticError, ValueError):
                return fill()
            if new is None:                                     # a formula was typed just now
                return edit(name, None, text)
            self._write((*base, name), build(new))
            fill()                                              # also when the file had this value: the cell still shows what was typed
        table.cell_edited.connect(edit)
        table.unit_picked.connect(pick)
        self._table_target(base, table)
        self._refreshers.append(fill)
        fill()

    def _unit_of(self, name):
        """The SI unit of what a sweep replaces, None where its value does not tell."""
        from ..dimensions import unit_of
        try:
            return unit_of(self.document.spec or {}, name)
        except Exception:                                       # noqa: BLE001  (odd text in the file)
            return None

    def _is_difference(self, name):
        """Whether a sweep replaces a temperature difference, which cannot be in degrees C."""
        from ..dimensions import is_difference
        try:
            return is_difference(self.document.spec or {}, name)
        except Exception:                                       # noqa: BLE001  (odd text in the file)
            return False

    def _table_target(self, path, table):
        """Problems under ``path`` go under the table, with a mark on the row they belong to."""
        path = tuple(path)
        self._tables.add(path)

        def show(message):
            table.set_found(message)
            rows = {line.split(":", 1)[0] for line in (message or "").split("\n") if ":" in line}
            table.set_marks({name: "error" for name in rows})
        self._targets[path] = show

    def _build_geometry(self, page, path, title):
        page.heading(title)
        if self._off(page, path, "geometry"):
            return
        geo = self._get(path, {})
        self._parts.append(lambda: [k for k in ("template", "shapes", "step") if k in (self._get(path, {}) or {})])
        self._parts.append(lambda: as_text((self._get(path, {}) or {}).get("template")))
        if not isinstance(geo, dict) or "template" not in geo:
            what = "a shape list" if isinstance(geo, dict) and "shapes" in geo else \
                "a STEP file" if isinstance(geo, dict) and "step" in geo else "written in its own way"
            page.hint(f"This shape is {what}. It is edited in the text editor.")
            dims = geo.get("params") if isinstance(geo, dict) else None
            if isinstance(dims, dict) and dims:
                page.section("Named dimensions")
                self._form(page, [Param(k, k, "") for k in dims], (*path, "params"), "dims")
                self._parts.append(lambda: list((self._get(path, {}) or {}).get("params") or {}))
            self._names_lists(page, "", "")
            return
        name = as_text(geo.get("template"))
        t = TEMPLATES.get(name)
        combo = Combo()
        combo.setObjectName("choose:template")
        if t is None:
            combo.addItem(name, name)
        for group in dict.fromkeys(x.group for x in TEMPLATES.values()):
            combo.addItem(group)
            combo.model().item(combo.count() - 1).setFlags(Qt.ItemFlag.NoItemFlags)
            for x in TEMPLATES.values():
                if x.group == group:
                    combo.addItem("   " + x.label, x.name)
        combo.put(name)
        combo.committed.connect(self._change_template)
        self._refreshers.append(lambda: combo.put(as_text(self._get((*path, "template")))))
        page.row(label("Template", wrap=False), combo, stretch=1).itemAt(0).widget().setFixedWidth(LABEL_WIDTH)
        tmpl = label("", "problem")
        tmpl.hide()
        page.add(tmpl)
        self._targets[(*path, "template")] = lambda m: (tmpl.setText(m or ""), tmpl.setVisible(bool(m)))
        if t is None:
            page.hint(f"There is no template named {name}. Pick one from the list.")
            return
        page.hint(f"{t.label}. A shape of the group {t.group}, written as {t.name} in the model file.")
        page.section("Dimensions")
        try:
            dims = list(schema().geometry_params(name))
        except Exception:                                       # noqa: BLE001
            dims = [Param(k, d[1].capitalize(), d[0]) for k, d in t.params.items()]
        dims = [replace(p, label=f"{p.label}, {p.name}") for p in dims]
        self._form(page, dims, (*path, "params"), "dims")
        self._names_lists(page, t.domains, t.boundaries)

    def _names_lists(self, page, domains, boundaries):
        """The names the shape provides, which is what materials, physics and outputs refer to."""
        for title, live, fixed in (("Domains", self._domains(), domains), ("Boundaries", self._boundaries(), boundaries)):
            text = ", ".join(live) or fixed
            if text:
                page.section(title)
                page.mono(text).setObjectName(f"names:{title.lower()}")
        if not self._domains():
            page.hint("The names are listed as the shape provides them once its dimensions are valid.")

    def _change_template(self, name):
        """Write the new template and drop the dimensions that the new shape does not have."""
        if name not in TEMPLATES or name == self._get(("geometry", "template")):
            return
        given = self._get(("geometry", "params"), {})
        drop = [k for k in (given if isinstance(given, dict) else {}) if k not in TEMPLATES[name].params]
        with self._one_step("Change the template"):
            self._write(("geometry", "template"), name)
            for k in drop:
                self._write(("geometry", "params", k), None)

    def _material_rows(self):
        return [(n, n, ", ".join(f"{k} {as_text(v)}" for k, v in list(p.items())[:3])[:90]) for n, p in LIBRARY.items()]

    def _material_combo(self, path):
        """A combo of the library materials for the entry at ``path``, which may be a name or a mapping."""
        combo = Combo(self._material_rows(), blank="not set")
        combo.setObjectName(f"material:{path[-1]}")

        def show():
            v = self._get(path)
            base = v.get("base") if isinstance(v, dict) else v
            if isinstance(v, dict) and not base:
                if combo.findText("own values") < 0:
                    combo.addItem("own values", "own values")
                base = "own values"
            combo.put(base)

        def pick(name):
            v = self._get(path)
            if name == "own values":
                return show()
            if isinstance(v, dict):
                self._write((*path, "base"), name)
            else:
                self._write(path, name)
        combo.committed.connect(pick)
        self._refreshers.append(show)
        show()
        return combo

    def _build_materials(self, page, path, title):
        page.heading(title)
        if self._off(page, path, "materials"):
            return
        page.hint(SECTIONS["materials"][1])
        mats = self._get(path, {})
        self._parts.append(lambda: list(self._get(path, {})) if isinstance(self._get(path, {}), dict) else "one")
        if not isinstance(mats, dict):
            combo = self._material_combo(path)
            page.row(label("Every domain", wrap=False), combo, stretch=1).itemAt(0).widget().setFixedWidth(LABEL_WIDTH)
            page.hint("One material fills every domain. To give a domain its own, write a mapping of domain names "
                      "in the text editor.")
            return
        rows = list(dict.fromkeys([*self._domains(), *(k for k in mats if k != "all"), "all"]))
        for d in rows:
            combo = self._material_combo((*path, d))
            text = label("Everywhere else" if d == "all" else as_text(d), wrap=False)
            text.setFixedWidth(LABEL_WIDTH)
            text.setToolTip("Used by every domain that has no material of its own." if d == "all" else "")
            page.row(text, combo, stretch=1)
            pr = label("", "problem")
            pr.hide()
            page.add(pr)
            self._targets[(*path, d)] = lambda m, pr=pr: (pr.setText(m or ""), pr.setVisible(bool(m)))
        page.hint("Pick a material from the library here. A domain's own property values are set on its node.")

    def _build_material(self, page, path, title):
        name = path[-1]
        page.heading("Everywhere else" if name == "all" else as_text(name), "Material")
        if not isinstance(self._get(("materials",), {}), dict):
            page.hint("One material fills every domain. Change it under Materials.")
            return
        entry = self._get(path)
        if entry is None:
            page.hint("No material is set for this domain yet.")
        combo = self._material_combo(path)
        page.row(label("Material", wrap=False), combo, stretch=1).itemAt(0).widget().setFixedWidth(LABEL_WIDTH)
        base = entry.get("base") if isinstance(entry, dict) else entry
        lib = LIBRARY.get(base, {}) if isinstance(base, str) else {}
        known = {p.name for p in self._props()}
        extra = [k for k in (entry if isinstance(entry, dict) else {}) if k not in known and k != "base"]
        props = [replace(p, default=as_text(lib.get(p.name, "")), kind="expr", choices=(), optional=True) for p in self._props()] \
            + [Param(k, as_text(k), "", optional=True) for k in extra]
        page.section("Properties")
        page.hint(("A value typed here replaces the library value shown in grey. " if lib
                   else "Fill in the properties that the physics on this domain uses. ")
                  + "Expressions refer to them as mat.k, mat.rho and so on, and a property may depend on T.")

        def write(key, value):
            cur = self._get(path)
            if isinstance(cur, dict):
                return self._write((*path, key), value)
            if value is not None:
                self._write(path, {"base": cur, key: value} if cur else {key: value})
        self._form(page, props, path, "props", values=lambda: self._get(path, {}) if isinstance(self._get(path), dict) else {},
                   write=write, hints=False)
        self._parts.append(lambda: self._material_shape(path))

    def _props(self):
        listed = [p for p in getattr(schema(), "MATERIAL", []) if p.name != "base"]
        return listed or MATERIAL_PROPS

    def _material_shape(self, path):
        entry = self._get(path)
        known = {p.name for p in self._props()}
        return (entry is None, as_text(entry.get("base") if isinstance(entry, dict) else entry),
                [k for k in (entry if isinstance(entry, dict) else {}) if k not in known and k != "base"])

    def _group(self, page, path, title, kind, text):
        """Heading and one line on what the group holds. While the group is empty the line says so and the
        button reads 'Add to the model': adding the first entry is what puts the section into the file.
        Returns the text for the add button."""
        page.heading(title)
        self._parts.append(lambda: bool(self._get(path)))
        page.hint(SECTIONS[kind][1] if self._get(path) else f"{SECTIONS[kind][2]} {SECTIONS[kind][1]}")
        self._own = lambda where: len(where) <= len(path)
        return text if self._get(path) else "Add to the model"

    def _build_physics_group(self, page, path, title):
        text = self._group(page, path, title, "physics_group", "Add physics")
        rows = [(t, c.label, c.equation) for t, c in PHYSICS.items()]
        self._adder(page, text, rows, lambda t: self._add((*path, len(self._get(path, []))), {"type": t}), "physics")

    def _build_physics(self, page, path, title):
        entry = self._get(path, {})
        kind = as_text(entry.get("type")) if isinstance(entry, dict) else ""
        cls = PHYSICS.get(kind)
        self._parts.append(lambda: as_text((self._get(path, {}) or {}).get("type")))
        if cls is None:
            page.heading(title or "Physics")
            page.hint(f"There is no physics module named {kind or 'nothing'}. Use one of {', '.join(PHYSICS)}.")
            return
        page.heading(cls.label, as_text(entry.get("name") or ""))
        page.mono(cls.equation).setObjectName("equation")
        self._own = lambda where: len(where) < 3 or where[2] != "boundaries"
        doms = self._domains()
        page.section("Domains")
        if doms:
            def write(key, value):
                if not value:
                    form.set_values({"domains": self._get((*path, "domains")) or doms})
                    form.told["domains"] = "Keep at least one domain ticked."
                    return form.mark_local()
                form.set_problem("domains", None)
                self._write((*path, "domains"), None if set(value) == set(doms) else [d for d in doms if d in value])
            form = self._form(page, [Param("domains", "Solved in", kind="names")], path, "domains", options={"domains": doms},
                              values=lambda: {"domains": self._get((*path, "domains")) or doms}, write=write)
        else:
            page.hint(", ".join(as_text(d) for d in entry.get("domains") or []) or "Every domain.")
            page.hint("The domains can be ticked here once the shape is valid.")
        page.section("Settings")
        try:
            params = list(schema().physics_params(kind))
        except Exception:                                       # noqa: BLE001
            params = list(cls.params)
        params = [p for p in params if p.name not in ("domains", "initial", "per_domain", "type", "boundaries")]
        self._form(page, params, path, "settings")
        self._overrides(page, path, [p for p in params if p.kind not in ("species", "table") and p.name != "name"], doms)
        self._initial(page, path)
        self._conditions(page, path, kind)

    def _overrides(self, page, path, params, doms):
        """Settings that differ in one domain, kept under per_domain."""
        over = self._get((*path, "per_domain"), {})
        over = over if isinstance(over, dict) else {}
        by_name = {p.name: p for p in params}

        def flat(d):
            out = {}
            for k, v in (self._get((*path, "per_domain", d), {}) or {}).items():
                if isinstance(v, dict):                         # a species has its own settings one level down
                    out.update({f"{k}.{s}": w for s, w in v.items()})
                else:
                    out[k] = v
            return out
        self._parts.append(lambda: {d: list(flat(d)) for d in (self._get((*path, "per_domain"), {}) or {})})
        if over or doms:
            page.section("In one domain only")
        for d in over:
            ps = []
            for key in flat(d):
                p = by_name.get(key)
                ps.append(replace(p, optional=True) if p
                          else Param(key, key.replace(".", " "), "", optional=True))
            page.hint(f"In {d}")
            base = (*path, "per_domain", d)
            self._form(page, ps, base, f"only:{d}", values=lambda d=d: flat(d), hints=False,
                       where=lambda key, base=base: (*base, *key.split(".")),
                       write=lambda key, value, base=base: self._write((*base, *key.split(".")), value) if value is not None
                       else self._remove_tidy((*base, *key.split(".")), len(path)))
        if doms and params:
            dom = Combo(doms)
            dom.setObjectName("choose:only_domain")
            what = Combo([(p.name, p.label) for p in params])
            what.setObjectName("choose:only_setting")
            b = QtWidgets.QPushButton("Add")
            b.setObjectName("button:only")

            def add():
                p = by_name[what.currentData()]
                cur = self._get((*path, p.name), p.default)
                cur = list(cur) if isinstance(cur, (list, tuple)) else cur
                self._write((*path, "per_domain", dom.currentData(), p.name), cur)
            b.clicked.connect(lambda _=False: add())
            page.row(dom, what, b, stretch=1)

    def _initial(self, page, path):
        """Starting values of the solved fields, which time-dependent runs need."""
        base = (*path, "initial")
        page.section("Starting values")
        table = page.add(NameTable(("Field", "Starts at", "Unit"), add_text="Add a starting value"))
        table.setObjectName("table:initial")

        def rename(old, new):
            if not is_name(new) or new in table.names():
                return table.set_problem("Type the name of a solved field, such as T or c.")
            table.set_problem(None)
            self._rename_key((*base, old), new) if old else self._write((*base, new), "0")
        table.renamed.connect(rename)
        table.removed.connect(lambda name: self._remove_tidy((*base, name), len(path)))
        self._value_table(table, base, self.document.field_unit)

    def _bcs(self, kind):
        try:
            return list(schema().bc_types(kind))
        except Exception:                                       # noqa: BLE001
            return list(PHYSICS[kind].bcs) if kind in PHYSICS else []

    def _conditions(self, page, path, kind):
        """A row that adds a boundary condition to this physics."""
        bcs, free = self._bcs(kind), [b for b in self._boundaries() if b not in (self._get((*path, "boundaries"), {}) or {})]
        self._parts.append(lambda: list(self._get((*path, "boundaries"), {}) or {}))
        if not bcs or not free:
            return
        page.section("Boundary conditions")
        where = Combo(free)
        where.setObjectName("choose:boundary")
        what = Combo([(b.name, b.label, b.help) for b in bcs])
        what.setObjectName("choose:condition")
        b = QtWidgets.QPushButton("Add")
        b.setObjectName("button:condition")
        by_name = {b.name: b for b in bcs}
        b.clicked.connect(lambda _=False: self._add((*path, "boundaries", where.currentData()),
                                                    bc_entry(by_name[what.currentData()], self._dim())))
        page.row(where, what, b, stretch=1)
        page.hint("A boundary with no condition keeps the natural one, which is no flux or no stress.")

    def _build_boundary(self, page, path, title):
        phys = self._get(path[:2], {})
        kind = as_text(phys.get("type")) if isinstance(phys, dict) else ""
        cls, bcs = PHYSICS.get(kind), self._bcs(kind)
        name = path[3] if len(path) > 3 else title
        nth = f"Boundary condition {path[4] + 1}" if len(path) > 4 else "Boundary condition"
        page.heading(as_text(name), f"{nth} of {cls.label}" if cls else nth)
        entry = self._get(path)
        self._parts.append(lambda: (kind, [as_text(e.get("type")) if isinstance(e, dict) else None
                                           for e in self._entries(path)]))
        if entry is None:
            page.hint("No condition is set here, so the natural one applies, which is no flux or no stress.")
            if bcs:
                by_name = {b.name: b for b in bcs}
                self._adder(page, "Add a condition", [(b.name, b.label, b.help) for b in bcs],
                            lambda t: self._write(path, bc_entry(by_name[t], self._dim())), "condition")
            return
        many = isinstance(entry, list)
        for i, item in enumerate(self._entries(path)):
            base = (*path, i) if many else path
            if many:
                page.section(f"Condition {i + 1}")
            if not isinstance(item, dict):
                page.hint("This condition is edited in the text editor.")
                continue
            self._condition(page, base, item, kind, bcs, i if many else None)
        if bcs:
            def more():
                top = path[:4]
                cur, new = self._get(top), bc_entry(bcs[0], self._dim())
                done = self._write((*top, len(cur)), new) if isinstance(cur, list) else self._write(top, [dict(cur), new])
                if done:
                    self.document.select((*top, len(cur) if isinstance(cur, list) else 1))
            page.box.addSpacing(8)
            page.button("Add another condition here", more, "quiet", "button:more")
            page.hint("Several conditions on one boundary are for a module with several fields, such as one "
                      "inflow per species.")

    def _entries(self, path):
        entry = self._get(path)
        return list(entry) if isinstance(entry, list) else [] if entry is None else [entry]

    def _condition(self, page, base, item, kind, bcs, index):
        """The type of one condition, the help line of that type and its settings."""
        cur = as_text(item.get("type"))
        bc = next((b for b in bcs if b.name == cur), None)
        rest = [p for p in (bc.params if bc else []) if p.name != "type"]
        if kind == "species" and not any(p.name == "species" for p in rest):
            rest.insert(0, Param("species", "Applies to", "all", help="one species, or all of them", kind="choice",
                                 optional=True))
        first = Param("type", "Condition", "", help=(bc.help if bc else ""), kind="choice")
        species = self._get((*base[:2], "species"), {})
        options = {"type": [(b.name, b.label, b.help) for b in bcs],
                   "species": ["all", *(species if isinstance(species, dict) else {})]}

        def change(value):
            new = next((b for b in bcs if b.name == value), None)
            if new is not None:
                now = self._get(base, {})
                keep = {"species": now["species"]} if kind == "species" and now.get("species") else None
                self._write(base, bc_entry(new, self._dim(), keep))
        special = {"type": change, "species": lambda value: self._write((*base, "species"), None if value == "all" else value)}
        self._form(page, [first, *rest], base, f"bc{'' if index is None else index}", options=options, special=special)
        if index is not None:
            page.button("Remove this condition", lambda: self._remove_condition(base), "quiet", f"button:remove{index}")

    def _remove_condition(self, base):
        """Take one condition out of a list. A list of one goes back to the plain single entry."""
        items = self._entries(base[:-1])
        left = [dict(x) if isinstance(x, dict) else x for k, x in enumerate(items) if k != base[-1]]
        if len(left) <= 1:
            self._write(base[:-1], left[0] if left else None)
        else:
            self._write(base, None)

    def _build_mesh(self, page, path, title):
        page.heading(title)
        if self._off(page, path, "mesh"):
            return
        self._form(page, [p for p in schema().MESH if p.name != "refine"], path, "mesh")
        base = (*path, "refine")
        page.section("Finer mesh in a region")
        table = page.add(NameTable(("Region", "Element size", "Unit"), add_text=None))
        table.setObjectName("table:refine")
        table.removed.connect(lambda name: self._remove_tidy((*base, name), len(path)))

        def rename(old, new):
            if new in table.names():
                return table.set_problem(f"{new} has a row of its own already.")
            table.set_problem(None)
            old and self._rename_key((*base, old), new)
        table.renamed.connect(rename)
        self._value_table(table, base, lambda name: "m")
        regions = [r for r in dict.fromkeys([*self._domains(), *self._boundaries()]) if r not in (self._get(base, {}) or {})]
        self._parts.append(lambda: list(self._get(base, {}) or {}))
        if regions:
            self._adder(page, "Refine here", regions, lambda r: self._write((*base, r), self._fine_size()), "refine")
        page.hint("A domain or boundary named here gets elements no larger than the size beside it.")

    def _fine_size(self):
        """A starting size for a refined region: a quarter of the overall size, or of what the mesher would pick."""
        try:
            return f"{numeric(self._get(('mesh', 'h')), self._table()) / 4:.3g}"
        except Exception:                                       # noqa: BLE001
            pass
        try:
            from ..validate import shape_of
            g = shape_of(self.document.spec or {})
            return f"{g.size / (25 if g.dim == 2 else 10 if g.dim == 3 else 100) / 4:.3g}"
        except Exception:                                       # noqa: BLE001
            return "1[mm]"

    def _build_study(self, page, path, title):
        page.heading(title)
        if self._off(page, path, "study"):
            return
        study = self._get(path, {})
        self._parts.append(lambda: "steps" in (self._get(path, {}) or {}))
        if isinstance(study, dict) and "steps" in study:
            count = page.hint("")
            self._refreshers.append(lambda: count.setText(self._steps_line()))
            count.setText(self._steps_line())
            page.button("Add a step", lambda: self._add((*path, "steps", len(self._get((*path, "steps"), []))),
                                                        {"type": "stationary"}), None, "button:step")
            self._own = lambda where: len(where) <= len(path) + 1
            return
        s = schema()
        self._typed(page, path, "type", s.STUDY_TYPES, "stationary", s.study_params, "Study type", "study")
        page.box.addSpacing(8)
        page.button("Run as several steps", lambda: self._write(path, {"steps": [dict(self._get(path, {}))]}), "quiet",
                    "button:steps")
        page.hint("Steps run one after the other, each for the physics it names, such as a steady flow and then "
                  "a time-dependent transport in that flow.")

    def _steps_line(self):
        n = len(self._get(("study", "steps"), []) or [])
        return f"This study runs {n} step{'s' * (n != 1)}, one after the other. Each step has its own node."

    def _build_step(self, page, path, title):
        page.heading(title or f"Step {path[-1] + 1}")
        if not isinstance(self._get(path), dict):
            page.hint("This step is edited in the text editor.")
            return
        s = schema()

        def params(kind):
            ps = list(s.study_params(kind))
            if not any(p.name == "physics" for p in ps):
                ps.insert(0, Param("physics", "Solve for", "", help="tick none to solve every physics", kind="names",
                                   optional=True))
            return ps
        self._parts.append(self._physics_names)
        self._typed(page, path, "type", s.STUDY_TYPES, "stationary", params, "Step type", "step")

    def _build_outputs(self, page, path, title):
        text = self._group(page, path, title, "outputs", "Add an output")
        self._adder(page, text, [(k, v, "") for k, v in self._output_kinds().items()], self._add_output, "output")

    def _output_kinds(self):
        s = schema()
        kinds = getattr(s, "OUTPUT_KINDS", None)
        if not kinds:
            p = next((p for p in getattr(s, "OUTPUT", []) if p.name == "kind"), None)
            kinds = {c: c for c in (p.choices if p else ("average", "integral", "max", "min", "point", "inflow", "formula"))}
        return dict(kinds)

    def _output_params(self, kind):
        s = schema()
        return list(s.output_params(kind)) if hasattr(s, "output_params") else list(s.OUTPUT)

    def _add_output(self, kind):
        """A new output that is valid as it stands: the first solved field, or 1 for a formula."""
        outs = self._get(("outputs",), {}) or {}
        entry = {"kind": kind, "expr": "1" if kind == "formula" else self._first_field()}
        if kind == "point":
            entry["at"] = ["0"] * (self._dim() or 2)
        if kind == "inflow" and self._boundaries():
            entry["on"] = self._boundaries()[0]
        self._add(("outputs", self._fresh("output", outs)), entry)

    def _name_field(self, page, path, what):
        """A field that renames the entry, rewriting only its key in the file."""
        form = ParamForm([Param("name", "Name", "", kind="text")], {"name": as_text(path[-1])})
        form.setObjectName("form:name")

        def rename(_, new):
            new = as_text(new).strip()
            if not is_name(new) or new in (self._get(path[:-1], {}) or {}):
                form.set_values({"name": as_text(path[-1])})
                return form.set_problem("name", f"{what} needs a name of its own made of letters, digits and underscores.")
            focus = self._focus_key()                           # the field just clicked, or the next one after Tab
            if self._rename_key(path, new):
                self.document.select((*path[:-1], new))
                if focus:
                    self._restore_focus(focus)
        form.edited.connect(rename)
        page.add(form)

    def _build_output(self, page, path, title):
        page.heading(as_text(path[-1]), "Output")
        if not isinstance(self._get(path), dict):
            page.hint("This output is edited in the text editor.")
            return
        self._name_field(page, path, "An output")
        self._typed(page, path, "kind", self._output_kinds(), "average", self._output_params, "Kind", "output")

    def _build_plots(self, page, path, title):
        text = self._group(page, path, title, "plots", "Add a view")

        def add(kind):
            entry = {} if kind == "auto" else {"kind": kind}
            if kind not in ("history", "geometry"):
                entry["expr"] = self._first_field()
            if kind == "point":
                entry["at"] = ["0"] * (self._dim() or 2)
            self._add((*path, len(self._get(path, []))), entry)
        self._adder(page, text, [(k, v, "") for k, v in schema().PLOT_KINDS.items()], add, "plot")

    def _build_plot(self, page, path, title):
        entry = self._get(path)
        page.heading(title if title and not title.isdigit() else f"View {path[-1] + 1}", "View")
        if not isinstance(entry, dict):
            page.hint("This view is edited in the text editor.")
            return
        s = schema()
        self._parts.append(lambda: list(self._get(("outputs",), {}) or {}))
        self._typed(page, path, "kind", s.PLOT_KINDS, "auto" if "auto" in s.PLOT_KINDS else next(iter(s.PLOT_KINDS)),
                    s.plot_params, "Kind", "plot")

    def _build_sweeps(self, page, path, title):
        text = self._group(page, path, title, "sweeps", "Add a sweep")

        def add():
            nums = self._table()
            first = next(iter(nums), None)
            entry = {"parameters": {first: as_text(nums[first])} if first else {}, "combine": "all", "keep": True}
            self._add((*path, self._fresh("sweep", self._get(path, {}) or {})), entry)
        page.button(text, add, "primary" if text == "Add to the model" else None, "button:sweep")
        page.hint("A sweep runs the model once for every value, or every combination of values, and keeps the "
                  "outputs of each run in one table.")

    def _build_sweep(self, page, path, title):
        page.heading(as_text(path[-1]), "Sweep")
        if not isinstance(self._get(path), dict):
            page.hint("This sweep is edited in the text editor.")
            return
        self._name_field(page, path, "A sweep")
        base = (*path, "parameters")
        page.section("Swept values")
        table = page.add(NameTable(("Name", "Values", "Unit"), add_text=None))
        table.setObjectName("table:sweep")
        line = page.add(label("", "hint"))
        line.setObjectName("runs")

        def count():
            swept = self._get(base, {})
            text, fine = run_count(swept if isinstance(swept, dict) else {}, as_text(self._get((*path, "combine"), "all")))
            if line.text() != text or line.property("role") != ("hint" if fine else "problem"):
                line.setText(text)
                set_role(line, "hint" if fine else "problem")
                repolish(line)
        table.removed.connect(lambda name: self._write((*base, name), None))

        def rename(old, new):
            if new in table.names():
                return table.set_problem(f"{new} has a row of its own already.")
            table.set_problem(None)
            old and self._rename_key((*base, old), new)
        table.renamed.connect(rename)
        self._value_table(table, base, self._unit_of, several=True, step_of=self._is_difference)
        self._refreshers.append(count)
        count()
        nums = self._table()
        free = [k for k in nums if k not in (self._get(base, {}) or {})]
        self._parts.append(lambda: [k for k in self._table() if k not in (self._get(base, {}) or {})])
        if free:
            self._adder(page, "Sweep this", free,
                        lambda k: self._write((*base, k), as_text(self._table().get(k, "1"))), "swept")
        page.hint("Write values as 0.05:0.15:5 for five from first to last, log:1e-3:1:4 for four spaced by ratio, "
                  "or 1,2,5 for a plain list.")
        page.section("How it runs")
        self._form(page, [p for p in schema().SWEEP if p.name != "parameters"], path, "sweep")
