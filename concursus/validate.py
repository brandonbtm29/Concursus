"""Checks a model description and lists every problem with the path of the setting at fault.

``validate`` never meshes and never raises. It walks the description section by section the way the
solver reads it, then tries every expression with stand-in values for fields, coordinates and time, so
that an unknown name, a missing boundary value or a material without a needed property shows up before
anything is solved. An error means the model will not run as written or names something that does not
exist. A warning means a setting has no effect or the result may not be what was meant.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from difflib import get_close_matches

from . import dimensions, schema
from .expr import CONSTANTS, ExprError, PyMath, evaluate, names_in, numeric
from .geometry import COUNTS, PRIMITIVES, TEMPLATES, build_geometry
from .materials import LIBRARY
from .model import KERNEL, TOP_KEYS, Model
from .physics import PHYSICS
from .physics.base import Context


@dataclass
class Problem:
    path: tuple                 # path into the spec, e.g. ("physics", 0, "boundaries", "inlet", "T"); () is the whole file
    message: str                # one plain sentence
    level: str = "error"        # "error" or "warning"
    line: int | None = None     # 0-based line, only for YAML syntax errors


def validate_text(text):
    """Parse model file text and validate it: (spec, problems). The spec is None when the text is not a
    model description at all, and the one problem then carries the line of a syntax error."""
    from . import yamlio
    try:
        spec = yamlio.load(text)
    except Exception as exc:                                    # noqa: BLE001  (whatever the YAML reader raises)
        mark = getattr(exc, "problem_mark", None)
        line = getattr(mark, "line", None)
        what = getattr(exc, "problem", None) or str(exc).splitlines()[0]
        where = f" at line {line + 1}" if line is not None else ""
        return None, [Problem((), f"The file cannot be read{where}: {what}.", "error", line)]
    if spec is None:
        return None, [Problem((), "The file is empty, and a model needs at least a geometry and one physics.")]
    if not isinstance(spec, dict):
        return None, [Problem((), "This is not a model file, which starts with sections such as geometry and physics.")]
    return spec, validate(spec)


def shape_of(spec):
    """The built shape of a model description, or None while it cannot be built. It is safe to call on a
    file that is being edited: sizes the CAD kernel is known to crash on are refused first, and the shape
    is remembered, so asking again for its ``domains()`` and ``boundaries()`` costs nothing."""
    check = _Check(spec if isinstance(spec, dict) else {})
    try:
        check.top()
        check.parameters()
        check.geometry()
    except Exception:                                           # noqa: BLE001
        return None
    return check.geo


def validate(spec):
    """Every problem of a model description, as a list of ``Problem``. Empty means it should run."""
    if not isinstance(spec, dict):
        return [Problem((), "This is not a model file, which starts with sections such as geometry and physics.")]
    check = _Check(spec)
    for part in (check.top, check.parameters, check.geometry, check.scalars, check.materials, check.physics,
                 check.probe, check.units, check.expressions, check.mesh, check.study, check.outputs, check.plots, check.sweeps,
                 check.finish):
        try:
            part()
        except Exception:                                       # noqa: BLE001  (a check must never raise)
            where = {"top": (), "probe": (), "expressions": (), "finish": (), "scalars": ()}.get(part.__name__,
                                                                                                    (part.__name__,))
            check.add(where, "This part is not written the way a model file expects, so it could not be checked fully.",
                      "warning")
    return check.problems


# ---------------------------------------------------------------- trying expressions without a mesh

class _NeedsMesh(Exception):
    pass


class _Probe(Model):
    """A model that refuses to mesh: whatever needs the mesh is left unchecked. ``_Check.units`` looks at the units."""

    def __init__(self, spec, geometry=None):
        super().__init__(spec, geometry, check_units=False)

    @property
    def mesh(self):
        raise _NeedsMesh()


class _Any:
    """Stands in for a field value, a coordinate or the time."""

    def _same(self, *_):
        return self

    __add__ = __radd__ = __sub__ = __rsub__ = __mul__ = __rmul__ = __truediv__ = __rtruediv__ = _same
    __pow__ = __rpow__ = __neg__ = __pos__ = __abs__ = _same

    def _true(self, _):
        return True

    __lt__ = __le__ = __gt__ = __ge__ = _true


_ANY = _Any()


class _DryMath:
    """The functions of the expression language on stand-in values. Plain numbers are computed for real."""

    @staticmethod
    def call(name, *a):
        if all(isinstance(v, float) for v in a):
            try:
                return float(PyMath.call(name, *a))
            except (ValueError, ArithmeticError) as exc:
                raise ExprError(f"{name}({', '.join(f'{v:g}' for v in a)}) cannot be computed: {exc}") from None
        return _ANY

    @staticmethod
    def compare(op, a, b):
        if isinstance(a, float) and isinstance(b, float):
            return (b - a) if op == "<" else (a - b)
        return _ANY

    @staticmethod
    def both(a, b):
        return _ANY


class _Dry:
    """What a backend supplies to a residual, without a mesh: every field value is a stand-in."""
    M = _DryMath

    def __init__(self, transient=False):
        self.transient = transient

    def _any(self, *_):
        return _ANY

    coord = normal = h = time = value = deriv = laplacian = test = test_deriv = incident = _any

    def dt(self, name):
        return _ANY if self.transient else 0.0

    def dtt(self, name):
        return 0.0

    def past(self, name):
        return (_ANY,) * 4 if self.transient else (0.0,) * 4


def _attempt(fn):
    """None when ``fn`` runs (or stops only because it needs the mesh), else the reason it cannot."""
    try:
        fn()
    except _NeedsMesh:
        return None
    except ExprError as exc:
        return str(exc)
    except (ZeroDivisionError, OverflowError) as exc:
        return f"this cannot be computed: {exc}"
    except RecursionError:
        return "this is defined in terms of itself"
    except Exception:                                           # noqa: BLE001  (not a fault of the model file)
        return None
    return None


def _syntax(text):
    """The reason an expression cannot be read, whatever its names stand for, or None."""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return None
    if not isinstance(text, str):
        return "a number or an expression is expected here"
    try:
        evaluate(text, lambda name: _ANY, _DryMath)
    except ExprError as exc:
        # the points of pw(...) may be parameters, which are only numbers once the names are known
        return None if "pw(" in str(exc) else str(exc)
    except Exception:                                           # noqa: BLE001
        return None
    return None


# ---------------------------------------------------------------- wording

def _plain(msg):
    """An error message of the package as a sentence."""
    msg = str(msg).strip()
    msg = msg[:1].upper() + msg[1:]
    return msg if msg.endswith((".", "?", "!")) else msg + "."


def _list(names, limit=10):
    names = [str(n) for n in names]
    if len(names) > limit:
        names = names[:limit] + [f"{len(names) - limit} more"]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _near(word, options):
    hit = get_close_matches(str(word), [str(o) for o in options], 1, 0.6)
    return f", did you mean {hit[0]}?" if hit else ""


def _or(word, options, otherwise):
    """', did you mean x?' when a known name is close, else ``otherwise``."""
    return _near(word, options) or otherwise


def _unknown(what, word, options, having="there is"):
    """'There is no <what> '<word>', did you mean x?' or '..., there is a, b and c.'"""
    near = _near(word, options)
    return f"There is no {what} '{word}'{near}" if near else f"There is no {what} '{word}', {having} {_list(options)}."


_DOMAIN = re.compile(r" in the domain '[^']*'")


def _key(msg):
    """A message without the domain it was met in, to recognise the same fault found twice."""
    return _DOMAIN.sub("", str(msg))


def _blank(v):
    return v is None or v == ""


def _k(v):
    """A value from the file as something that can be looked up among names: a list or the like matches none."""
    try:
        hash(v)
    except TypeError:
        return repr(v)
    return v


def _is_bool(v):
    return isinstance(v, bool)


_GEOMETRIES: dict = {}


def _used(geo, parameters):
    """The parameters a geometry section depends on, directly or through other parameters."""
    todo, seen = [geo], {}
    while todo:
        v = todo.pop()
        if isinstance(v, dict):
            todo += [*v.keys(), *v.values()]
        elif isinstance(v, (list, tuple)):
            todo += list(v)
        elif isinstance(v, str):
            try:
                names = names_in(v)
            except Exception:                                   # noqa: BLE001  (not an expression: a name or a path)
                names = {v} if v in parameters else set()
            for n in names:
                if n in parameters and n not in seen:
                    seen[n] = parameters[n]
                    todo.append(parameters[n])
    return sorted(seen.items(), key=lambda kv: kv[0])


def _geometry(geo, parameters):
    """(shape, error) of a geometry section, remembered so that edits elsewhere do not rebuild the shape:
    a 3D shape with many parts can take seconds to build."""
    key = repr((geo, _used(geo, parameters)))
    if key not in _GEOMETRIES:
        if len(_GEOMETRIES) >= 12:
            _GEOMETRIES.pop(next(iter(_GEOMETRIES)))
        try:
            with KERNEL:
                _GEOMETRIES[key] = (build_geometry(copy.deepcopy(geo), dict(parameters)), None)
        except ExprError as exc:
            _GEOMETRIES[key] = (None, _plain(exc))
        except Exception:                                       # noqa: BLE001  (the CAD kernel's own errors)
            _GEOMETRIES[key] = (None, "The shape cannot be built from these values.")
    return _GEOMETRIES[key]


# ---------------------------------------------------------------- the checks

class _Check:
    def __init__(self, spec):
        self.spec, self.problems, self.said = spec, [], set()
        self.broken = set()             # parameters and materials at fault, whose users are not blamed again
        self.follows = set()            # faults inside parameters, met again wherever the parameter is used
        self.unsure = set()             # physics entries whose domains are at fault, so where they apply is not known
        self.params = {}                # parameters that can be used
        self.dims = {}                  # geometry dimensions
        self.geo = None                 # the built shape, or None
        self.domains, self.boundaries = [], []
        self.clean = {}                 # the description without what was found at fault
        self.kept = []                  # (index in the file, cleaned physics entry)
        self.model = None               # a model of the clean description that never meshes
        self.phys = []                  # (index in the file, physics object of that model)

    # ---- bookkeeping
    def add(self, path, message, level="error", raw=None):
        path = tuple(path)
        if any(p.path == path and p.message == message for p in self.problems):
            return
        self.problems.append(Problem(path, message, level))
        if raw is not None:
            self.said.add(_key(raw))

    def errors(self, under=()):
        return [p for p in self.problems if p.level == "error" and p.path[:len(under)] == tuple(under)]

    @property
    def table(self):
        """Names usable where a plain number is needed."""
        return {**self.params, **self.dims}

    def section(self, name, kind, what):
        """A top-level section if it has the right type, else None (with a problem when it is of another type)."""
        v = self.spec.get(name)
        if v is None or isinstance(v, kind):
            return v
        self.add((name,), f"The section {name} must be {what}.")
        return None

    def number(self, value, path, positive=False, whole=False, table=None):
        """The value as a plain number, or None with a problem added."""
        try:
            v = numeric(value, self.table if table is None else table)
        except ExprError as exc:
            if not self.consequence(exc):
                self.add(path, self.explain(exc), raw=exc)
            return None
        except Exception:                                       # noqa: BLE001
            self.add(path, "A number or an expression is expected here.")
            return None
        if positive and not v > 0:
            self.add(path, f"This must be larger than zero, and it is {v:g}.")
            return None
        if whole and v != int(v):
            self.add(path, f"This must be a whole number, and it is {v:g}.")
            return None
        return v

    def consequence(self, msg):
        """Whether a fault only repeats one already reported for a parameter."""
        m = re.search(r"unknown name '([^']+)'", str(msg))
        return _key(msg) in self.follows or bool(m and m.group(1) in self.broken)

    def explain(self, msg, extra=()):
        """An expression error as a sentence, with the nearest known name when a name is unknown."""
        text = _plain(msg)
        m = re.search(r"unknown name '([^']+)'", str(msg))
        if m:
            near = _near(m.group(1), [*self.names(), *extra])
            if near:
                text = text[:-1] + near
        return text

    def names(self):
        out = [*self.params, *self.dims, *CONSTANTS]
        if self.model is not None:
            out += [*self.model.derived_names(), *self.model.axes, "t"]
        return out

    def ctx(self, domain, boundary=None, transient=False):
        return Context(self.model, _Dry(transient), domain, boundary)

    def fails(self, value, domains, boundary=None, everywhere=True):
        """The reason an expression cannot be evaluated: in any of ``domains`` when it must hold in all of
        them (``everywhere``), else only when it holds in none."""
        first = None
        for d in domains:
            msg = _attempt(lambda d=d: self.ctx(d, boundary).ev(value))
            if msg is None and not everywhere:
                return None
            if msg is not None and first is None:
                first = msg
                if everywhere:
                    return first
        return first

    def expression(self, value, path, domains, boundary=None, everywhere=True, soft=()):
        """Check one written expression; True when it is fine. A reason that contains one of ``soft``
        gives a warning only."""
        if isinstance(value, (list, tuple, dict)):
            self.add(path, "One number or expression is expected here, not a list.")
            return False
        msg = _syntax(value) or (self.fails(value, domains, boundary, everywhere) if self.model is not None else None)
        if msg and not self.consequence(msg):
            self.add(path, self.explain(msg), "warning" if any(w in msg for w in soft) else "error", raw=msg)
        return not msg

    # ---- top level
    def top(self):
        for k in self.spec:
            if k not in TOP_KEYS:
                self.add((k,), f"A model file has no section '{k}'" + _or(k, TOP_KEYS, f", only {_list(sorted(TOP_KEYS), 20)}."))
        self.clean = {k: copy.deepcopy(v) for k, v in self.spec.items() if k in TOP_KEYS}
        backend = self.spec.get("backend")
        if backend is not None and backend not in ("ngsolve", "ng"):
            self.add(("backend",), f"There is no backend '{backend}', so leave this out to use NGSolve.")
            self.clean.pop("backend", None)

    def parameters(self):
        self.clean.pop("parameters", None)
        params = self.section("parameters", dict, "a list of names with a value each, e.g. U: 0.02[m/s]")
        for name, value in (params or {}).items():
            path = ("parameters", name)
            if name in ("t", "x", "y", "z", "r"):
                self.add(path, f"The name {name} is taken by time or a coordinate, so give this parameter another name.")
                continue
            self.broken.add(name)
            if not isinstance(name, str) or not name.isidentifier():
                self.add(path, f"The name '{name}' cannot be used in expressions, which take letters, digits and "
                         "underscores, starting with a letter.", "warning")
            if _blank(value):
                self.add(path, f"The parameter {name} has no value.")
                continue
            msg = _syntax(value)
            if msg:
                self.add(path, _plain(msg), raw=msg)
                continue
            self.params[name] = value
            self.broken.discard(name)
        self.clean["parameters"] = dict(self.params)
        self.units(under=("parameters",))

    def geometry(self):
        geo = self.spec.get("geometry")
        self.clean.pop("geometry", None)
        if geo is None or geo == {}:
            geo = {"template": "rectangle"}
            self.add(("geometry",), "No geometry is given, so a square of 1 m is used.", "warning")
        elif not isinstance(geo, dict):
            return self.add(("geometry",), "The geometry is written as a template with its dimensions, "
                            "e.g. template: rectangle.")
        given = geo.get("params")
        if given is not None and not isinstance(given, dict):
            return self.add(("geometry", "params"), "Dimensions are a list of names with a value each, e.g. W: 40[mm].")
        given = given or {}
        for k in given:
            if k in ("t", "x", "y", "z", "r"):
                self.add(("geometry", "params", k), f"The name {k} is taken by time or a coordinate.")
        before = len(self.errors(("geometry",)))
        if "template" in geo:
            self._template(geo, given)
        elif "shapes" in geo:
            self._shapes(geo, given)
        elif "step" not in geo:
            return self.add(("geometry",), "The geometry needs a template, a list of shapes or a STEP file.")
        used = {"template": ("template", "params", "axisymmetric"),
                "shapes": ("shapes", "params", "dim", "axisymmetric", "select"), "step": ("step", "scale")}[
            "template" if "template" in geo else "shapes" if "shapes" in geo else "step"]
        for k in geo:
            if k not in used:
                self.add(("geometry", k), f"The setting '{k}' has no effect on this kind of geometry.", "warning")
        if len(self.errors(("geometry",))) == before:
            self.units(under=("geometry",))             # before the shape is built: 25[kg] for a width would be 25 m
        if len(self.errors(("geometry",))) > before:
            return
        self.geo, msg = _geometry(geo, self.params)
        if self.geo is None:
            return self.add(("geometry",), msg)
        self.domains, self.boundaries = self.geo.domains(), self.geo.boundaries()
        self.dims = dict(self.geo.params)
        self.clean["geometry"] = copy.deepcopy(geo)

    def _template(self, geo, given):
        t = TEMPLATES.get(geo["template"]) if isinstance(geo["template"], str) else None
        if t is None:
            return self.add(("geometry", "template"), _unknown("shape template", geo["template"], TEMPLATES))
        for k in given:
            if k not in t.params:
                self.add(("geometry", "params", k), f"The template {t.name} has no dimension '{k}', only {_list(t.params)}.")
        if self.errors(("geometry",)):
            return
        table = {**self.params, **{k: given.get(k, d) for k, (d, _) in t.params.items()}}
        for k in t.params:
            path = ("geometry", "params", k) if k in given else ("geometry", "params")
            if isinstance(table[k], str) and table[k].strip() == k:     # its own name means the parameter of that name
                if k not in self.params:
                    self.add(path, f"The dimension {k} refers to a parameter {k}, and there is none.")
                    continue
                table[k] = self.params[k]
        for k in t.params:
            path = ("geometry", "params", k) if k in given else ("geometry", "params")
            if not any(p.path == path for p in self.problems):
                v = self.number(table[k], path, table=table)
                if v is not None and v < 0:
                    self.add(path, f"The dimension {k} is negative, {v:g}.")
                elif v == 0 and t.group == "3D" and k not in COUNTS:
                    # the CAD kernel can crash the program on a 3D shape with a length of zero
                    self.add(path, f"The dimension {k} must be larger than zero.")

    def _shapes(self, geo, given):
        shapes, dim = geo["shapes"], geo.get("dim", 2)
        if dim not in (2, 3):
            return self.add(("geometry", "dim"), "A shape list is drawn in 2 or 3 dimensions.")
        if not isinstance(shapes, list) or not shapes:
            return self.add(("geometry", "shapes"), "The shape list needs at least one shape, e.g. kind: rectangle.")
        table = {**self.params, **given}
        for k, v in given.items():
            self.number(v, ("geometry", "params", k), table=table)
        for j, item in enumerate(shapes):
            path = ("geometry", "shapes", j)
            if not isinstance(item, dict):
                self.add(path, "A shape is written with its kind and sizes, e.g. kind: rectangle, w: 1, h: 2.")
                continue
            kind = _k(item.get("kind"))
            if kind not in PRIMITIVES[dim]:
                self.add(path + ("kind",), _unknown(f"{dim}D shape", kind, PRIMITIVES[dim]))
                continue
            if item.get("op", "add") not in ("add", "cut", "embed"):
                self.add(path + ("op",), f"There is no operation '{item['op']}', only add, cut and embed.")
            known = schema.keys(schema.shape_params(kind, dim))
            for k, v in item.items():
                if k not in known:
                    self.add(path + (k,), f"A {kind} has no setting '{k}', so it has no effect.", "warning")
                elif k == "points":
                    ok = isinstance(v, list) and len(v) >= 3 and all(isinstance(q, (list, tuple)) and len(q) == 2 for q in v)
                    if not ok:
                        self.add(path + (k,), "A polygon needs three or more corner points, each as [x, y].")
                    else:
                        for n, q in enumerate(v):
                            for c in (0, 1):
                                self.number(q[c], path + (k, n, c), table=table)
                elif k == "repeat":
                    if not isinstance(v, dict):
                        self.add(path + (k,), "A repeat pattern is written as counts and steps, e.g. nx: 3, dx: 2[mm].")
                    else:
                        for kk, vv in v.items():
                            self.number(vv, path + (k, kk), table=table)
                elif k not in ("kind", "op", "domain", "boundary", "axis"):
                    # a size must be above zero: the CAD kernel can crash the program on a negative radius or width
                    self.number(v, path + (k,), positive=k not in ("x", "y", "z"), table=table)
            for k in PRIMITIVES[dim][kind]:
                if k not in item and k not in ("x", "y", "z", "axis"):
                    self.add(path, f"The {kind} needs a value for '{k}'.")
        sel = geo.get("select")
        if sel is not None and not isinstance(sel, dict):
            self.add(("geometry", "select"), "Selections are a list of boundary names with a test each, e.g. inlet: x<1e-6.")

    def units(self, under=None):
        """Values whose unit does not fit the setting they stand in."""
        for path, message, level in dimensions.check(self.spec, self.model, under):
            self.add(path, message, level)

    def scalars(self):
        order = self.spec.get("order")
        if "order" in self.spec and (_is_bool(order) or not isinstance(order, int) or not 1 <= order <= 4):
            self.add(("order",), "The element order is a whole number, usually 2 or 3.")
            self.clean.pop("order", None)
        if "thickness" in self.spec:
            if self.number(self.spec["thickness"], ("thickness",), positive=True) is None:
                self.clean.pop("thickness", None)
        if "T_ref" in self.spec and (_blank(self.spec["T_ref"]) or _syntax(self.spec["T_ref"])):
            self.add(("T_ref",), _plain(_syntax(self.spec["T_ref"]) or "the reference temperature has no value"))
            self.clean.pop("T_ref", None)
        for k in ("name", "notes"):
            if self.spec.get(k) is not None and not isinstance(self.spec[k], (str, int, float)):
                self.add((k,), f"The {k} is plain text.", "warning")

    def materials(self):
        mats = self.section("materials", (str, dict), "a material name, or a list of domains with a material each")
        self.clean.pop("materials", None)
        if mats is None:
            return
        if isinstance(mats, str):
            if mats not in LIBRARY:
                return self.add(("materials",), _unknown("material", mats, LIBRARY, "the library has"))
            self.clean["materials"] = mats
            return
        clean = {}
        for d, m in mats.items():
            path = ("materials", d)
            if self.geo is not None and d not in self.domains and d != "all":
                self.add(path, f"This shape has no domain '{d}', only {_list(self.domains)}.")
                continue
            if m is None:
                continue
            if isinstance(m, str):
                if m not in LIBRARY:
                    self.add(path, _unknown("material", m, LIBRARY, "the library has"))
                    self.broken.add(("material", d))
                    continue
            elif isinstance(m, dict):
                if not _blank(m.get("base")) and _k(m["base"]) not in LIBRARY:
                    self.add(path + ("base",), _unknown("material", m["base"], LIBRARY, "the library has"))
                    self.broken.add(("material", d))
                    m = {k: v for k, v in m.items() if k != "base"}
                for k, v in list(m.items()):
                    if k != "base" and (_blank(v) or _syntax(v)):
                        self.add(path + (k,), _plain(_syntax(v) or f"the property {k} has no value"))
                        self.broken.add(("material", d))
                        m = {kk: vv for kk, vv in m.items() if kk != k}
            else:
                self.add(path, "A material is a library name such as copper, or its properties such as k: 0.6.")
                self.broken.add(("material", d))
                continue
            clean[d] = m
        self.clean["materials"] = clean

    # ---- physics: what can be checked from the entry itself
    def physics(self):
        self.clean.pop("physics", None)
        items = self.section("physics", list, "a list of physics entries, each starting with its type")
        if not items:
            if isinstance(self.spec.get("physics"), list) or "physics" not in self.spec:
                self.add(("physics",), "There is no physics yet, so there is nothing to solve.")
            return
        for i, ps in enumerate(items):
            path = ("physics", i)
            if not isinstance(ps, dict):
                self.add(path, "A physics entry is a list of settings that starts with its type, e.g. type: heat.")
                continue
            cls = PHYSICS.get(ps.get("type")) if isinstance(ps.get("type"), str) else None
            if cls is None:
                self.add(path + ("type",), _unknown("physics", ps.get("type"), PHYSICS))
                continue
            self.kept.append((i, self._physics_entry(i, ps, cls)))

    def _physics_entry(self, i, ps, cls):
        path, clean = ("physics", i), {}
        own = {p.name: p for p in cls.params}
        common = schema.keys(schema.PHYSICS_COMMON) + ["type", "boundaries"]
        for k, v in ps.items():
            if k not in own and k not in common:
                self.add(path + (k,), f"{cls.label} has no setting '{k}'"
                         + _or(k, [*own, *common], f", only {_list([*own, *common], 30)}."))
            elif k in own and not self._setting(path + (k,), own[k], v, cls.label):
                pass
            elif k not in ("domains", "boundaries", "per_domain", "initial", "order"):
                clean[k] = copy.deepcopy(v)
        doms = ps.get("domains")
        if doms is not None:
            if not isinstance(doms, list):
                self.add(path + ("domains",), "The domains are written as a list, e.g. [fluid].")
            else:
                good = []
                for j, d in enumerate(doms):
                    if self.geo is not None and d not in self.domains:
                        self.add(path + ("domains", j), f"This shape has no domain '{d}', only {_list(self.domains)}.")
                        self.unsure.add(i)
                    else:
                        good.append(d)
                if good:
                    clean["domains"] = good
        mine = clean.get("domains") or self.domains
        order = ps.get("order")
        if order is not None:
            if _is_bool(order) or not isinstance(order, int) or not 1 <= order <= 4:
                self.add(path + ("order",), "The element order is a whole number, usually 2 or 3.")
            else:
                clean["order"] = order
        per = ps.get("per_domain")
        if per is not None:
            if not isinstance(per, dict):
                self.add(path + ("per_domain",), "Settings per domain are written as a domain with its settings, "
                         "e.g. chip: {Q: 1e6}.")
            else:
                clean["per_domain"] = self._per_domain(path + ("per_domain",), per, cls, ps, mine)
        init = ps.get("initial")
        if init is not None:
            if not isinstance(init, dict):
                self.add(path + ("initial",), "Starting values are written as a field with its value, e.g. T: 300.")
            else:
                clean["initial"] = {}
                for name, v in init.items():
                    msg = "the starting value is missing" if _blank(v) else _syntax(v)
                    if msg:
                        self.add(path + ("initial", name), _plain(msg), raw=msg)
                    else:
                        clean["initial"][name] = v
        bnds = ps.get("boundaries")
        if bnds is not None:
            if not isinstance(bnds, dict):
                self.add(path + ("boundaries",), "Boundary conditions are written as a boundary name with its condition, "
                         "e.g. left: {type: " + (cls.bcs[0].name if cls.bcs else "...") + "}.")
            else:
                clean["boundaries"] = self._boundaries(path + ("boundaries",), bnds, cls)
        return clean

    def _setting(self, path, p, v, owner):
        """Check a setting that is not an expression; False when the value cannot be used at all."""
        if p.kind == "flag" and not _blank(v) and not _is_bool(v):
            self.add(path, f"The value '{v}' is neither true nor false, which is what {p.label[:1].lower() + p.label[1:]} takes.")
            return False
        if p.kind == "choice" and not _blank(v) and v not in p.choices:
            self.add(path, f"The value '{v}' is not a choice for {p.label[:1].lower() + p.label[1:]}"
                     + _or(v, p.choices, f", which takes {_list(p.choices)}."))
            return False
        if p.kind == "text" and not _blank(v) and (not isinstance(v, str) or not v.isidentifier()):
            self.add(path, f"The name '{v}' cannot be used, because names take letters, digits and underscores, "
                           "starting with a letter.")
            return False
        if p.kind == "species":
            if not isinstance(v, dict) or not v:
                self.add(path, f"{owner} needs at least one species, e.g. A: {{D: 1e-9}}.")
                return False
            for s, props in v.items():
                for k in (props if isinstance(props, dict) else {}):
                    if k not in ("D", "R", "z"):
                        self.add(path + (s, k), f"A species has no setting '{k}', only D, R and z.")
                        return False
        if p.kind in ("expr", "vector") and isinstance(v, dict):
            self.add(path, "A number or an expression is expected here.")
            return False
        return True

    def _per_domain(self, path, per, cls, ps, mine):
        own, clean = {p.name: p for p in cls.params}, {}
        species = ps.get("species") if isinstance(ps.get("species"), dict) else {}
        for d, over in per.items():
            if self.geo is not None and d not in self.domains:
                self.add(path + (d,), f"This shape has no domain '{d}', only {_list(self.domains)}.")
                continue
            if self.geo is not None and d not in mine:
                self.add(path + (d,), f"{cls.label} is not solved in '{d}', so these settings have no effect.", "warning")
            if not isinstance(over, dict):
                self.add(path + (d,), "The settings of a domain are written as names with a value each, e.g. Q: 1e6.")
                continue
            clean[d] = {}
            for k, v in over.items():
                if k in own:
                    if self._setting(path + (d, k), own[k], v, cls.label):
                        clean[d][k] = copy.deepcopy(v)
                elif cls.type == "species" and k in species:
                    if not isinstance(v, dict) or set(v) - {"D", "R", "z"}:
                        self.add(path + (d, k), "A species is overridden with D, R or z, e.g. {R: -k1*A}.")
                    else:
                        clean[d][k] = copy.deepcopy(v)
                else:
                    self.add(path + (d, k), f"{cls.label} has no setting '{k}', so this has no effect.", "warning")
        return clean

    def _boundaries(self, path, bnds, cls):
        known, clean = {b.name: b for b in cls.bcs}, {}
        for name, entry in bnds.items():
            if self.geo is not None and name not in self.boundaries:
                self.add(path + (name,), f"This shape has no boundary '{name}', only {_list(self.boundaries, 16)}.")
                continue
            items = entry if isinstance(entry, list) else [entry]
            good = []
            for j, bc in enumerate(items):
                at = path + (name, j) if isinstance(entry, list) else path + (name,)
                if not isinstance(bc, dict):
                    self.add(at, "A boundary condition is written with its type, e.g. {type: "
                             + (cls.bcs[0].name if cls.bcs else "...") + "}.")
                    continue
                kind = _k(bc.get("type"))
                if kind not in known:
                    if not known:
                        self.add(at + ("type",), f"{cls.label} takes no boundary conditions.")
                    elif _blank(kind):
                        self.add(at + ("type",), f"The condition needs a type, one of {_list(known)}.")
                    else:
                        self.add(at + ("type",), f"{cls.label} has no boundary condition '{kind}'"
                                 + _or(kind, known, f", only {_list(known)}."))
                    continue
                takes = {p.name: p for p in known[kind].params}
                for k, v in bc.items():
                    if k != "type" and k not in takes:
                        self.add(at + (k,), f"The condition '{kind}' has no setting '{k}', so this has no effect.", "warning")
                    elif k in takes:
                        self._setting(at + (k,), takes[k], v, cls.label)
                good.append(bc)
            if good:
                clean[name] = good if isinstance(entry, list) else good[0]
        return clean

    # ---- a model of what is left, which never meshes
    def probe(self):
        if self.geo is None:
            return
        base = {**self.clean, "physics": []}
        base.pop("sweeps", None)
        entries = [{"type": self.spec["physics"][i]["type"], **c} for i, c in self.kept]
        try:
            self.model = _Probe({**base, "physics": entries}, geometry=self.geo)
        except Exception:                                       # noqa: BLE001  (found one by one below)
            try:
                self.model = _Probe(base, geometry=self.geo)
            except ExprError as exc:
                return self.add(self.guess(exc), _plain(exc), raw=exc)
            good = []
            for (i, _), entry in zip(self.kept, entries):
                try:
                    self.model = _Probe({**base, "physics": [e for _, e in good] + [entry]}, geometry=self.geo)
                    good.append((i, entry))
                except ExprError as exc:
                    self.add(("physics", i, "species") if "species" in str(exc) else ("physics", i), _plain(exc), raw=exc)
                except Exception:                               # noqa: BLE001
                    self.add(("physics", i), "This physics entry is not written the way a model file expects.")
            self.model = _Probe({**base, "physics": [e for _, e in good]}, geometry=self.geo)
            self.kept = [(i, c) for (i, c) in self.kept if i in {g for g, _ in good}]
        self.phys = [(i, ph) for (i, _), ph in zip(self.kept, self.model.physics)]

    def guess(self, msg):
        """The best path for a message of the model builder that no check here foresaw."""
        msg = str(msg)
        for i, ps in enumerate(self.spec.get("physics") or [] if isinstance(self.spec.get("physics"), list) else []):
            cls = PHYSICS.get(ps.get("type")) if isinstance(ps, dict) and isinstance(ps.get("type"), str) else None
            if cls is not None and msg.startswith(cls.label):
                return ("physics", i)
        for word, path in (("material", ("materials",)), ("dimension", ("geometry",)), ("geometry", ("geometry",)),
                           ("shape", ("geometry",)), ("template", ("geometry",)), ("layer", ("geometry",)),
                           ("physics", ("physics",)), ("modules", ("physics",)), ("parameter", ("parameters",))):
            if word in msg:
                return path
        return ()

    # ---- everything that is an expression
    def expressions(self):
        m = self.model
        if m is None:
            return
        doms = self.domains
        for name, value in self.params.items():         # fine as a plain number, or somewhere in the model
            try:
                numeric(value, self.table)
                continue
            except Exception:                                   # noqa: BLE001
                pass
            msg = self.fails(value, doms, None, everywhere=False)
            if msg and self.boundaries:
                msg = self.fails(value, doms, self.boundaries[0], everywhere=False)
            if msg and not self.consequence(msg):
                self.add(("parameters", name), self.explain(_key(msg)), raw=msg)
            if msg:
                self.follows.add(_key(msg))
        if "T_ref" in self.clean:
            self.expression(self.clean["T_ref"], ("T_ref",), doms, everywhere=False)
        mats = self.clean.get("materials")
        if isinstance(mats, dict):
            for d, props in mats.items():
                for k, v in (props if isinstance(props, dict) else {}).items():
                    if k != "base":
                        where = [d] if d in doms else [x for x in doms if x not in mats]
                        # a property is only read where a physics uses it, so a field missing there may be harmless
                        self.expression(v, ("materials", d, k), where, soft=("is not solved in the domain",))
        for i, ph in self.phys:
            self._physics_values(i, ph)
        for i, ph in self.phys:
            self._physics_dry(i, ph)

    def _vector(self, value, path, domains, boundary=None, everywhere=True):
        if isinstance(value, str):
            if value.strip().lower() not in ("auto", "none"):
                self.expression(value, path, domains, boundary, everywhere)
            return
        if not isinstance(value, (list, tuple)):
            return self.expression(value, path, domains, boundary, everywhere)
        for j, v in enumerate(value):
            if not _blank(v):
                self.expression(v, path + (j,), domains, boundary, everywhere)

    def _value(self, p, value, path, domains, boundary=None, everywhere=True):
        if _blank(value):
            return
        if p.kind == "expr":
            if isinstance(value, (list, tuple)):        # e.g. a conductivity per axis
                self._vector(value, path, domains, boundary, everywhere)
            else:
                self.expression(value, path, domains, boundary, everywhere)
        elif p.kind == "vector":
            self._vector(value, path, domains, boundary, everywhere)

    def _physics_values(self, i, ph):
        path, cls, ps = ("physics", i), type(ph), ph.spec
        per = ps.get("per_domain") or {}
        sure = i not in self.unsure         # a setting must hold in every domain of the module, when those are known
        for p in cls.params:
            v = ps.get(p.name)
            where = [d for d in ph.domains if p.name not in (per.get(d) or {})]
            if p.kind == "species":
                for s, props in (v if isinstance(v, dict) else {}).items():
                    for k, e in (props if isinstance(props, dict) else {"D": props}).items():
                        self.expression(e, path + (p.name, s, k) if isinstance(props, dict) else path + (p.name, s),
                                        [d for d in ph.domains if k not in ((per.get(d) or {}).get(s) or {})], everywhere=sure)
            else:
                self._value(p, v, path + (p.name,), where, everywhere=sure)
        own = {p.name: p for p in cls.params}
        for d, over in per.items():
            for k, v in over.items():
                if k in own:
                    self._value(own[k], v, path + ("per_domain", d, k), [d])
                elif isinstance(v, dict):
                    for kk, e in v.items():
                        self.expression(e, path + ("per_domain", d, k, kk), [d])
        fields = self.model.fields
        for name, v in (ps.get("initial") or {}).items():
            if name not in fields:
                self.add(path + ("initial", name),
                         f"There is no solved field '{name}'" + _or(name, fields, f", only {_list(fields)}."))
            else:
                self.expression(v, path + ("initial", name), fields[name].domains)
        for b, entry in ph.conditions.items():
            listed = isinstance(ps["boundaries"][b], list)
            known = {x.name: x for x in cls.bcs}
            for j, bc in enumerate(entry):
                at = path + ("boundaries", b, j) if listed else path + ("boundaries", b)
                for p in known[bc["type"]].params:
                    v = bc.get(p.name)
                    if p.name == "species" and not _blank(v) and v != "all" and _k(v) not in getattr(ph, "species", {}):
                        have = getattr(ph, "species", {})
                        self.add(at + (p.name,), f"There is no species '{v}'" + _or(v, have, f", only {_list(have)}."),
                                 raw=f"no species '{v}' (there is {', '.join(have)})")
                    else:
                        self._value(p, v, at + (p.name,), ph.domains, b, everywhere=False)
                self._needs(at, ph, bc, b, known[bc["type"]])

    def _needs(self, at, ph, bc, b, kind):
        """Values a condition cannot do without, found by trying the condition itself."""
        defaults = {p.name: p for p in kind.params}
        bc = dict(bc)
        for _ in range(len(defaults) + 1):
            msg = _attempt(lambda: ph.dirichlet(bc, b))
            for d in ph.domains if msg is None else ():
                msg = _attempt(lambda d=d: ph.boundary_residual(self.ctx(d, b), bc))
                if msg is None or "needs a value for" in msg:
                    break
            hit = re.search(r"needs a value for '([^']+)'", msg or "")
            if not hit:
                if msg and _key(msg) not in self.said and not self.consequence(msg):
                    self.add(at, self.explain(msg), raw=msg)
                return
            key = hit.group(1)
            p = defaults.get(key)
            self.add(at + (key,), f"The condition '{kind.name}' needs a value for {key}"
                     + (f", the {p.label[:1].lower() + p.label[1:]}." if p else "."), raw=msg)
            fill = p.default if p is not None and not _blank(p.default) else "0"
            bc[key] = fill

    def _modes(self, ph):
        """Whether a physics module is solved steady, in time, or both, going by the study."""
        study = self.spec.get("study") if isinstance(self.spec.get("study"), dict) else {}
        steps = study.get("steps") if isinstance(study.get("steps"), list) and study.get("steps") else [study]
        out = set()
        for step in steps:
            if not isinstance(step, dict):
                continue
            active = step.get("physics")
            if active is None or (isinstance(active, list) and (ph.name in active or ph.type in active)):
                out.add(step.get("type", "stationary") == "transient")
        return out

    def _physics_dry(self, i, ph):
        """Run the module's own equations on stand-in values, to find what the checks above cannot see:
        a default that needs a material property the domain does not have, a missing field, and so on."""
        path, cls = ("physics", i), type(ph)
        modes = self._modes(ph)
        if not modes:
            self.add(path, f"{cls.label} is not solved in any step of the study.", "warning")
        if i in self.unsure:
            return
        for transient in sorted(modes):
            for d in ph.domains:
                for _ in range(12):         # each pass finds one fault; a missing property is filled in to find the next
                    msg = _attempt(lambda: ph.residual(self.ctx(d, None, transient)))
                    if msg is None or _key(msg) in self.said or self.consequence(msg):
                        break
                    hit = re.search(r"the material of '([^']*)' has no property '([^']*)'", msg)
                    culprit = None
                    for p in cls.params:
                        left_out = _blank(ph.spec.get(p.name)) and p.name not in ((ph.spec.get("per_domain") or {}).get(d) or {})
                        if p.kind in ("expr", "vector") and left_out and not _blank(p.default):
                            own = _attempt(lambda p=p: self.ctx(d, None, transient).ev_vec(ph.get(p.name, self.ctx(d))))
                            if own is not None and _key(own) == _key(msg):
                                culprit = p
                                break
                    if hit:
                        dom, prop = hit.groups()
                        need = f"{cls.label[:1].lower() + cls.label[1:]} needs" + (
                            f" for its {culprit.label[:1].lower() + culprit.label[1:]}" if culprit else "")
                        if ("material", dom) in self.broken or ("material", "all") in self.broken:
                            pass                # its material is at fault already, and that was said
                        elif self.model.materials.get(dom):
                            self.add(("materials", dom), f"The material of '{dom}' has no property {prop}, which {need}.", raw=msg)
                        else:
                            wants = need.replace(" needs", f" needs {prop}", 1)
                            self.add(("materials", dom), f"The domain '{dom}' has no material, and {wants}.",
                                     raw=msg)
                        self.model.materials.setdefault(dom, {})[prop] = 1.0
                        continue
                    if culprit is not None:
                        self.add(path + (culprit.name,), f"{culprit.label} is {culprit.default} when left out, which fails "
                                 f"here: {self.explain(msg)}", raw=msg)
                    else:
                        self.add(path, self.explain(msg), raw=msg)
                    break

    # ---- mesh
    def mesh(self):
        mesh = self.section("mesh", dict, "a list of settings such as h: 1[mm]")
        if not mesh:
            return
        known = schema.keys(schema.MESH)
        for k in mesh:
            if k not in known:
                self.add(("mesh", k), f"The mesh has no setting '{k}', so this has no effect.", "warning")
        if not _blank(mesh.get("h")):
            self.number(mesh["h"], ("mesh", "h"), positive=True)
        refine = mesh.get("refine")
        if refine is not None and not isinstance(refine, dict):
            self.add(("mesh", "refine"), "Finer sizes are written as a region name with a size each, e.g. corner: 0.5[mm].")
        for name, size in (refine if isinstance(refine, dict) else {}).items():
            regions = [*self.domains, *self.boundaries]
            if self.geo is not None and name not in regions:
                self.add(("mesh", "refine", name), f"This shape has no domain or boundary '{name}', only "
                         f"{_list(regions, 20)}.")
            else:
                self.number(size, ("mesh", "refine", name), positive=True)
        g = mesh.get("grading")
        if g is not None and (_is_bool(g) or not isinstance(g, (int, float)) or not 0 < g <= 1):
            self.add(("mesh", "grading"), "The grading is a plain number between 0 and 1.")
        n = mesh.get("uniform_refinements")
        if n is not None and (_is_bool(n) or not isinstance(n, int) or n < 0):
            self.add(("mesh", "uniform_refinements"), "The number of uniform refinements is a whole number, 0 or more.")

    # ---- study
    def study(self):
        study = self.section("study", dict, "a list of settings such as type: transient")
        if not study:
            return
        steps = study.get("steps")
        if steps is None or steps == []:
            return self._step(("study",), study)
        if not isinstance(steps, list):
            return self.add(("study", "steps"), "The steps are written as a list, each with its own type.")
        for k in study:
            if k != "steps":
                self.add(("study", k), "With steps, each step has its own settings, so this one has no effect.", "warning")
        for j, step in enumerate(steps):
            if isinstance(step, dict):
                self._step(("study", "steps", j), step)
            else:
                self.add(("study", "steps", j), "A step is written with its type, e.g. {type: stationary}.")

    def _step(self, path, step):
        kind = _k(step.get("type", "stationary"))
        if kind not in schema.STUDY_TYPES:
            return self.add(path + ("type",), _unknown("study", kind, schema.STUDY_TYPES))
        known = schema.keys(schema.study_params(kind)) + (["steps"] if path == ("study",) else [])
        for k in step:
            if k not in known:
                self.add(path + (k,), f"A {schema.STUDY_TYPES[kind].lower()} study has no setting '{k}', so this has "
                         "no effect.", "warning")
        active = step.get("physics") if kind != "modes" else None
        if active is not None:
            have = {n for ps in (self.spec.get("physics") or []) if isinstance(ps, dict)
                    for n in (ps.get("name"), ps.get("type")) if isinstance(n, str)} \
                if isinstance(self.spec.get("physics"), list) else set()
            if not isinstance(active, list):
                self.add(path + ("physics",), "The physics of a step is written as a list, e.g. [flow].")
            else:
                for j, n in enumerate(active):
                    if _k(n) not in have:
                        self.add(path + ("physics", j), f"The model has no physics '{n}'"
                                 + _or(n, have, f", only {_list(sorted(have))}."))
        if kind == "stationary" and step.get("ramp") is not None:
            ramp = step["ramp"]
            if not isinstance(ramp, dict) or len(ramp) != 1:
                self.add(path + ("ramp",), "A ramp walks one parameter through a list of values, e.g. U: [0.01, 0.1].")
            else:
                (name, values), = ramp.items()
                if name not in self.params:
                    self.add(path + ("ramp", name), f"The ramp names '{name}', which is not a parameter"
                             + _or(name, self.params, "."))
                elif not isinstance(values, list) or not values:
                    self.add(path + ("ramp", name), "A ramp needs a list of values, e.g. [0.01, 0.1].")
                else:
                    for j, v in enumerate(values):
                        if _syntax(v):
                            self.add(path + ("ramp", name, j), _plain(_syntax(v)))
        if kind == "transient":
            for k in ("t_end", "dt_max", "dt", "dt_first"):
                if not _blank(step.get(k)):
                    self.number(step[k], path + (k,), positive=True)
            times = step.get("times")
            if times is not None:
                if not isinstance(times, list) or not times:
                    self.add(path + ("times",), "The stored times are written as a list, e.g. [10, 60, 600].")
                else:
                    for j, v in enumerate(times):
                        self.number(v, path + ("times", j), positive=True)
            n = step.get("n_out")
            if n is not None and (_is_bool(n) or not isinstance(n, int) or n < 1):
                self.add(path + ("n_out",), "The number of stored times is a whole number, 1 or more.")
            tol = step.get("tol")
            if tol is not None:
                try:
                    ok = float(tol) > 0
                except (TypeError, ValueError):
                    ok = False
                if not ok:
                    self.add(path + ("tol",), "The error allowed per step is a plain number above zero, e.g. 1e-4.")
        if kind == "modes":
            n = step.get("n")
            if n is not None and (_is_bool(n) or not isinstance(n, int) or n < 1):
                self.add(path + ("n",), "The number of modes is a whole number, 1 or more.")
            types = [ps.get("type") for ps in (self.spec.get("physics") or []) if isinstance(ps, dict)] \
                if isinstance(self.spec.get("physics"), list) else []
            if "solid" not in types:
                self.add(path + ("type",), "Vibration modes need solid mechanics in the model.")

    # ---- outputs
    def outputs(self):
        outs = self.section("outputs", dict, "a list of names with an output each, e.g. T_max: {kind: max, expr: T}")
        regions = [*self.domains, *self.boundaries]
        earlier = {}
        for name, o in (outs or {}).items():
            path = ("outputs", name)
            earlier_now, earlier = dict(earlier), {**earlier, name: 1.0}
            if not isinstance(o, dict):
                self.add(path, "An output is written with its kind and quantity, e.g. {kind: max, expr: T}.")
                continue
            kind = _k(o.get("kind", "average"))
            if kind not in schema.OUTPUT_KINDS:
                self.add(path + ("kind",), _unknown("output kind", kind, schema.OUTPUT_KINDS))
                continue
            known = schema.keys(schema.output_params(kind))
            for k in o:
                if k not in known:
                    self.add(path + (k,), f"An output of the kind {kind} has no setting '{k}', so this has no effect.",
                             "warning")
            expr, on = o.get("expr"), o.get("on")
            if _blank(expr):
                self.add(path + ("expr",), "The output needs 'expr', the quantity to report.")
                continue
            if "history" in o and not _is_bool(o["history"]):
                self.add(path + ("history",), f"The value '{o['history']}' is neither true nor false.")
            if kind == "formula":
                self.number(expr, path + ("expr",), table={**self.table, "t": 1.0, **earlier_now})
                continue
            where, surface = self.domains, None
            if kind == "inflow":
                if self.model is not None and _k(expr) not in self.model.fields:
                    self.add(path + ("expr",), f"An inflow is taken of a solved field, and '{expr}' is not one of "
                             f"{_list(self.model.fields)}.")
                    continue
                if _blank(on):
                    self.add(path + ("on",), "An inflow needs 'on', the boundary it crosses.")
                elif self.geo is not None and on not in self.boundaries:
                    self.add(path + ("on",), f"This shape has no boundary '{on}', only {_list(self.boundaries, 16)}.")
                continue
            if kind == "point":
                at = o.get("at")
                dim = self.geo.dim if self.geo is not None else None
                if not isinstance(at, list) or (dim is not None and len(at) != dim):
                    self.add(path + ("at",), "The output needs 'at', the point as a list of "
                             + (f"{dim} coordinate{'s' if dim > 1 else ''}." if dim else "coordinates."))
                else:
                    for j, v in enumerate(at):
                        self.number(v, path + ("at", j))
            elif not _blank(on) and on != "all":
                names = on if isinstance(on, list) else [on]
                bad = [n for n in names if n not in regions]
                if self.geo is not None and bad:
                    self.add(path + ("on",), f"This shape has no domain or boundary '{bad[0]}', only "
                             f"{_list(regions, 20)}.")
                    continue
                where = [n for n in names if n in self.domains] or self.domains
                surface = names[0] if len(names) == 1 and names[0] not in self.domains else None
                if kind in ("max", "min") and self.geo is not None and self.geo.dim == 1 \
                        and any(n in self.boundaries and n not in self.domains for n in names):
                    self.add(path + ("on",), "In a 1D model a boundary is a point, so use a point output there.")
            # an integral or average needs the quantity in every domain it covers, a point or extreme in one
            strict = kind in ("integral", "average") and (_blank(on) or on == "all" or all(n in self.domains for n in
                                                          (on if isinstance(on, list) else [on])))
            self.expression(expr, path + ("expr",), where, surface, everywhere=strict)

    # ---- plots
    def plots(self):
        from .plots import KINDS
        plots = self.section("plots", list, "a list of plots, e.g. - {expr: T}")
        outs = self.spec.get("outputs") if isinstance(self.spec.get("outputs"), dict) else {}
        dim = self.geo.dim if self.geo is not None else None
        for i, p in enumerate(plots or []):
            path = ("plots", i)
            if not isinstance(p, dict):
                self.add(path, "A plot is written with its quantity, e.g. {expr: T}.")
                continue
            kind = p.get("kind", "auto")
            if kind not in KINDS:
                self.add(path + ("kind",), _unknown("plot kind", kind, KINDS))
                continue
            known = schema.keys(schema.plot_params(kind))
            for k in p:
                if k not in known:
                    self.add(path + (k,), f"A plot of the kind {kind} has no setting '{k}', so this has no effect.", "warning")
            for k in ("show", "animate", "mesh", "mirror", "normalise"):
                if k in p and not _is_bool(p[k]):
                    self.add(path + (k,), f"The value '{p[k]}' is neither true nor false.")
            if dim is not None and (kind == "field" and dim != 2 or kind in ("slice", "surface") and dim != 3):
                self.add(path + ("kind",), {"field": "A heat map needs a 2D model", "slice": "A slice needs a 3D model",
                                            "surface": "A surface view needs a 3D model"}[kind]
                         + f", and this one is {dim}D.")
                continue
            real = {1: "profile", 2: "field", 3: "surface"}.get(dim, kind) if kind == "auto" else kind
            if kind == "geometry":
                continue
            if kind == "history":
                names = p.get("names") or ([p["expr"]] if not _blank(p.get("expr")) else [])
                if not isinstance(names, list):
                    self.add(path + ("names",), "The outputs to draw are written as a list, e.g. [T_max].")
                    continue
                if not outs:
                    self.add(path, "A history plot draws named outputs over time, and the model has no outputs.")
                for j, n in enumerate(names):
                    if outs and _k(n) not in outs:
                        at = path + ("names", j) if p.get("names") else path + ("expr",)
                        self.add(at, f"There is no output '{n}'" + _or(n, outs, f", only {_list(outs)}."))
                continue
            if _blank(p.get("expr")):
                self.add(path + ("expr",), "The plot needs 'expr', the quantity to show.")
            else:
                self.expression(p["expr"], path + ("expr",), self.domains, everywhere=False)
            for k in ("streamlines", "arrows"):
                if not _blank(p.get(k)) and real == "field":
                    if not isinstance(p[k], list) or len(p[k]) != 2:
                        self.add(path + (k,), f"The {k} take two expressions for the direction, e.g. [u, v].")
                    else:
                        for j, e in enumerate(p[k]):
                            self.expression(e, path + (k, j), self.domains, everywhere=False)
            if not _blank(p.get("deform")) and real in ("field", "surface"):
                n = dim or 2
                if not isinstance(p["deform"], list) or len(p["deform"]) not in (n, n + 1):
                    self.add(path + ("deform",), f"A deformed shape takes {n} displacement names and, if wanted, a scale.")
                else:
                    for j, e in enumerate(p["deform"][:n]):
                        self.expression(e, path + ("deform", j), self.domains, everywhere=False)
            for k in ("start", "end", "at"):
                if p.get(k) is not None and (real == "profile" or k == "at"):
                    if not isinstance(p[k], list) or (dim is not None and len(p[k]) != dim):
                        self.add(path + (k,), "This is a point, written as a list of "
                                 + (f"{dim} coordinate{'s' if dim > 1 else ''}." if dim else "coordinates."))
                    else:
                        for j, v in enumerate(p[k]):
                            self.number(v, path + (k, j))
            if kind == "point" and p.get("at") is None:
                self.add(path + ("at",), "A point plot needs 'at', the coordinates of the point.")
            for k in ("position", "vmin", "vmax"):
                if not _blank(p.get(k)):
                    self.number(p[k], path + (k,))
            if p.get("normal") is not None and p["normal"] not in ("x", "y", "z"):
                self.add(path + ("normal",), "A slice is perpendicular to x, y or z.")
            for k in ("time", "levels"):
                if p.get(k) is not None and (_is_bool(p[k]) or not isinstance(p[k], int)):
                    self.add(path + (k,), "This is a whole number.")
            if p.get("times") is not None and (not isinstance(p["times"], list)
                                               or any(_is_bool(v) or not isinstance(v, int) for v in p["times"])):
                self.add(path + ("times",), "The times are written as a list of whole numbers, counted from 0.")
            region = p.get("region")
            if not _blank(region) and self.geo is not None:
                for n in (region if isinstance(region, list) else [region]):
                    if n not in self.domains:
                        self.add(path + ("region",), f"This shape has no domain '{n}', only {_list(self.domains)}.")

    # ---- sweeps
    def sweeps(self):
        sweeps = self.section("sweeps", dict, "a list of names with a sweep each")
        for name, sw in (sweeps or {}).items():
            path = ("sweeps", name)
            if not isinstance(sw, dict):
                self.add(path, "A sweep is written with its parameters, e.g. parameters: {U: \"0.01:0.05:5\"}.")
                continue
            known = schema.keys(schema.SWEEP) + ["parameters"]
            for k in sw:
                if k not in known:
                    self.add(path + (k,), f"A sweep has no setting '{k}', so this has no effect.", "warning")
            combine = sw.get("combine", "all")
            if combine not in ("all", "paired"):
                self.add(path + ("combine",), f"The value '{combine}' is not a way to combine values, which is all or paired.")
            if "keep" in sw and not _is_bool(sw["keep"]):
                self.add(path + ("keep",), f"The value '{sw['keep']}' is neither true nor false.")
            params = sw.get("parameters")
            if not isinstance(params, dict) or not params:
                self.add(path + ("parameters",), "A sweep needs parameters with their values, e.g. U: \"0.01:0.05:5\".")
                continue
            counts = {}
            for key, values in params.items():
                at = path + ("parameters", key)
                if not self._swept(key):
                    known = [*self.params, *self.dims]
                    self.add(at, f"The swept name '{key}' is not a parameter, a dimension of the shape or a setting such as mesh.h"
                             + _or(key, known, "."))
                    continue
                got = self._range(values, at)
                if got is not None:
                    counts[key] = len(got)
            if combine == "paired" and len(set(counts.values())) > 1 and len(counts) == len(params):
                self.add(path + ("parameters",), "Paired values are taken together row by row, so every list needs "
                         "the same length, and here " + _list([f"{k} has {n}" for k, n in counts.items()]) + ".")

    def _swept(self, key):
        """Whether a swept name is something ``with_values`` can set."""
        if not isinstance(key, str):
            return False
        if "." not in key:
            geo = self.spec.get("geometry") if isinstance(self.spec.get("geometry"), dict) else {}
            t = TEMPLATES.get(geo.get("template")) if isinstance(geo.get("template"), str) else None
            given = geo.get("params") if isinstance(geo.get("params"), dict) else {}
            raw = self.spec.get("parameters") if isinstance(self.spec.get("parameters"), dict) else {}
            return key in raw or key in given or (t is not None and key in t.params)
        node, *rest = key.split(".")
        if node not in TOP_KEYS or node == "sweeps":
            return False
        cur = self.spec.get(node, {})
        for r in rest[:-1]:
            if isinstance(cur, list):
                if not r.lstrip("-").isdigit() or not -len(cur) <= int(r) < len(cur):
                    return False
                cur = cur[int(r)]
            elif isinstance(cur, dict):
                cur = cur.get(r, {})
            else:
                return False
        if isinstance(cur, list):
            return rest[-1].lstrip("-").isdigit() and -len(cur) <= int(rest[-1]) < len(cur)
        return isinstance(cur, dict)

    def _range(self, values, at):
        """The values of one swept name as a list, or None with a problem added."""
        if isinstance(values, (list, tuple)):
            out = list(values)
        else:
            text = str(values)
            if ":" in text:
                parts = text.split(":")
                parts = parts[1:] if parts[0] == "log" else parts
                if len(parts) != 3:
                    self.add(at, "A range is written first:last:count, e.g. 0.01:0.05:5, or log:1e-3:1:4.")
                    return None
                a, b = self.number(parts[0], at, table={}), self.number(parts[1], at, table={})
                try:
                    n = int(parts[2])
                except ValueError:
                    n = 0
                if n < 1:
                    self.add(at, "The count of a range is a whole number, 1 or more.")
                    return None
                if a is None or b is None:
                    return None
                if text.startswith("log:") and (a <= 0 or b <= 0):
                    self.add(at, "A log range needs a first and a last value above zero.")
                    return None
                return [None] * n
            out = [v.strip() for v in text.split(",")]
        if not out or any(_blank(v) for v in out):
            self.add(at, "A sweep needs values, e.g. 2,4,6 or 0.01:0.05:5.")
            return None
        for v in out:
            if isinstance(v, str):
                try:
                    v = float(v)
                except ValueError:
                    pass
            if _syntax(v):
                self.add(at, _plain(_syntax(v)))
                return None
        return out

    # ---- the model as a whole
    def finish(self):
        m = self.model
        for i, ph in self.phys if m is not None else ():
            try:
                notes = m.physics_warnings(ph)
            except _NeedsMesh:      # the module's own check needs the mesh and is left to a run; the rest still applies
                notes = m.physics_warnings(_NoCheck(ph))
            except Exception:                                   # noqa: BLE001
                notes = []
            for w in notes if not self.errors(("physics", i)) else ():      # not for a module that is at fault anyway
                self.add(("physics", i), w if w.endswith(".") else w + ".", "warning")
        if self.geo is None:        # the shape is at fault and that was said; building it again could crash the CAD kernel
            return
        try:
            _Probe(self.spec, geometry=self.geo)
        except Exception as exc:                                # noqa: BLE001
            if not self.errors():
                plain = isinstance(exc, ExprError)
                self.add(self.guess(exc) if plain else (), _plain(exc) if plain else
                         "The model cannot be built from this file, because a section is not written the way a model file expects.")


class _NoCheck:
    """A physics module without its own mesh-bound check, for the warnings the model adds itself."""

    def __init__(self, ph):
        self.type, self.label, self.conditions = ph.type, ph.label, ph.conditions

    def check(self):
        return []
