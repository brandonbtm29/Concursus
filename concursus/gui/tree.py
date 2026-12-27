"""The model tree and the list of problems. Both only show the Document and change it through its methods."""
from __future__ import annotations

import copy

from PySide6 import QtCore, QtGui, QtWidgets

from . import style
from .document import dotted

ROLE = QtCore.Qt.ItemDataRole.UserRole
HINT = ROLE + 1
ADDS = {"model": ("parameter", "material", "physics", "output", "plot", "sweep"), "parameters": ("parameter",),
        "geometry": ("shape",), "materials": ("material",), "material": ("material",), "physics_group": ("physics",),
        "physics": ("boundary", "physics"), "boundary": ("boundary",), "mesh": (), "study": ("step",), "step": ("step",),
        "outputs": ("output",), "output": ("output",), "plots": ("plot",), "plot": ("plot",), "sweeps": ("sweep",),
        "sweep": ("sweep",)}
COPIES = ("material", "physics", "boundary", "step", "output", "plot", "sweep")
PLACES = {"parameters": "Parameters", "geometry": "Shape", "materials": "Materials", "physics": "Physics",
          "mesh": "Mesh", "study": "Study", "outputs": "Outputs", "plots": "Views", "sweeps": "Sweeps"}
_ITEMS = {"physics": "Physics", "plots": "View", "steps": "Step", "shapes": "Shape"}
_MISSING = object()


def where(path, line=None):
    """A place in the model in plain words: Physics 1 > inlet > T"""
    if not path:
        return f"Line {line + 1} of the file" if line is not None else "The model file"
    out, path = [], list(path)
    while path:
        k = path.pop(0)
        if path and isinstance(path[0], int) and k in _ITEMS:
            out.append(f"{_ITEMS[k]} {path.pop(0) + 1}")
        elif k in ("boundaries", "params", "steps") and out:
            continue
        else:
            out.append(PLACES.get(k, str(k)) if not out else str(k + 1 if isinstance(k, int) else k))
    return " > ".join(out)


def _call(fn, *args):
    """A slot without arguments, so that a signal's own arguments cannot land in ``fn``."""
    return lambda: fn(*args)


class _Row(QtWidgets.QStyledItemDelegate):
    """Draws an item's hint in a faint colour to the right of its label, when the row has room for it."""

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        hint = index.data(HINT)
        if not hint:
            return
        fm = option.fontMetrics
        left = option.rect.left() + option.decorationSize.width() + fm.horizontalAdvance(index.data() or "") + 22
        room = option.rect.right() - 6 - left
        if room > 40:
            painter.save()
            painter.setPen(option.palette.color(QtGui.QPalette.ColorRole.PlaceholderText))
            painter.drawText(QtCore.QRect(left, option.rect.top(), room, option.rect.height()),
                             QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter,
                             fm.elidedText(hint, QtCore.Qt.TextElideMode.ElideRight, room))
            painter.restore()


