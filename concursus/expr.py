"""Expression language used everywhere a number is accepted.

An expression is a number or a string such as ``"3[mm]"``, ``"k0*(1+0.01*(T-T0))"``
or ``"if(x<L/2, 1, 0)"``. ``^`` means power. ``pw(t, 0, 20, 600, 80, 1800, 80)`` joins the points
(0, 20), (600, 80), (1800, 80) with straight lines. A unit in square brackets multiplies the
value before it into SI units. Expressions are parsed into a syntax tree and walked with
a whitelist of node types; nothing is ever passed to ``eval``.
"""
from __future__ import annotations

import ast
import math
import operator
import re
from functools import lru_cache


class ExprError(ValueError):
    """A problem in an expression the user typed."""


_UNITS = {
    "m": 1.0, "s": 1.0, "kg": 1.0, "K": 1.0, "A": 1.0, "mol": 1.0, "rad": 1.0,
    "km": 1e3, "cm": 1e-2, "mm": 1e-3, "um": 1e-6, "nm": 1e-9, "angstrom": 1e-10,
    "inch": 0.0254, "ft": 0.3048,
    "min": 60.0, "h": 3600.0, "hr": 3600.0, "day": 86400.0, "ms": 1e-3, "us": 1e-6,
    "g": 1e-3, "mg": 1e-6, "ug": 1e-9, "ng": 1e-12, "lb": 0.45359237,
    "mmol": 1e-3, "umol": 1e-6, "nmol": 1e-9, "kmol": 1e3, "M": 1e3, "mM": 1.0,
    "uM": 1e-3, "nM": 1e-6,
    "L": 1e-3, "mL": 1e-6, "uL": 1e-9, "gal": 3.785411784e-3,
    "N": 1.0, "kN": 1e3, "mN": 1e-3, "J": 1.0, "kJ": 1e3, "cal": 4.184, "kcal": 4184.0,
    "eV": 1.602176634e-19, "W": 1.0, "kW": 1e3, "mW": 1e-3, "MW": 1e6,
    "Pa": 1.0, "kPa": 1e3, "MPa": 1e6, "GPa": 1e9, "bar": 1e5, "mbar": 1e2,
    "atm": 101325.0, "psi": 6894.757293168, "P": 0.1, "cP": 1e-3,
    "V": 1.0, "mV": 1e-3, "kV": 1e3, "ohm": 1.0, "S": 1.0, "mS": 1e-3, "uS": 1e-6,
    "F": 1.0, "uF": 1e-6, "nF": 1e-9, "pF": 1e-12, "C": 1.0, "T": 1.0, "mT": 1e-3,
    "H": 1.0, "mH": 1e-3, "uH": 1e-6, "mA": 1e-3, "uA": 1e-6, "kA": 1e3,
    "Hz": 1.0, "kHz": 1e3, "MHz": 1e6, "GHz": 1e9, "THz": 1e12, "deg": math.pi / 180.0, "percent": 1e-2,
    "rpm": 2 * math.pi / 60.0, "ppm": 1e-6,
}
_OFFSET_UNITS = {"degC": (1.0, 273.15), "degF": (5.0 / 9.0, 459.67 * 5.0 / 9.0)}

CONSTANTS = {
    "pi": math.pi,
    "R_gas": 8.31446261815324,        # J/(mol K)
    "F_const": 96485.33212331001,     # C/mol
    "eps0": 8.8541878188e-12,         # F/m
    "mu0": 1.25663706127e-6,          # H/m
    "sigma_sb": 5.670374419e-8,       # W/(m2 K4)
    "g_const": 9.80665,               # m/s2
}

FUNCTIONS = {
    "sin": 1, "cos": 1, "tan": 1, "asin": 1, "acos": 1, "atan": 1, "atan2": 2,
    "sinh": 1, "cosh": 1, "tanh": 1, "exp": 1, "log": 1, "log10": 1, "sqrt": 1,
    "abs": 1, "min": 2, "max": 2, "where": 3, "step": 1, "smoothstep": 2,
    "blackbody_below": 1,
}


