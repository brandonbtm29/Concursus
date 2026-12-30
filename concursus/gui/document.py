"""The open model file: its text, what the text means, what is wrong with it, and one undo history.

The text is the only state that is saved. The tree, the forms and the raw editor all show this one
``Document`` and change it through ``set``, ``remove``, ``insert`` or ``set_text``, so every view follows
every edit and each edit is one step of Undo.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from PySide6 import QtCore, QtGui

from .. import yamlio
from ..validate import Problem, validate_text

SECTIONS = (("parameters", "parameters", "Parameters"), ("geometry", "geometry", "Shape"),
            ("materials", "materials", "Materials"), ("physics", "physics_group", "Physics"), ("mesh", "mesh", "Mesh"),
            ("study", "study", "Study"), ("outputs", "outputs", "Outputs"), ("plots", "plots", "Views"),
            ("sweeps", "sweeps", "Sweeps"))
ORDER = ("name", "notes", "geometry", "parameters", "T_ref", "thickness", "order", "backend", "mesh", "materials",
         "physics", "study", "outputs", "plots", "sweeps")      # where a new section goes in the file
VIEW_WORDS = {"field": "heat map", "profile": "line profile", "history": "history", "slice": "slice",
              "surface": "surface", "geometry": "shape", "auto": "automatic"}
UNREADABLE = "The file text cannot be read as it stands. Fix it in the text editor first, then change settings here."
_MISSING = object()


@dataclass
class Node:
    """One entry of the model tree. ``path`` is the key of the model file that it stands for."""
    path: tuple
    kind: str
    label: str
    status: str = "ok"          # ok, warning, error, off
    children: list = field(default_factory=list)
    hint: str = ""


def dotted(path):
    """A path the way a person writes it: physics[0].boundaries.inlet"""
    out = ""
    for k in path:
        out += f"[{k}]" if isinstance(k, int) else f".{k}" if out else str(k)
    return out


def _pick(table, key, default=None):
    """table[key], also when the file holds something odd where a name should be."""
    return table.get(key, default) if isinstance(key, str) else default


def _words(v):
    return ", ".join(str(x) for x in v) if isinstance(v, (list, tuple)) else "" if v is None else str(v)


def _at(value, path):
    """What stands at a path of the model, or None."""
    for k in path:
        try:
            value = value[k]
        except (KeyError, IndexError, TypeError):
            return None
    return value


class _Edit(QtGui.QUndoCommand):
    """One change of the whole text, kept as the text before and after."""

    def __init__(self, doc, old, new, label):
        super().__init__(label)
        self.doc, self.old, self.new = doc, old, new
        self.before = doc.selection                             # what was selected before it

    def redo(self):
        self.doc._step(self.new, None)

    def undo(self):
        self.doc._step(self.old, self.before)


class Document(QtCore.QObject):
    changed = QtCore.Signal()               # the text or what it means changed
    problems_changed = QtCore.Signal()
    selected = QtCore.Signal(tuple)         # path of the selected node

    def __init__(self, parent=None):
        super().__init__(parent)
        self.text, self.path, self.spec, self.problems = "", None, {}, []
        self.selection, self.last_edit = (), None
        self.undo_stack = QtGui.QUndoStack(self)
        self._good, self._spans, self._geo, self._names = {}, None, None, None
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(300)
        self._timer.timeout.connect(self.validate_now)

    # ---- files
    def load(self, path):
        path = Path(path)
        self._open(path.read_text(encoding="utf-8"), path)

    def new(self, text=""):
        self._open(text, None)

    def save(self, path=None):
        path = Path(path) if path else self.path
        if path is None:
            raise ValueError("the model has no file name yet, so give one")
        path.write_text(self.text, encoding="utf-8")
        self.path = path
        self.undo_stack.setClean()
        self.changed.emit()

    def _open(self, text, path):
        self.undo_stack.clear()
        self.path, self.selection, self.last_edit = path, (), None
        self._show(text)
        self.validate_now()
        self.selected.emit(())

    @property
    def dirty(self):
        """True when the text differs from what was last saved or opened."""
        return not self.undo_stack.isClean()

    # ---- the text and what it means
    def _show(self, text):
        self.text, self._spans = text, None
        try:
            spec = yamlio.load(text)
            spec = {} if spec is None else spec
        except Exception:                                       # noqa: BLE001
            spec = None
        self.spec = spec if isinstance(spec, dict) else None
        if self.spec is not None:
            self._good = self.spec
        self.changed.emit()
        self._timer.start()

    def validate_now(self):
        """Check the model at once. Edits call this by themselves after a short pause."""
        self._timer.stop()
        _, problems = validate_text(self.text)
        self.problems = list(problems)
        if self.spec is None and not self.problems:
            self.problems = [Problem((), "This is not a model file. A model file is a list of named sections.")]
        self.problems_changed.emit()

    def problems_at(self, path):
        """The problems at this path or at anything under it."""
        path = tuple(path)
        return [p for p in self.problems if tuple(p.path)[:len(path)] == path]

    def _refuse(self, message):
        self.problems = [p for p in self.problems if p.message != message] + [Problem((), message)]
        self.problems_changed.emit()
        return False

    def _push(self, text, label):
        if text != self.text:
            self.undo_stack.push(_Edit(self, self.text, text, label))
        return True

    def set_text(self, text):
        """The whole text, from the raw editor. One undo step."""
        return self._push(text, "Edit the text")

    def get(self, path, default=None):
        """The value at a path of the model. While the text cannot be read this is the last value that could."""
        cur = self._good
        for k in path:
            if isinstance(cur, dict) and k in cur:
                cur = cur[k]
            elif isinstance(cur, list) and isinstance(k, int) and -len(cur) <= k < len(cur):
                cur = cur[k]
            else:
                return default
        return cur

    def _write(self, path, edit, label):
        if self.spec is None:
            return self._refuse(UNREADABLE)
        try:
            text = edit(self.text)
        except Exception as e:                                  # noqa: BLE001
            return self._refuse(f"{dotted(path)} was not changed because {e}.")
        self.last_edit = tuple(path)
        return self._push(text, f"{label} {dotted(path)}")

    def set(self, path, value):
        """Change or add one value. Comments and layout of the file stay; one undo step. None removes the key."""
        path = tuple(path)
        if value is None:
            return self.remove(path)
        old = self.get(path, _MISSING)
        if self.spec is not None and old is not _MISSING and type(old) is type(value) and old == value:
            return True
        edit = self._placed(path, value) or (lambda t: yamlio.set_value(t, path, value))
        return self._write(path, edit, "Change" if old is not _MISSING else "Add")

    def _placed(self, path, value):
        """The edit that writes a section the file does not have yet at the place where it usually stands."""
        if self.spec is None or not path or path[0] in self.spec or path[0] not in ORDER:
            return None
        if any(k != 0 for k in path[1:] if isinstance(k, int)):
            return None
        i = ORDER.index(path[0])
        after = next((k for k in reversed(ORDER[:i]) if k in self.spec), None)
        before = next((k for k in ORDER[i + 1:] if k in self.spec), None)
        for k in reversed(path[1:]):
            value = [value] if isinstance(k, int) else {k: value}
        return lambda t: yamlio.insert_value(t, path[:1], value, after, before)

    def insert(self, path, value, after=None):
        """Add a list item at an index, pushing later items down, or a new key, right after ``after`` if given."""
        path = tuple(path)
        return self._write(path, lambda t: yamlio.insert_value(t, path, value, after), "Add")

    def duplicate(self, path, to, after=None):
        """Copy what is at ``path`` to the new place ``to``, written the way the original is."""
        path, to = tuple(path), tuple(to)
        return self._write(to, lambda t: yamlio.copy_value(t, path, to, after), "Copy to")

    def remove(self, path):
        """Delete a key or a list item."""
        path = tuple(path)
        if self.spec is not None and self.get(path, _MISSING) is _MISSING:
            return True
        done = self._write(path, lambda t: yamlio.delete_value(t, path), "Delete")
        if done and self.selection[:len(path)] == path:
            self.select(self.nearest(path[:-1]))
        return done

    def span(self, path):
        """(first line, last line) of a key in the text, 0-based and inclusive, or None when it is not in the file."""
        if self._spans is None:
            self._spans = yamlio.line_spans(self.text)
        return self._spans.get(tuple(path)) if path else None

    # ---- selection
    def select(self, path):
        path = tuple(path)
        if path != self.selection:
            self.selection, self.last_edit = path, None
            self.selected.emit(path)

    def _step(self, text, other):
        """Show another text and keep the entry selected that was, by its content when a list got longer or shorter and by its
        place among its neighbours when it has another name. When it is gone, select ``other`` or what is nearest."""
        path, was = self.selection, self._good
        self._show(text)
        for k, key in enumerate(path):
            a, b, entry = _at(was, path[:k]), _at(self._good, path[:k]), _at(was, path[:k + 1])
            if isinstance(a, list) and isinstance(b, list) and len(a) != len(b) and entry is not None and entry in b:
                to = key if key < len(b) and b[key] == entry else b.index(entry)
                return self.select((*path[:k], to, *path[k + 1:]))
            if isinstance(a, dict) and isinstance(b, dict) and len(a) == len(b) and key in a and key not in b:
                name = list(b)[list(a).index(key)]
                if name not in a:
                    return self.select((*path[:k], name, *path[k + 1:]))
        if self.spec is not None and _at(self._good, path) is None and self.node(path) is None:
            other = path if other is None else other
            self.select(other if self.node(other) is not None else self.nearest(other))

    def nearest(self, path):
        """Path of the deepest tree node that holds this path."""
        path, node = tuple(path), self.nodes()
        while True:
            inner = next((c for c in node.children if path[:len(c.path)] == c.path), None)
            if inner is None:
                return node.path
            node = inner

    def node(self, path):
        """The tree node with exactly this path, or None."""
        path, todo = tuple(path), [self.nodes()]
        while todo:
            n = todo.pop()
            if n.path == path:
                return n
            todo += n.children
        return None

    # ---- names
    def _geometry(self):
        spec = self._good
        key = repr((spec.get("geometry"), spec.get("parameters")))
        if self._geo is None or self._geo[0] != key:
            try:
                from ..validate import shape_of
                g = shape_of(spec)                              # refuses sizes the CAD kernel crashes on
                if g is None:
                    raise ValueError("no shape")
                self._geo = (key, g.domains(), g.boundaries(), g.dim, list(g.params))
            except Exception:                                   # noqa: BLE001
                self._geo = (key, [], [], None, [])
        return self._geo

    def domains(self):
        """Domain names of the shape, or [] while the shape is not valid."""
        return list(self._geometry()[1])

    def boundaries(self):
        return list(self._geometry()[2])

    def _known(self):
        spec = self._good
        if self._names is None or self._names[0] is not spec:
            params = spec.get("parameters")
            names, solved, fields = [str(k) for k in params] if isinstance(params, dict) else [], [], {}
            try:
                from ..model import Model
                m = Model(spec, check_units=False)
                fields = {f.name: f.unit for f in m.fields.values()}
                solved = list(m.derived_names())
                names += [*m.geometry.params, *solved]
            except Exception:                                   # noqa: BLE001
                names += self._geometry()[4]
                fields = self._fields_alone(spec)
            self._names = (spec, list(dict.fromkeys(names)), solved, fields)
        return self._names

    @staticmethod
    def _fields_alone(spec):
        """{solved field: unit} of a model with a fault that keeps it from being built: each physics is tried by itself."""
        from ..model import Model
        from ..physics import PHYSICS
        out = {}
        for ps in spec.get("physics") if isinstance(spec.get("physics"), list) else []:
            for shape in (spec.get("geometry"), None):
                try:
                    ps = {k: v for k, v in ps.items() if k == "type" or k in {p.name for p in PHYSICS[ps["type"]].params}}
                    m = Model({"geometry": shape, "physics": [ps]}, check_units=False)
                    out.update({f.name: f.unit for f in m.fields.values()})
                    break
                except Exception:                               # noqa: BLE001
                    continue
        return out

    def names(self):
        """Names usable in expressions: parameters, dimensions of the shape, solved fields and derived quantities."""
        return list(self._known()[1])

    def quantities(self):
        """Solved fields first, then derived quantities: what an output or a view can show. [] while the model
        cannot be built."""
        return list(self._known()[2])

    def field_unit(self, name):
        """The SI unit of a solved field, '' for a plain number and None where it can be anything or is not known."""
        return self._known()[3].get(name)

    # ---- the tree
    def nodes(self):
        """The model tree. Sections that are not in the file are there too, with status off."""
        spec = self._good
        name = spec.get("name") or (self.path.name if self.path else "Untitled model")
        root = Node((), "model", str(name), hint=self.path.name if self.path else "not saved yet")
        for key, kind, label in SECTIONS:
            value = spec.get(key)
            n = Node((key,), kind, label, "off" if value in (None, "", {}, []) else "ok")
            try:
                getattr(self, "_fill_" + kind)(n, value)
            except Exception:                                   # noqa: BLE001  (odd text must not break the tree)
                pass
            root.children.append(n)
        if self.empty():
            root.status = "off"
        self._status(root)
        return root

    def empty(self):
        """True while nothing is in the model file yet."""
        return self.spec is not None and not self.spec

    def _status(self, node):
        levels = {p.level for p in self.problems_at(node.path)}
        node.status = "error" if "error" in levels else "warning" if "warning" in levels else node.status
        for c in node.children:
            self._status(c)

    def _fill_parameters(self, n, v):
        if isinstance(v, dict) and v:
            n.hint = f"{len(v)} named values" if len(v) > 1 else "1 named value"

    def _fill_geometry(self, n, v):
        from ..geometry import TEMPLATES
        v = v if isinstance(v, dict) else {"template": "rectangle"} if not v and not self.empty() else {}
        name = v.get("template")
        n.hint = (TEMPLATES[name].label if _pick(TEMPLATES, name) else str(name) if name else
                  "Shape list" if "shapes" in v else "STEP file" if "step" in v else "")

    def _fill_materials(self, n, v):
        if isinstance(v, dict):
            for d, m in v.items():
                hint = m if isinstance(m, str) else (m.get("base") or "own values") if isinstance(m, dict) else ""
                n.children.append(Node(("materials", d), "material", str(d), hint=str(hint)))
        elif v:
            n.hint = f"{v} everywhere"

    def _fill_physics_group(self, n, v):
        from ..physics import PHYSICS
        for i, ps in enumerate(v if isinstance(v, list) else []):
            ps = ps if isinstance(ps, dict) else {}
            cls = _pick(PHYSICS, ps.get("type"))
            label = cls.label if cls else str(ps.get("type") or "No type yet")
            if ps.get("domains"):
                label += " in " + _words(ps["domains"])
            node = Node(("physics", i), "physics", label, hint=str(ps.get("name") or ""))
            labels = {b.name: b.label for b in cls.bcs} if cls else {}
            bnds = ps.get("boundaries")
            for b, bc in (bnds if isinstance(bnds, dict) else {}).items():
                for j, it in enumerate(bc if isinstance(bc, list) else [bc]):
                    kind = it.get("type") if isinstance(it, dict) else None
                    path = ("physics", i, "boundaries", b) + ((j,) if isinstance(bc, list) else ())
                    node.children.append(Node(path, "boundary", f"{b}: {_pick(labels, kind, kind or 'no type yet')}"))
            n.children.append(node)

    def _fill_mesh(self, n, v):
        h = v.get("h") if isinstance(v, dict) else None
        n.hint = f"size {h}" if h not in (None, "") else "automatic size"

    def _fill_study(self, n, v):
        try:
            from ..schema import STUDY_TYPES as types
        except ImportError:
            types = {}
        v = v if isinstance(v, dict) else {}
        steps = v.get("steps")
        if isinstance(steps, list):
            n.hint = f"{len(steps)} steps" if len(steps) != 1 else "1 step"
            for j, s in enumerate(steps):
                s = s if isinstance(s, dict) else {}
                kind = s.get("type", "stationary")
                n.children.append(Node(("study", "steps", j), "step", f"Step {j + 1}: {_pick(types, kind, kind)}",
                                       hint=_words(s.get("physics")) or "all physics"))
        else:
            kind = v.get("type", "stationary")
            n.hint = str(_pick(types, kind, kind))

    def _fill_outputs(self, n, v):
        for name, o in (v if isinstance(v, dict) else {}).items():
            if isinstance(o, dict):
                kind, on = o.get("kind", "average"), o.get("on")
                hint = f"= {o.get('expr', '')}" if kind == "formula" else \
                    f"{kind} of {o.get('expr', '')}" + (f" on {_words(on)}" if on else "")
            else:
                hint = f"= {o}"
            n.children.append(Node(("outputs", name), "output", str(name), hint=hint))

    def _fill_plots(self, n, v):
        dim = self._geometry()[3]
        for k, p in enumerate(v if isinstance(v, list) else []):
            p = p if isinstance(p, dict) else {}
            kind = p.get("kind", "auto")
            if kind == "auto" and dim:
                kind = {1: "profile", 2: "field", 3: "surface"}[dim]
            what = _words(p.get("names")) if kind == "history" and p.get("names") else p.get("expr")
            parts = (what, _pick(VIEW_WORDS, kind, kind))
            label = p.get("title") or ", ".join(str(x) for x in parts if x not in (None, ""))
            n.children.append(Node(("plots", k), "plot", str(label), hint="hidden" if p.get("show") is False else ""))

    def _fill_sweeps(self, n, v):
        for name, s in (v if isinstance(v, dict) else {}).items():
            params = s.get("parameters") if isinstance(s, dict) else None
            n.children.append(Node(("sweeps", name), "sweep", str(name),
                                   hint=_words(list(params)) if isinstance(params, dict) else ""))