class ModelTree(QtWidgets.QTreeWidget):
    """The model as a tree. Every item is one key of the model file. Follows the document and its selection,
    shows a status mark per item, and adds, duplicates and deletes entries from a menu or the Add button."""

    def __init__(self, document, parent=None):
        super().__init__(parent)
        self.document, self._items, self._root, self._busy = document, {}, None, False
        self.setHeaderHidden(True)
        self.setUniformRowHeights(True)
        self.setTextElideMode(QtCore.Qt.TextElideMode.ElideRight)
        self.setItemDelegate(_Row(self))
        self.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context)
        self.add_button = QtWidgets.QToolButton(self)
        self.add_button.setText("Add")
        self.add_button.setToolTip("Add to the selected part of the model")
        self.add_button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.add_button.setMenu(QtWidgets.QMenu(self))
        self.add_button.menu().aboutToShow.connect(lambda: self.fill_menu(self.add_button.menu(), adds_only=True))
        for keys, slot in (("Del", self.delete_selected), ("Ctrl+D", self.duplicate_selected)):
            act = QtGui.QAction(self)
            act.setShortcut(keys)
            act.setShortcutContext(QtCore.Qt.ShortcutContext.WidgetShortcut)
            act.triggered.connect(_call(slot))
            self.addAction(act)
        self.currentItemChanged.connect(self._picked)
        document.changed.connect(self.rebuild)
        document.problems_changed.connect(self.rebuild)
        document.selected.connect(self._follow)
        self.rebuild()

    def updateGeometries(self):
        """Keep a strip free under the rows for the Add button. The tree view sets its own margins here."""
        super().updateGeometries()
        m, size = self.viewportMargins(), self.add_button.sizeHint()
        if m.bottom() != size.height() + 6:
            self.setViewportMargins(m.left(), m.top(), m.right(), size.height() + 6)
        r = self.contentsRect()
        self.add_button.setGeometry(r.left() + 3, r.bottom() - size.height() - 2, size.width(), size.height())

    # ---- showing the document
    def rebuild(self):
        root = self.document.nodes()
        if root == self._root:
            return
        open_, scroll = {p: it.isExpanded() for p, it in self._items.items()}, self.verticalScrollBar().value()
        self._busy = True
        try:
            self.clear()
            self._items, self._root = {}, root
            self._add(self.invisibleRootItem(), root)
            for p, it in self._items.items():
                it.setExpanded(open_.get(p, True))
            self._show_selection(self.document.selection)
            self.verticalScrollBar().setValue(scroll)
        finally:
            self._busy = False

    def _add(self, parent, node):
        it = QtWidgets.QTreeWidgetItem(parent, [node.label])
        it.setIcon(0, style.mark(node.status))
        it.setData(0, ROLE, node.path)
        it.setData(0, HINT, node.hint)
        tip = [node.label, node.hint]
        if node.status == "off":
            it.setForeground(0, self.palette().brush(QtGui.QPalette.ColorRole.PlaceholderText))
            tip.append("Not in the model file yet.")
        if node.status in ("error", "warning"):
            tip += [p.message for p in self.document.problems_at(node.path)[:4]]
        it.setToolTip(0, "\n".join(t for t in tip if t))
        self._items[node.path] = it
        for c in node.children:
            self._add(it, c)

    def _show_selection(self, path):
        path = tuple(path)
        while path and path not in self._items:
            path = path[:-1]
        it = self._items.get(path)
        if it is not None and it is not self.currentItem():
            was, self._busy = self._busy, True
            self.setCurrentItem(it)
            self.scrollToItem(it)
            self._busy = was

    def _follow(self, path):
        self._show_selection(path)

    def _picked(self, item, _old=None):
        if not self._busy and item is not None:
            self.document.select(item.data(0, ROLE))

    def selected_path(self):
        it = self.currentItem()
        return tuple(it.data(0, ROLE)) if it is not None else ()

    # ---- menus
    def _context(self, pos):
        it = self.itemAt(pos)
        if it is not None:
            self.setCurrentItem(it)
        menu = QtWidgets.QMenu(self)
        self.fill_menu(menu)
        menu.exec(self.viewport().mapToGlobal(pos))

    def fill_menu(self, menu, path=None, adds_only=False):
        """Fill a menu with what can be done at a node: the things to add, then Duplicate and Delete."""
        menu.clear()
        doc = self.document
        node = doc.node(self.selected_path() if path is None else path) or doc.nodes()
        if doc.spec is None:
            menu.addAction("Fix the file text first").setEnabled(False)
            return menu
        for what in ADDS.get(node.kind, ()):
            getattr(self, "_menu_" + what)(menu, node)
        if not adds_only:
            there = doc.get(node.path, _MISSING) is not _MISSING and node.kind != "model"
            menu.addSeparator()
            copy_ = menu.addAction("Duplicate", _call(self.duplicate, node.path))
            copy_.setEnabled(there and self._copy_place(node) is not None)
            menu.addAction("Delete", _call(self.delete, node.path)).setEnabled(there)
        elif menu.isEmpty():
            menu.addAction("Nothing to add here").setEnabled(False)
        return menu

    def _done(self, ok, path):
        """After an add: show the new node."""
        if ok:
            self.document.select(self.document.nearest(path))
        return ok

    def _fresh(self, path, stem):
        have, n = self.document.get(path) or {}, 1
        while f"{stem}{n}" in have:
            n += 1
        return f"{stem}{n}"

    def _menu_parameter(self, menu, node):
        menu.addAction("Add a parameter", _call(self.add_parameter))

    def add_parameter(self, name=None, value=1):
        name = name or self._fresh(("parameters",), "p")
        return self._done(self.document.set(("parameters", name), value), ("parameters",))

    def _menu_shape(self, menu, node):
        from ..geometry import TEMPLATES
        if self.document.get(("geometry",)):
            return
        sub, groups = menu.addMenu("Choose a shape"), {}
        for t in TEMPLATES.values():
            if t.group not in groups:
                groups[t.group] = sub.addMenu(t.group)
            groups[t.group].addAction(t.label, _call(self.add_shape, t.name))

    def add_shape(self, template):
        return self._done(self.document.set(("geometry",), {"template": template}), ("geometry",))

    def _menu_material(self, menu, node):
        from ..materials import LIBRARY
        mats = self.document.get(("materials",)) or {}
        free = [] if not isinstance(mats, dict) else \
            [d for d in self.document.domains() if d not in mats] + ([] if "all" in mats else ["all"])
        sub = menu.addMenu("Add a material")
        sub.setEnabled(bool(free))
        for d in free:
            into = sub if len(free) == 1 else sub.addMenu("for every domain" if d == "all" else f"for {d}")
            for name in LIBRARY:
                into.addAction(name, _call(self.add_material, d, name))

    def add_material(self, domain, name):
        return self._done(self.document.set(("materials", domain), name), ("materials", domain))

    def _menu_physics(self, menu, node):
        from ..physics import PHYSICS
        sub = menu.addMenu("Add a physics module")
        for cls in PHYSICS.values():
            sub.addAction(cls.label, _call(self.add_physics, cls.type))

    def add_physics(self, type):
        """A new module with its settings written out at their defaults, in the first domain."""
        from ..physics import PHYSICS
        doc, entry = self.document, {"type": type}
        if doc.domains():
            entry["domains"] = doc.domains()[:1]
        entry.update({p.name: copy.deepcopy(p.default) for p in PHYSICS[type].params
                      if not p.optional and p.default not in (None, "")})
        have = doc.get(("physics",))
        path = ("physics", len(have) if isinstance(have, list) else 0)
        return self._done(doc.set(path, entry), path)

    def _menu_boundary(self, menu, node):
        from ..physics import PHYSICS
        doc, i = self.document, node.path[1]
        kind = doc.get(("physics", i, "type"))
        cls = PHYSICS.get(kind) if isinstance(kind, str) else None
        sub = menu.addMenu("Add a boundary condition")
        sub.setEnabled(bool(cls and cls.bcs and doc.boundaries()))
        if not sub.isEnabled():
            sub.setToolTip("The shape has no named boundaries yet, or this module has no type.")
            return
        for b in doc.boundaries():
            at = sub.addMenu(b)
            for bc in cls.bcs:
                at.addAction(bc.label, _call(self.add_boundary, i, b, bc.name))

    def add_boundary(self, i, boundary, kind):
        """A condition on a named boundary with every value written out, since the solver wants them stated."""
        from ..physics import PHYSICS
        doc = self.document
        bc = next(b for b in PHYSICS[doc.get(("physics", i, "type"))].bcs if b.name == kind)
        entry = {"type": kind, **{p.name: copy.deepcopy(p.default) for p in bc.params if p.default is not None}}
        path = ("physics", i, "boundaries", boundary)
        have = doc.get(path)
        if isinstance(have, list):                              # several conditions on one boundary
            path += (len(have),)
        elif isinstance(have, dict):
            entry, path = [have, entry], path + (1,)
            return self._done(doc.set(path[:-1], entry), path)
        return self._done(doc.set(path, entry), path)

    def _menu_step(self, menu, node):
        menu.addAction("Add a study step", _call(self.add_step))

    def add_step(self):
        doc, study = self.document, self.document.get(("study",))
        steps = study.get("steps") if isinstance(study, dict) else None
        if isinstance(steps, list) or not study:
            path = ("study", "steps", len(steps or []))
            return self._done(doc.set(path, {"type": "stationary"}), path)
        return self._done(doc.set(("study",), {"steps": [study, {"type": "stationary"}]}), ("study", "steps", 1))

    def _menu_output(self, menu, node):
        menu.addAction("Add an output", _call(self.add_output))

    def add_output(self):
        path = ("outputs", self._fresh(("outputs",), "output"))
        entry = {"kind": "average", "expr": (self.document.quantities() or ["1"])[0]}
        return self._done(self.document.set(path, entry), path)

    def _menu_plot(self, menu, node):
        menu.addAction("Add a view", _call(self.add_plot))

    def add_plot(self):
        doc, have = self.document, self.document.get(("plots",))
        path = ("plots", len(have) if isinstance(have, list) else 0)
        solved = doc.quantities()
        return self._done(doc.set(path, {"expr": solved[0]} if solved else {"kind": "geometry"}), path)

    def _menu_sweep(self, menu, node):
        menu.addAction("Add a sweep", _call(self.add_sweep))

    def add_sweep(self):
        doc = self.document
        params = doc.get(("parameters",))
        first = next(iter(params), None) if isinstance(params, dict) else None
        path = ("sweeps", self._fresh(("sweeps",), "sweep"))
        entry = {"parameters": {first: str(params[first])} if first is not None else {}, "combine": "all", "keep": True}
        return self._done(doc.set(path, entry), path)

    # ---- duplicate and delete
    def _copy_place(self, node):
        """Where a copy of a node would go: (path, key to put it after), or None when there is no room for one."""
        doc, path = self.document, node.path
        if node.kind not in COPIES or doc.get(path, _MISSING) is _MISSING:
            return None
        if isinstance(path[-1], int):
            return path[:-1] + (path[-1] + 1,), None
        taken = doc.get(path[:-1]) or {}
        if node.kind in ("material", "boundary"):               # the name must be one the shape has
            names = doc.domains() if node.kind == "material" else doc.boundaries()
            free = [n for n in names if n not in taken]
            return (path[:-1] + (free[0],), path[-1]) if free else None
        name, n = f"{path[-1]}_copy", 2
        while name in taken:
            name, n = f"{path[-1]}_copy{n}", n + 1
        return path[:-1] + (name,), path[-1]

    def duplicate(self, path):
        """A copy of a node right after it, written the way the original is."""
        node = self.document.node(path)
        place = self._copy_place(node) if node else None
        if place is None:
            return False
        return self._done(self.document.duplicate(path, place[0], after=place[1]), place[0])

    def delete(self, path):
        """Delete a node's key from the file. No question is asked: Undo brings it back."""
        if not path or self.document.get(path, _MISSING) is _MISSING:
            return False
        return self.document.remove(path)

    def duplicate_selected(self):
        return self.duplicate(self.selected_path())

    def delete_selected(self):
        return self.delete(self.selected_path())