def unit_factor(text: str) -> float:
    """SI factor of a unit such as ``W/(m*K)`` or ``cm^2/s``."""
    try:
        tree = ast.parse(text.strip().replace("^", "**"), mode="eval").body
    except SyntaxError as exc:
        raise ExprError(f"cannot read the unit [{text}]") from exc

    def walk(n):
        if isinstance(n, ast.Name):
            if n.id in _UNITS:
                return _UNITS[n.id]
            if n.id in _OFFSET_UNITS:
                return _OFFSET_UNITS[n.id][0]
            raise ExprError(f"unknown unit '{n.id}'")
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -walk(n.operand)
        if isinstance(n, ast.BinOp):
            a, b = walk(n.left), walk(n.right)
            if isinstance(n.op, ast.Mult):
                return a * b
            if isinstance(n.op, ast.Div):
                return a / b
            if isinstance(n.op, ast.Pow):
                return a ** b
        raise ExprError(f"cannot read the unit [{text}]")

    return walk(tree)


_NUM = r"(?:\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)"


def _apply_units(s: str) -> str:
    def offset(m):
        scale, off = _OFFSET_UNITS[m.group(2)]
        return f"({float(m.group(1)) * scale + off!r})"

    text = s
    s = re.sub(rf"(?<![\w.])(-?{_NUM})\s*\[(degC|degF)\]", offset, s)
    if re.search(r"\[(degC|degF)\]", s):
        raise ExprError("degC and degF must follow a plain number, e.g. 25[degC]")
    while m := re.search(r"\s*\[([^\[\]]+)\]", s):
        if re.match(r"\s*(\^|\*\*)", s[m.end():]):
            raise ExprError(f"'{text}' can be read two ways: write the power inside the unit, as in 2[mm^2], or put brackets "
                            "around the quantity, as in (2[mm])^2")
        a = _operand(s, m.start())
        s = f"{s[:a]}({s[a:m.start()]}*({unit_factor(m.group(1))!r})){s[m.end():]}"
    return s


def _operand(s: str, end: int) -> int:
    """Where the quantity a unit belongs to starts: a number, a name, a call or a bracket, with its power if it has one.
    So 1/5[mm] is 1/(5 mm), 10^2[mm] is 100 mm and 2^-1[mm] is half a millimetre."""
    head = s[:end].rstrip()
    a = len(head)
    if head.endswith(")"):
        depth = 0
        while a:
            a -= 1
            depth += (head[a] == ")") - (head[a] == "(")
            if not depth:
                break
        a -= len(re.search(r"[\w.]*$", head[:a]).group())
    elif m := re.search(rf"(?:(?<![\w.]){_NUM}|(?<![\w.])[A-Za-z_][\w.]*)$", head):
        a = m.start()
    else:
        raise ExprError(f"the unit in '{s}' must follow a number, a name or a closing bracket")
    m = re.search(r"\s*(?:\^|\*\*)\s*[-+]?\s*$", head[:a])
    return _operand(s, m.start()) if m else a


@lru_cache(maxsize=4096)
def parse(text: str) -> ast.AST:
    s = _apply_units(str(text).strip())
    s = re.sub(r"\bif\s*\(", "where(", s).replace("^", "**")
    if not s:
        raise ExprError("empty expression")
    try:
        return ast.parse(s, mode="eval").body
    except SyntaxError as exc:
        raise ExprError(f"cannot read the expression '{text}'") from exc


def names_in(text) -> set[str]:
    """Names an expression refers to (functions excluded)."""
    if not isinstance(text, str):
        return set()
    out = set()

    class V(ast.NodeVisitor):
        def visit_Call(self, n):
            for a in n.args:
                self.visit(a)
            if isinstance(n.func, ast.Name) and n.func.id in ("d", "dt"):
                return

        def visit_Name(self, n):
            out.add(n.id)

        def visit_Attribute(self, n):
            if isinstance(n.value, ast.Name):
                out.add(f"{n.value.id}.{n.attr}")

    V().visit(parse(text))
    return out


