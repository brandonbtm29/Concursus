"""Whether the units in a model file fit the settings they stand in.

``Measure`` is what an expression works out in: its dimension, and how sure that is. A plain number is taken in SI
units whatever the setting is, so nothing can be said about ``5*x``. Three things are told apart:

- every quantity has a written unit, as in ``25[kg]`` or ``P/(2.5[mm]*depth)``. A dimension that does not fit is an
  error, because no reading of the text makes it right.
- a written unit stands together with a quantity whose unit only the program knows (a coordinate, a solved field, a
  material property) or with a plain factor, as in ``2*25[kg]``. A dimension that does not fit is a warning.
- anything else is let through without a word.

``check`` goes through a model description. ``Model`` refuses a file with an error and ``validate`` lists everything.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, replace

from . import units
from .expr import CONSTANTS, ExprError, evaluate, numeric, parse
from .units import PURE, is_pure, power, same, times

KELVIN = units.read("K")[1]
LENGTH = units.read("m")[1]
_WORDS = ("auto", "none", "all")                    # settings that take a word in place of a value
_CONSTANTS = {"pi": "", "R_gas": "J/(mol*K)", "F_const": "C/mol", "eps0": "F/m", "mu0": "H/m", "sigma_sb": "W/(m^2*K^4)",
              "g_const": "m/s^2"}
_LIKE_ITS_ARGUMENT = ("abs", "min", "max", "where")


@dataclass(frozen=True)
class Measure:
    dim: tuple | None = None        # None when it cannot be known, as for a plain number
    unit: bool = False              # a unit written in the file is part of it
    name: bool = False              # so is something whose unit only the program knows
    loose: bool = False             # it was multiplied by a plain number, which may stand for anything
    zero: float | None = None       # how many temperatures on a scale from absolute zero it adds up to: 1 for 25[degC], 0 for a
                                    # difference of two, None when that cannot be told, as for 5[K]
    number: float | None = None     # the value of a plain number written here
    text: str = ""                  # the quantity as it is written, when it is one number with a unit
    name_it: str = ""               # what to call it in a message: 'q' or 'q = 100[W]' for a parameter

    @property
    def sure(self):
        return self.unit and not self.name and not self.loose

    @property
    def called(self):
        return self.name_it or self.text

    @property
    def open(self):
        """Whether a plain number may stand for the unit that is missing, as in 5*x."""
        return self.loose and (self.name or not self.unit)


UNKNOWN = Measure()
NUMBER = Measure(PURE)                  # a pure number, such as a ratio or the value of a sine


def _join(a, b, dim, **more):
    return Measure(dim, a.unit or b.unit, a.name or b.name, a.loose or b.loose, **more)


def _product(a, b, sign=1):
    if a.number is not None and b.number is not None:
        try:
            return Measure(number=a.number * b.number if sign > 0 else a.number / b.number)
        except (ArithmeticError, ValueError):
            return UNKNOWN
    dims = [PURE if m.number is not None else m.dim for m in (a, b)]
    if None in dims:
        return UNKNOWN
    out = _join(a, b, times(dims[0], power(dims[1], sign)))
    for m in (a, b):
        if m.number is not None and abs(m.number) != 1:
            out = replace(out, loose=True)
    return out


class Reader:
    """Works out the measure of expressions of one model. ``faults`` collects what is wrong inside them, as
    (level, message)."""

    def __init__(self, names, table=None):
        """``names(name)`` gives the Measure of a name, ``table`` the plain values of names for use in powers."""
        self.names, self.table, self.faults = names, table or {}, []

    def of(self, text):
        if isinstance(text, bool) or text is None:
            return UNKNOWN
        if isinstance(text, (int, float)):
            return Measure(number=float(text))
        try:
            return self._walk(parse(str(text), True))
        except (ExprError, RecursionError):                 # said by those who read the expression for its value
            return UNKNOWN

    def fault(self, a, b, message):
        if a.open or b.open or not (a.unit or b.unit):
            return
        self.faults.append(("error" if a.sure and b.sure else "warning", message))

    # ---- parts of an expression
    def _walk(self, n):
        if isinstance(n, ast.Constant):
            return Measure(number=float(n.value)) if isinstance(n.value, (int, float)) and not isinstance(n.value, bool) else UNKNOWN
        if isinstance(n, ast.Name):
            m = self.names(n.id)
            return replace(m, name_it=f"{n.id} = {m.text}" if m.text else n.id)
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
            return replace(self.names(f"{n.value.id}.{n.attr}"), name_it=f"{n.value.id}.{n.attr}")
        if isinstance(n, ast.UnaryOp):
            m = self._walk(n.operand)
            if isinstance(n.op, ast.USub):
                return replace(m, zero=None if m.zero is None else -m.zero, number=None if m.number is None else -m.number,
                               text=f"-{m.text}" if m.text else "", name_it="")
            return m
        if isinstance(n, ast.BinOp):
            if isinstance(n.op, ast.Pow):
                return self._power(self._walk(n.left), n.right)
            a, b = self._walk(n.left), self._walk(n.right)
            if isinstance(n.op, (ast.Add, ast.Sub)):
                sign = 1 if isinstance(n.op, ast.Add) else -1
                out = self._sum(a, b, "adds {b} to {a}" if sign > 0 else "takes {b} away from {a}")
                if a.number is not None and b.number is not None:
                    return Measure(number=a.number + sign * b.number)
                return replace(out, zero=None if a.zero is None or b.zero is None else a.zero + sign * b.zero)
            if isinstance(n.op, ast.Mult):
                return _product(a, b)
            if isinstance(n.op, ast.Div):
                return _product(a, b, -1)
        if isinstance(n, ast.Compare) and len(n.ops) == 1:
            self._sum(self._walk(n.left), self._walk(n.comparators[0]), "compares {a} with {b}")
            return NUMBER
        if isinstance(n, ast.BoolOp):
            for v in n.values:
                self._walk(v)
            return NUMBER
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            return self._call(n.func.id, n.args)
        return UNKNOWN

    def _sum(self, a, b, does):
        """What a sum, a difference or a choice of two values works out in."""
        plain = [m.dim is None or (is_pure(m.dim) and not m.text) for m in (a, b)]
        if a.dim is None and b.dim is None:
            return UNKNOWN
        if all(plain):                                      # 1 + x/L: a pure number, whatever the plain one stands for
            return NUMBER if a.dim is not None and b.dim is not None else self._with_number(b if a.dim is None else a)
        if any(plain):                                      # the plain number is in the unit of the other one
            m = b if plain[0] else a
            return replace(m, zero=None, text="", name_it="") if m.unit and not m.name and not m.loose else UNKNOWN
        if same(a.dim, b.dim):
            return _join(a, b, a.dim)
        if _by_mass(a.dim) != _by_mass(b.dim):              # an amount may be counted in kg: that is looked at per model
            self.fault(a, b, f"This {does.format(a=_called(a), b=_called(b))}.")
        return UNKNOWN

    @staticmethod
    def _with_number(m):
        return UNKNOWN if m.dim is None else NUMBER

    def _power(self, a, exponent):
        try:
            e = evaluate(ast.unparse(exponent), lambda name: numeric(name, self.table))
        except Exception:                                   # noqa: BLE001  (it depends on a field, or cannot be read)
            e = None
        self._walk(exponent)
        if a.number is not None:
            try:
                return UNKNOWN if e is None else Measure(number=float(a.number ** e))
            except (ArithmeticError, ValueError, TypeError):
                return UNKNOWN
        if a.dim is None or (e is None and not is_pure(a.dim)):
            return UNKNOWN
        return NUMBER if e is None else Measure(power(a.dim, e), a.unit, a.name, a.loose)

    def _call(self, f, args):
        if f == "_unit":
            return self._quantity(*args)
        if f == "d" and len(args) == 2 and all(isinstance(a, ast.Name) for a in args):
            m = self.names(args[0].id)
            return m if m.dim is None else Measure(times(m.dim, power(LENGTH, -1)), name=True)
        if f == "dt" and len(args) == 1 and isinstance(args[0], ast.Name):
            m = self.names(args[0].id)
            return m if m.dim is None else Measure(times(m.dim, units.read("1/s")[1]), name=True)
        got = [self._walk(a) for a in args]
        if f == "where" and len(got) == 3:
            return self._either(got[1], got[2])
        if f in ("min", "max") and len(got) == 2:
            return self._either(*got)
        if f == "abs" and len(got) == 1:
            return replace(got[0], number=None if got[0].number is None else abs(got[0].number), text="", name_it="")
        if f == "sqrt" and len(got) == 1:
            m = got[0]
            if m.number is not None:
                return Measure(number=m.number ** 0.5) if m.number >= 0 else UNKNOWN
            return UNKNOWN if m.dim is None else Measure(power(m.dim, 0.5), m.unit, m.name, m.loose)
        if f == "pw" and len(got) >= 5:
            for x in got[1::2]:
                self._sum(got[0], x, "compares {a} with {b}")
            out = got[2]
            for y in got[4::2]:
                out = self._either(out, y)
            return UNKNOWN if out.number is not None else out
        if f in ("atan2", "smoothstep") and len(got) == 2:
            self._sum(*got, "compares {a} with {b}")
        elif f in ("exp", "log", "log10", "sin", "cos", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh") and len(got) == 1:
            m = got[0]
            if m.dim is not None and not is_pure(m.dim) and m.unit and not m.open:
                self.faults.append(("warning", f"{f}(...) takes a pure number, and here it gets {_called(m)}."))
        return NUMBER

    def _either(self, a, b):
        """One of two values: both have to be of a kind."""
        if a.number is not None and b.number is not None:
            return Measure(number=a.number) if a.number == b.number else UNKNOWN
        return replace(self._sum(a, b, "chooses between {a} and {b}"), zero=a.zero if a.zero == b.zero else None)

    def _quantity(self, value, unit):
        m, text = self._walk(value), units.tidy(unit.value)
        dim = units.read(text)[1]
        if text in units.OFFSET_UNITS:                      # 25[degC] is a point on the scale and not 25 degrees of warming
            return Measure(KELVIN, True, zero=1.0, text=f"{ast.unparse(value)}[{text}]")
        if m.number is not None:
            return Measure(dim, True, text=f"{ast.unparse(value).replace(' ', '').replace('**', '^')}[{text}]")
        if m.dim is None or is_pure(m.dim):                 # x[mm]: the unit is what the name was missing
            return Measure(dim, True)
        return Measure(times(m.dim, dim), True, m.name, m.loose)


def _by_mass(dim):
    """A dimension with amounts counted in kilograms in place of moles."""
    mol = dim[5]
    return (dim[0], units._round(dim[1] + mol), *dim[2:5], 0.0, 0.0)


def _called(m):
    """'a mass (25[kg])' or 'a mass (kg)'."""
    what, si, _ = units.measure(m.dim, _unit_of(m))
    return f"{what} ({m.called or si})" if what and (m.called or si) else what or m.called or f"something in {si}"


def _unit_of(m):
    return m.text.partition("[")[2].rstrip("]")


# ---------------------------------------------------------------- one value in one setting

def compare(m, unit, difference=False, label="this setting"):
    """What is wrong with a value of measure ``m`` in a setting with the SI unit ``unit``: None, or (level, message).
    The level 'mass' stands for an amount given in kg where the setting counts moles."""
    want = units.dimension(unit)
    if want is None or m.dim is None or not m.unit or m.open:
        return None
    level = "error" if m.sure else "warning"
    if not same(m.dim, want):
        if is_pure(m.dim) and not m.text:
            return None                                     # a pure number is as good as a plain one
        if want[5] and not m.dim[5] and _by_mass(want) == _by_mass(m.dim):
            return "mass", (f"{m.called or 'This'} counts mass, and the setting is in {units.shown(unit)}. That is right only when "
                            "every amount in the model is in kg, plain numbers included. Results are then in kg too, whatever "
                            "their unit says. To work in mol, divide by the molar mass, as in 5[mg/L]/0.18[kg/mol].")
        return level, _mismatch(m, want, unit, label, difference)
    if unit == "Hz" and m.dim[-1]:                          # 60 rpm is one turn a second, but reads as 6.28 rad/s
        return level, (f"{m.called or 'This'} is an angular speed in rad/s. A frequency counts whole turns per second, so divide by "
                       "2*pi and write it in Hz.")
    if m.dim[:-1] == KELVIN[:-1] and m.zero is not None and not m.loose:
        if difference and m.zero:
            step = m.text.split("[")[0] if m.text else "5"
            return level, (f"A difference between two temperatures is expected here, and "
                           f"{m.called or 'this'} counts from absolute zero. Write a difference in K, as in {step}[K].")
        if not difference and m.zero != 1:
            return level, ("This is the difference between two temperatures, and a temperature is expected here." if m.zero == 0 else
                           "This adds up temperatures that each count from absolute zero. Write a step in K: 20[degC] + 5[K], not "
                           "20[degC] + 5[degC].")
    return None


def _mismatch(m, want, unit, label, difference):
    kind, own, _ = units.measure(m.dim, _unit_of(m))
    first = m.called or "This"
    first += f" is {kind}" if m.called and kind else f" is in {own}" if m.called else \
        f" works out as {kind} ({own})" if kind and own else f" works out in {own}"
    if m.loose:
        first += " if the plain numbers in it have no unit"
    return f"{first}. {expected(label, unit, difference)}{_hint(m, want)}"


def expected(label, unit, difference=False):
    """'Width takes a length in m.'"""
    want = units.dimension(unit)
    if is_pure(want):
        return f"{label} takes a plain number."
    what = "a temperature difference" if difference else units.measure(want, unit)[0]
    noun = what.partition(" ")[2]
    if not what or noun in label.lower():
        return f"{label} is in {units.shown(unit)}."
    return f"{label} takes {what} in {units.shown(unit)}."


def _hint(m, want):
    """What the user may have meant."""
    unit = _unit_of(m)
    if want == KELVIN and unit in ("C", "F"):
        return f" Write {m.called.partition('[')[0]}[deg{unit}] for degrees."
    top, slash, below = unit.partition("/")
    if slash and "*" in below and "(" not in below and units.dimension(f"{top}/({below})") == want:    # W/m*K
        return f" Write [{top}/({below})]: without the brackets only the first unit is divided by."
    return ""


# ---------------------------------------------------------------- a whole model description

class Names:
    """The measure of every name a model description can use. ``model`` adds the solved fields and derived quantities."""

    def __init__(self, spec, model=None):
        geo = spec.get("geometry") if isinstance(spec.get("geometry"), dict) else {}
        self.params = dict(spec.get("parameters") or {}) if isinstance(spec.get("parameters"), dict) else {}
        self.dims, self.model, self._busy, self._known = {}, model, [], {}
        given = geo.get("params") if isinstance(geo.get("params"), dict) else {}
        self.of_shape = {}                                  # SI unit of each dimension of a template
        if isinstance(geo.get("template"), str):
            from .geometry import TEMPLATES
            from .schema import geometry_params
            t = TEMPLATES.get(geo["template"])
            self.dims = {k: given.get(k, d) for k, (d, _) in t.params.items()} if t else {}
            self.of_shape = {p.name: p.unit for p in geometry_params(geo["template"])}
        else:
            self.dims = dict(given)
        self.mats = spec.get("materials") if isinstance(spec.get("materials"), dict) else {}
        self.reader = Reader(self, {**self.params, **{k: v for k, v in self.dims.items() if str(v).strip() != k}})

    def __call__(self, name):
        if name not in self._known:
            if name in self._busy:
                return UNKNOWN
            self._busy.append(name)
            try:
                self._known[name] = self._look_up(name)
            finally:
                self._busy.pop()
        return self._known[name]

    def _look_up(self, name):
        if name in ("x", "y", "z", "r"):
            return Measure(LENGTH, name=True)
        if name == "t":
            return Measure(units.read("s")[1], name=True)
        if name in ("nx", "ny", "nz", "nr") and name not in self.params and name not in self.dims:
            return NUMBER
        m = self.model
        if m is not None and name in m.fields:
            return self._program(m.fields[name].unit)
        if name.startswith("mat."):
            return self._material(name[4:])
        if name in self.dims and str(self.dims[name]).strip() != name:
            return self._value(self.dims[name], self.of_shape.get(name))
        if name in self.params:
            return self._value(self.params[name])
        for ph in m.physics if m is not None else ():
            table = ph.derived()
            if name in table:
                words, _, unit = table[name][0].rpartition(" (")
                return self._program(unit[:-1]) if words and unit.endswith(")") and units.dimension(unit[:-1]) else UNKNOWN
        if name == "T":
            return self._program("K")
        if name in CONSTANTS:
            return Measure(units.dimension(_CONSTANTS[name])) if name in _CONSTANTS else UNKNOWN
        return UNKNOWN

    @staticmethod
    def _program(unit):
        dim = units.dimension(unit) if unit is not None else None
        return UNKNOWN if dim is None else Measure(dim, name=True, zero=1.0 if dim == KELVIN else None)

    def _value(self, value, unit=None):
        """The measure of a parameter or dimension. The faults inside it are its own and are said there."""
        said = self.reader.faults
        self.reader.faults = []
        m = self.reader.of(value)
        self.reader.faults = said
        if unit is not None:                                # a dimension of the shape is a length however it is written
            fits = m.dim is not None and m.unit and not m.open
            return m if fits else Measure(units.dimension(unit), name=True)
        return UNKNOWN if m.number is not None or m.dim is None else replace(m, text=m.text if m.unit else "")

    def _material(self, prop):
        from .schema import MATERIAL
        unit = next((p.unit for p in MATERIAL if p.name == prop and p.name != "base"), None)
        if unit is not None:
            return self._program(unit)
        found = {self._value(m[prop]) for m in self.mats.values() if isinstance(m, dict) and prop in m}
        return found.pop() if len(found) == 1 else UNKNOWN


def _fields(entry):
    return entry if isinstance(entry, dict) else {}


def _entries(items):
    return items if isinstance(items, list) else []


def settings(spec, model=None):
    """(path, value, SI unit, what the setting is called, how it is measured) for every value of a model description
    that has a unit, and with None as unit for expressions of any unit."""
    from . import schema
    from .physics import PHYSICS

    def rows(params, entry, path, only=None):
        for p in params:
            if p.name in entry and p.kind in ("expr", "vector", "species") and (only is None or p.name in only):
                yield from one(p, entry[p.name], path + (p.name,))

    def one(p, value, path):
        if p.kind == "species":
            return
        unit = None if p.measure == "any" else p.unit
        if isinstance(value, (list, tuple)):
            for j, v in enumerate(value):
                yield path + (j,), v, unit, p.label, p.measure
        else:
            yield path, value, unit, p.label, p.measure

    geo = _fields(spec.get("geometry"))
    given = _fields(geo.get("params"))
    if isinstance(geo.get("template"), str):
        yield from rows(schema.geometry_params(geo["template"]), {k: v for k, v in given.items()}, ("geometry", "params"))
    else:
        for k, v in given.items():
            yield ("geometry", "params", k), v, None, k, ""
    for p in schema.GEOMETRY:
        if p.name == "scale" and "scale" in geo:
            yield ("geometry", "scale"), geo["scale"], "m", p.label, ""
    for j, item in enumerate(_entries(geo.get("shapes"))):
        item, path = _fields(item), ("geometry", "shapes", j)
        for k, v in item.items():
            if k == "points":
                for n, q in enumerate(_entries(v)):
                    for c, e in enumerate(_entries(q)):
                        yield path + (k, n, c), e, "m", "Corner point", ""
            elif k == "repeat":
                for kk, vv in _fields(v).items():
                    yield path + (k, kk), vv, "m" if kk in ("dx", "dy", "dz") else "", f"Repeat {kk}", ""
            elif k not in ("kind", "op", "domain", "boundary", "axis"):
                yield path + (k,), v, "m", schema._SIZES.get(k, k), ""
    for name, rule in _fields(geo.get("select")).items():
        yield ("geometry", "select", name), rule, None, name, ""
    for name, v in _fields(spec.get("parameters")).items():
        yield ("parameters", name), v, None, name, ""
    if "thickness" in spec:
        dim = model.dim if model is not None else _dimension_of(geo)
        yield ("thickness",), spec["thickness"], {1: "m^2", None: None}.get(dim, "m"), "Cross-section area" if dim == 1 else "Thickness", ""
    if "T_ref" in spec:
        yield ("T_ref",), spec["T_ref"], "K", "Reference temperature", ""
    mats = spec.get("materials")
    for d, m in (mats.items() if isinstance(mats, dict) else ()):
        known = {p.name: p for p in schema.MATERIAL}
        for k, v in _fields(m).items():
            if k != "base":
                yield from one(known.get(k) or schema.Param(k, k, measure="any"), v, ("materials", d, k))
    mesh = _fields(spec.get("mesh"))
    if "h" in mesh:
        yield ("mesh", "h"), mesh["h"], "m", "Largest element size", ""
    for name, v in _fields(mesh.get("refine")).items():
        yield ("mesh", "refine", name), v, "m", "Element size", ""
    solved = model.fields if model is not None else {}
    species = {p: (u, w) for p, u, w in (("D", "m2/s", "Diffusivity"), ("R", "mol/(m3 s)", "Production rate"),
                                         ("z", "", "Charge number"))}
    for i, ps in enumerate(_entries(spec.get("physics"))):
        ps, path = _fields(ps), ("physics", i)
        cls = PHYSICS.get(ps.get("type")) if isinstance(ps.get("type"), str) else None
        if cls is None:
            continue
        yield from rows(cls.params, ps, path)
        if cls.type == "species":
            for s, props in _fields(ps.get("species")).items():
                for k, v in (props if isinstance(props, dict) else {}).items():
                    if k in species:
                        yield path + ("species", s, k), v, *species[k], ""
                if not isinstance(props, dict):
                    yield path + ("species", s), props, *species["D"], ""
        for d, over in _fields(ps.get("per_domain")).items():
            yield from rows(cls.params, _fields(over), path + ("per_domain", d))
            for s, props in _fields(over).items():
                if cls.type == "species" and isinstance(props, dict):
                    for k, v in props.items():
                        if k in species:
                            yield path + ("per_domain", d, s, k), v, *species[k], ""
        for name, v in _fields(ps.get("initial")).items():
            if name in solved:
                yield path + ("initial", name), v, solved[name].unit, solved[name].label or name, ""
        kinds = {b.name: b for b in cls.bcs}
        for b, entry in _fields(ps.get("boundaries")).items():
            listed = isinstance(entry, list)
            for j, bc in enumerate(entry if listed else [entry]):
                bc = _fields(bc)
                if isinstance(bc.get("type"), str) and bc["type"] in kinds:
                    yield from rows(kinds[bc["type"]].params, bc, path + (("boundaries", b, j) if listed else ("boundaries", b)))
    study = _fields(spec.get("study"))
    steps = [(("study", "steps", j), _fields(s)) for j, s in enumerate(_entries(study.get("steps")))] or [(("study",), study)]
    for path, step in steps:
        if step.get("type") == "transient":
            yield from rows([p for p in schema.study_params("transient") if p.unit], step, path)
        for name, values in _fields(step.get("ramp")).items():
            for j, v in enumerate(_entries(values)):
                yield path + ("ramp", name, j), v, ("like", name), name, ""
    for name, o in _fields(spec.get("outputs")).items():
        o = _fields(o)
        if o.get("kind", "average") not in ("inflow",) and "expr" in o:
            yield ("outputs", name, "expr"), o["expr"], None, name, ""
        for j, v in enumerate(_entries(o.get("at"))):
            yield ("outputs", name, "at", j), v, "m", "Point", ""
    for i, p in enumerate(_entries(spec.get("plots"))):
        p, path = _fields(p), ("plots", i)
        if p.get("kind") not in ("history", "geometry") and "expr" in p:
            yield path + ("expr",), p["expr"], None, "Quantity", ""
        for k in ("at", "start", "end"):
            for j, v in enumerate(_entries(p.get(k))):
                yield path + (k, j), v, "m", "Point", ""
        if "position" in p:
            yield path + ("position",), p["position"], "m", "Position", ""
    for name, sw in _fields(spec.get("sweeps")).items():
        for key, values in _fields(_fields(sw).get("parameters")).items():
            for v in _swept(values):
                yield ("sweeps", name, "parameters", key), v, ("like", key), key, ""


def _swept(values):
    if isinstance(values, (list, tuple)):
        return list(values)
    text = str(values)
    if ":" in text:
        parts = text.split(":")
        return parts[1:3] if parts[0] == "log" else parts[:2]
    return text.split(",")


def _dimension_of(geo):
    from .geometry import TEMPLATES
    t = TEMPLATES.get(geo.get("template")) if isinstance(geo.get("template"), str) else None
    return {"1D": 1, "2D": 2, "Axisymmetric": 2, "3D": 3}.get(t.group) if t else 2 if "shapes" in geo else None


def check(spec, model=None, under=None):
    """Every value of a model description whose unit does not fit, as a list of (path, message, level). ``model`` is the model
    built from it, which knows the solved fields. ``under`` keeps to some sections of the file."""
    names, out = Names(spec, model), []
    mass, moles = [], []
    unit_of = None
    for path, value, unit, label, how in settings(spec, model):
        if under is not None and path[0] not in under:
            continue
        if value is None or value == "" or (isinstance(value, str) and value.strip().lower() in _WORDS) or isinstance(value, (dict, list)):
            continue
        names.reader.faults = []
        m = names.reader.of(value)
        found = list(names.reader.faults)
        if isinstance(unit, tuple):                         # a value that takes the place of another one
            if unit_of is None:
                unit_of = {".".join(map(str, p)): u for p, _, u, _, _ in settings(spec, model) if not isinstance(u, tuple)}
            found += _in_place_of(unit[1], m, names, unit_of)
        elif unit is not None:
            hit = compare(m, unit, how == "difference", label)
            if hit and hit[0] == "mass":
                mass.append((path, hit[1], m))
            elif hit:
                found.append(hit)
            elif m.sure and m.dim[5] and _counts_amounts(spec, path):
                moles.append((path, m))
        for level, message in dict.fromkeys(found):
            out.append((path, message, level))
    if mass and moles:
        for path, _, m in mass:
            near = [(p, n) for p, n in moles if p[:2] == path[:2]]
            p, n = (near or moles)[0]
            bed = near and spec["physics"][path[1]].get("type") != "species"        # one entry of a bed has one solute
            out.append((path, f"{m.called or 'This'} counts mass, and {'.'.join(map(str, p))} counts moles"
                        + (f" with {n.called}" if n.called else "") + ". Use one of the two for a solute. To work in mol, divide by the "
                        "molar mass, as in 5[mg/L]/0.18[kg/mol].", "error" if bed and m.sure else "warning"))
    elif mass:
        out.append((mass[0][0], mass[0][1], "warning"))
    return out


def _counts_amounts(spec, path):
    return path[0] == "physics" and spec["physics"][path[1]].get("type") in ("species", "packed_bed", "porous_bed")


def _in_place_of(name, m, names, unit_of):
    """A swept or ramped value against the parameter, dimension or setting it replaces."""
    if name in names.of_shape:
        hit = compare(m, names.of_shape[name], label=name)
    elif name in names.params or name in names.dims:
        own = names(name)
        if own.dim is None or not own.sure:
            return []
        hit = compare(m, units.measure(own.dim)[1], label=name)
    else:
        hit = compare(m, unit_of[name], label=name) if unit_of.get(name) is not None else None
    return [hit if hit[0] != "mass" else ("warning", hit[1])] if hit else []


def refuse(spec, model=None, under=None):
    """Raise an ``ExprError`` for the first value whose unit cannot be right."""
    for path, message, level in check(spec, model, under):
        if level == "error":
            raise ExprError(f"{'.'.join(map(str, path))}: {message}")


def refuse_sweep(spec, params):
    """Raise an ``ExprError`` for values of a sweep that cannot take the place of what they replace."""
    for path, message, level in check({**spec, "sweeps": {"": {"parameters": params}}}, under=("sweeps",)):
        if level == "error":
            raise ExprError(f"{path[-1]}: {message}")


def problem(text, unit, names=None, difference=False, label="this setting"):
    """What is wrong with one value typed for a setting with the SI unit ``unit``, as (level, message) or None."""
    reader = names.reader if names is not None else Reader(lambda name: UNKNOWN)
    reader.faults = []
    m = reader.of(text)
    hits = list(reader.faults)
    hit = compare(m, unit, difference, label) if unit is not None else None
    hits += [hit] if hit else []
    return next((h for h in hits if h[0] == "error"), hits[0] if hits else None)