class ProblemsPanel(QtWidgets.QWidget):
    """One row per problem: its mark, the message and where it is. A click selects the node it belongs to."""
    counts_changed = QtCore.Signal(int, int)        # errors, warnings

    def __init__(self, document, parent=None):
        super().__init__(parent)
        self.document = document
        self.empty = QtWidgets.QLabel("No problems found.")
        self.empty.setProperty("role", "hint")
        self.list = QtWidgets.QTreeWidget()
        self.list.setHeaderLabels(["Problem", "Where"])
        self.list.setRootIsDecorated(False)
        self.list.setUniformRowHeights(True)
        self.list.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.list.header().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.list.header().setStretchLastSection(False)
        self.list.itemClicked.connect(self._go)
        self.list.itemActivated.connect(self._go)
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.empty)
        box.addWidget(self.list, 1)
        document.problems_changed.connect(self.refresh)
        self.refresh()

    def count(self):
        return len(self.document.problems)

    def counts(self):
        """(errors, warnings)"""
        levels = [p.level for p in self.document.problems]
        return levels.count("error"), len(levels) - levels.count("error")

    def refresh(self):
        self.list.clear()
        for p in sorted(self.document.problems, key=lambda p: p.level != "error"):
            it = QtWidgets.QTreeWidgetItem(self.list, [p.message, where(tuple(p.path), p.line)])
            it.setIcon(0, style.mark(p.level))
            it.setToolTip(0, p.message)
            it.setToolTip(1, dotted(p.path))
            it.setData(0, ROLE, tuple(p.path))
        nothing = getattr(self.document, "empty", lambda: False)()
        self.empty.setText("The model is empty. Start from an example, or press Add under the tree." if nothing
                           else "No problems found.")
        self.empty.setVisible(not self.count())
        self.list.setVisible(bool(self.count()))
        self.counts_changed.emit(*self.counts())

    def _go(self, item, _column=0):
        self.document.select(self.document.nearest(item.data(0, ROLE)))