class PyMath:
    """Plain-number math, used for geometry parameters."""

    @staticmethod
    def call(name, *a):
        if name == "where":
            return a[1] if a[0] > 0 else a[2]
        if name == "step":
            return 1.0 if a[0] > 0 else 0.0
        if name == "smoothstep":
            return 0.5 * (1 + math.tanh(a[0] / a[1]))
        if name == "min":
            return min(a)
        if name == "max":
            return max(a)
        return {"asin": math.asin, "acos": math.acos, "atan": math.atan, "abs": abs}.get(
            name, getattr(math, name, None))(*a)

    @staticmethod
    def compare(op, a, b):
        return a < b if op == "<" else a > b

    @staticmethod
    def both(a, b):
        return a and b


_COMPARE = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge}


def evaluate(text, resolve, M=PyMath):
    """Evaluate an expression. ``resolve(name)`` supplies the value of each name;
    ``d(f,x)`` and ``dt(f)`` are passed to it as ``"d:f:x"`` and ``"dt:f"``."""
    if isinstance(text, bool):
        return float(text)
    if isinstance(text, (int, float)):
        return float(text)
    if text is None:
        raise ExprError("a value is missing")

    def condition(n):
        """What the first argument of where() needs: true or false when only plain numbers are compared, so that
        4 <= 4 holds, and otherwise something the backend takes as positive or not."""
        if isinstance(n, ast.Compare) and len(n.ops) == 1:
            a, b = walk(n.left), walk(n.comparators[0])
            if isinstance(a, (int, float)) and isinstance(b, (int, float)) and type(n.ops[0]) in _COMPARE:
                return bool(_COMPARE[type(n.ops[0])](a, b))
            if isinstance(n.ops[0], (ast.Lt, ast.LtE)):
                return M.compare("<", a, b)
            if isinstance(n.ops[0], (ast.Gt, ast.GtE)):
                return M.compare(">", a, b)
        elif isinstance(n, ast.BoolOp) and isinstance(n.op, ast.And):
            vals = [condition(v) for v in n.values]
            if any(v is False for v in vals):
                return False
            vals = [v for v in vals if v is not True]
            if not vals:
                return True
            r = vals[0]
            for v in vals[1:]:
                r = M.both(r, v)
            return r
        elif not isinstance(n, (ast.Compare, ast.BoolOp)):
            return walk(n)
        raise ExprError(f"'{text}' uses something that is not allowed in a condition: use <, > and 'and'")

    def walk(n):
        if isinstance(n, ast.Constant):
            if isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
                return float(n.value)
        elif isinstance(n, ast.Name):
            return resolve(n.id)
        elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
            return resolve(f"{n.value.id}.{n.attr}")
        elif isinstance(n, ast.UnaryOp):
            v = walk(n.operand)
            if isinstance(n.op, ast.USub):
                return -v
            if isinstance(n.op, ast.UAdd):
                return v
        elif isinstance(n, ast.BinOp):
            a, b = walk(n.left), walk(n.right)
            if isinstance(n.op, ast.Add):
                return a + b
            if isinstance(n.op, ast.Sub):
                return a - b
            if isinstance(n.op, ast.Mult):
                return a * b
            if isinstance(n.op, ast.Div):
                return a / b
            if isinstance(n.op, ast.Pow):
                return power(a, b, M)
        elif isinstance(n, (ast.Compare, ast.BoolOp)):     # a condition used as a number is 1 or 0
            c = condition(n)
            return (1.0 if c else 0.0) if isinstance(c, bool) else M.call("where", c, 1.0, 0.0)
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            f = n.func.id
            if f == "d" and len(n.args) == 2 and all(isinstance(a, ast.Name) for a in n.args):
                return resolve(f"d:{n.args[0].id}:{n.args[1].id}")
            if f == "dt" and len(n.args) == 1 and isinstance(n.args[0], ast.Name):
                return resolve(f"dt:{n.args[0].id}")
            if f == "pw":
                v = [walk(q) for q in n.args]
                if len(v) < 5 or len(v) % 2 == 0 or not all(isinstance(q, float) for q in v[1:]):
                    raise ExprError("pw(x, x0, y0, x1, y1, ...) needs at least two points given as numbers")
                xs, ys = v[1::2], v[2::2]
                if any(b <= a for a, b in zip(xs, xs[1:])):
                    raise ExprError("the x values in pw(...) must increase")
                out = ys[0]
                for i in range(len(xs) - 1):        # constant before the first point and after the last
                    slope = (ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i])
                    if slope:
                        out = out + slope * (M.call("min", M.call("max", v[0], xs[i]), xs[i + 1]) - xs[i])
                return out
            if f not in FUNCTIONS:
                raise ExprError(f"unknown function '{f}' in '{text}'")
            if len(n.args) != FUNCTIONS[f]:
                raise ExprError(f"{f}() takes {FUNCTIONS[f]} argument(s) in '{text}'")
            if f == "where":
                c, yes, no = condition(n.args[0]), walk(n.args[1]), walk(n.args[2])
                return (yes if c else no) if isinstance(c, bool) else M.call(f, c, yes, no)
            if f == "blackbody_below":
                return blackbody_below(walk(n.args[0]), M)
            return M.call(f, *[walk(a) for a in n.args])
        raise ExprError(f"'{text}' uses something that is not allowed in an expression")

    return walk(parse(str(text)))


def blackbody_below(wavelength_times_T, M=PyMath):
    """Share of what a black body radiates that lies below a wavelength, from wavelength times temperature (m K).
    With z = c2/(wavelength T): a series in exp(-z) for large z and one in powers of z for small z."""
    z = 1.438776877e-2 / M.call("max", wavelength_times_T, 2e-5)
    c = 15.0 / math.pi ** 4
    small = M.call("min", z, 2.0)
    z2 = small * small
    tail = 0.0
    for b in reversed(_PLANCK_SERIES):
        tail = tail * z2 + b
    long = 1.0 - c * small * z2 * (1.0 / 3.0 - 0.125 * small + z2 * tail)
    big = M.call("max", z, 2.0)
    e, total = M.call("exp", -1.0 * big), 0.0
    for n in range(16, 0, -1):          # Horner in exp(-z): the n-th term is exp(-n z) (z^3/n + 3 z^2/n^2 + ...)
        total = e * (total + (((big / n + 3.0 / n ** 2) * big + 6.0 / n ** 3) * big + 6.0 / n ** 4))
    return M.call("where", M.compare("<", z, 2.0), long, c * total)


# B_2k / ((2k)! (2k + 3)) for k = 1, 2, ...: the integral of z^3/(e^z - 1), term by term
_PLANCK_SERIES = [b / (math.factorial(2 * k) * (2 * k + 3)) for k, b in enumerate(
    (1 / 6, -1 / 30, 1 / 42, -1 / 30, 5 / 66, -691 / 2730, 7 / 6, -3617 / 510, 43867 / 798, -174611 / 330), 1)]


def power(a, b, M):
    if isinstance(b, float) and b == int(b) and 0 <= b <= 4:
        out = 1.0
        for _ in range(int(b)):
            out = out * a if not (isinstance(out, float) and out == 1.0) else a
        return out
    if isinstance(a, float) and isinstance(b, float):
        return a ** b
    if isinstance(b, float) and b == int(b) and -4 <= b < 0:
        return 1.0 / power(a, -b, M)
    return M.call("exp", b * M.call("log", a))


def numeric(text, table: dict | None = None, _busy=()) -> float:
    """Evaluate to a plain number, with names looked up (and evaluated) in ``table``."""
    table = table or {}

    def resolve(name):
        if name in _busy:
            raise ExprError(f"'{name}' is defined in terms of itself")
        if name in table:
            return numeric(table[name], table, (*_busy, name))
        if name in CONSTANTS:
            return CONSTANTS[name]
        raise ExprError(f"unknown name '{name}'")

    try:
        return float(evaluate(text, resolve))
    except (ZeroDivisionError, OverflowError) as exc:
        raise ExprError(f"'{text}' cannot be computed: {exc}") from exc
    except ValueError as exc:
        if isinstance(exc, ExprError):
            raise
        raise ExprError(f"'{text}' cannot be computed: {exc}") from exc
