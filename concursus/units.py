"""Units: their size in SI units, what they measure, and which ones are offered for a setting.

Every unit has a factor that turns a value into SI units and a dimension, the powers of metre, kilogram, second,
ampere, kelvin, mole and radian in it. ``read`` gives both for a unit as it is typed in square brackets. The radian
is kept only to tell a frequency from an angular speed; everywhere else an angle counts as a plain number.

Whether the unit of an expression fits the setting it stands in is worked out in ``dimensions``.
"""
from __future__ import annotations

import math
import re
from difflib import get_close_matches
from functools import lru_cache


class UnitError(ValueError):
    """A unit that cannot be read."""


BASE = ("m", "kg", "s", "A", "K", "mol", "rad")
PURE = (0.0,) * len(BASE)

# what the units of a group measure, in units above it, and the size of each in SI units
_GROUPS = [
    ("m", {"m": 1.0, "km": 1e3, "dm": 0.1, "cm": 1e-2, "mm": 1e-3, "um": 1e-6, "nm": 1e-9, "pm": 1e-12, "angstrom": 1e-10,
           "in": 0.0254, "inch": 0.0254, "mil": 2.54e-5, "ft": 0.3048}),
    ("s", {"s": 1.0, "ms": 1e-3, "us": 1e-6, "ns": 1e-9, "ps": 1e-12, "min": 60.0, "h": 3600.0, "hr": 3600.0, "day": 86400.0}),
    ("kg", {"kg": 1.0, "g": 1e-3, "mg": 1e-6, "ug": 1e-9, "ng": 1e-12, "tonne": 1e3, "lb": 0.45359237}),
    ("K", {"K": 1.0, "mK": 1e-3}),
    ("A", {"A": 1.0, "mA": 1e-3, "uA": 1e-6, "nA": 1e-9, "kA": 1e3}),
    ("mol", {"mol": 1.0, "mmol": 1e-3, "umol": 1e-6, "nmol": 1e-9, "kmol": 1e3}),
    ("rad", {"rad": 1.0, "mrad": 1e-3, "deg": math.pi / 180.0}),
    ("", {"percent": 1e-2, "ppm": 1e-6, "ppb": 1e-9}),
    ("mol/m^3", {"M": 1e3, "mM": 1.0, "uM": 1e-3, "nM": 1e-6}),
    ("m^3", {"L": 1e-3, "mL": 1e-6, "uL": 1e-9, "gal": 3.785411784e-3}),
    ("kg*m/s^2", {"N": 1.0, "kN": 1e3, "MN": 1e6, "mN": 1e-3, "uN": 1e-6, "lbf": 4.4482216152605}),
    ("N*m", {"J": 1.0, "mJ": 1e-3, "kJ": 1e3, "MJ": 1e6, "cal": 4.184, "kcal": 4184.0, "Wh": 3600.0, "kWh": 3.6e6,
             "eV": 1.602176634e-19}),
    ("J/s", {"W": 1.0, "kW": 1e3, "mW": 1e-3, "uW": 1e-6, "MW": 1e6}),
    ("N/m^2", {"Pa": 1.0, "hPa": 1e2, "kPa": 1e3, "MPa": 1e6, "GPa": 1e9, "mPa": 1e-3, "bar": 1e5, "mbar": 1e2, "atm": 101325.0,
               "torr": 101325.0 / 760.0, "mmHg": 133.322387415, "psi": 6894.757293168, "ksi": 6894757.293168}),
    ("Pa*s", {"P": 0.1, "cP": 1e-3}),
    ("m^2", {"darcy": 9.869233e-13}),
    ("A*s", {"C": 1.0, "mC": 1e-3, "uC": 1e-6, "nC": 1e-9}),
    ("W/A", {"V": 1.0, "mV": 1e-3, "uV": 1e-6, "kV": 1e3}),
    ("V/A", {"ohm": 1.0, "kohm": 1e3, "Mohm": 1e6}),
    ("A/V", {"S": 1.0, "mS": 1e-3, "uS": 1e-6}),
    ("C/V", {"F": 1.0, "uF": 1e-6, "nF": 1e-9, "pF": 1e-12}),
    ("V*s", {"Wb": 1.0}),
    ("Wb/m^2", {"T": 1.0, "mT": 1e-3, "gauss": 1e-4}),
    ("Wb/A", {"H": 1.0, "mH": 1e-3, "uH": 1e-6}),
    ("1/s", {"Hz": 1.0, "kHz": 1e3, "MHz": 1e6, "GHz": 1e9, "THz": 1e12}),
    ("rad/s", {"rpm": 2 * math.pi / 60.0}),
]
OFFSET_UNITS = {"degC": (1.0, 273.15), "degF": (5.0 / 9.0, 459.67 * 5.0 / 9.0)}     # these need a plain number in front
UNITS: dict = {}                        # name -> (factor, dimension); degC and degF stand for a step of one degree here

# other ways to write a unit, put right without a word
_SAME = {"\u00b5": "u", "\u03bc": "u", "\u2126": "ohm", "\u03a9": "ohm", "\u00b7": "*", "\u22c5": "*", "\u00d7": "*",
         "\u00b0C": "degC", "\u00b0F": "degF", "\u00b0": "deg", "\u00c5": "angstrom", "\u212b": "angstrom", "%": "percent", "**": "^",
         "\u207b": "^-", "\u2212": "-"}
_RAISED = str.maketrans("\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079", "0123456789")
# what people type for a unit this program has under another name
_MEANT = {"sec": "s", "second": "s", "seconds": "s", "minute": "min", "minutes": "min", "hour": "h", "hours": "h", "hrs": "h",
          "d": "day", "days": "day", "l": "L", "ml": "mL", "ul": "uL", "liter": "L", "litre": "L", "micron": "um", "microns": "um",
          "inches": "in", "feet": "ft", "foot": "ft", "meter": "m", "metre": "m", "meters": "m", "Kg": "kg", "KG": "kg",
          "Celsius": "degC", "celsius": "degC", "Kelvin": "K", "kelvin": "K", "Fahrenheit": "degF", "hz": "Hz", "pa": "Pa",
          "mpa": "MPa", "Mpa": "MPa", "gpa": "GPa", "Gpa": "GPa", "kpa": "kPa", "Kpa": "kPa", "w": "W", "Watt": "W", "Ohm": "ohm",
          "degrees": "deg", "degree": "deg", "cp": "cP", "Torr": "torr", "Atm": "atm", "Bar": "bar", "siemens": "S"}

_TOKEN = re.compile(r"\s*(?:(?P<number>\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)|(?P<name>[A-Za-z_]+)(?P<power>\d+)?"
                    r"|(?P<sign>[-+*/^()]))")


def tidy(text):
    """A unit in the letters the program uses: 'µm' becomes 'um', 'm²' becomes 'm^2', '°C' becomes 'degC'."""
    s = str(text)
    for a, b in _SAME.items():
        s = s.replace(a, b)
    s = re.sub("(\\^-)?([\u2070\u00b9\u00b2\u00b3\u2074-\u2079]+)", lambda m: "^" + ("-" if m.group(1) else "")
               + m.group(2).translate(_RAISED), s)
    return s.strip()


def _tokens(text):
    s, pos, out = tidy(text), 0, []
    while pos < len(s):
        m = _TOKEN.match(s, pos)
        if not m:
            raise UnitError(f"cannot read the unit [{text}]")
        if m.group("number"):
            out.append(("number", float(m.group("number"))))
        elif m.group("name"):
            out.append(("name", m.group("name")))
            if m.group("power"):                        # m3 is short for m^3
                out += [("sign", "^"), ("number", float(m.group("power")))]
        else:
            out.append(("sign", m.group("sign")))
        pos = m.end()
        if not s[pos:].strip():
            break
    return out


def _known(name, text):
    if name in UNITS:
        return UNITS[name]
    meant = _MEANT.get(name) or next(iter([u for u in UNITS if u.lower() == name.lower()]
                                          or get_close_matches(name, list(UNITS), 1, 0.75)), None)
    raise UnitError(f"unknown unit '{name}'" + (f", did you mean {meant}?" if meant else ""))


@lru_cache(maxsize=1024)
def read(text):
    """(factor, dimension) of a unit such as ``W/(m*K)``, ``cm^2/s`` or ``mol/(m2 s)``."""
    todo, unclear = _tokens(text), UnitError(f"cannot read the unit [{text}]")
    if not todo:
        raise unclear
    at = 0

    def peek():
        return todo[at] if at < len(todo) else (None, None)

    def take():
        nonlocal at
        at += 1
        return todo[at - 1]

    def exponent():
        """The number after ^: 2, -1, 0.5 or (1/2)."""
        if peek() == ("sign", "("):
            take()
            top = exponent()
            if peek() == ("sign", "/"):
                take()
                top /= exponent() or math.nan
            if peek() != ("sign", ")"):
                raise unclear
            take()
            return top
        sign = 1.0
        while peek() in (("sign", "-"), ("sign", "+")):
            sign *= -1.0 if take()[1] == "-" else 1.0
        if peek() == ("sign", "("):                                 # m^-(1/2)
            return sign * exponent()
        kind, value = peek()
        if kind != "number":
            raise unclear
        take()
        return sign * value

    def item():
        kind, value = peek()
        if kind == "number":
            take()
            out = (value, PURE)
        elif kind == "name":
            take()
            out = _known(value, text)
        elif (kind, value) == ("sign", "("):
            take()
            out = product()
            if peek() != ("sign", ")"):
                raise unclear
            take()
        else:
            raise unclear
        if peek() == ("sign", "^"):
            take()
            e = exponent()
            out = (out[0] ** e, power(out[1], e))
        return out

    def product():
        f, d = item()
        divided = False
        while True:
            kind, value = peek()
            if (kind, value) in (("sign", "*"), ("sign", "/")):
                take()
                g, e = item()
                f, d = (f * g, times(d, e)) if value == "*" else (f / g, over(d, e))
                divided = divided or value == "/"
            elif kind in ("name", "number") or (kind, value) == ("sign", "("):     # a space multiplies
                if divided:
                    raise UnitError(f"the unit [{text}] can be read two ways: put brackets around what is divided by, "
                                    "as in J/(kg*K)")
                g, e = item()
                f, d = f * g, times(d, e)
            else:
                return f, d
    try:
        out = product()
    except (ArithmeticError, TypeError):                            # [m/0], [km^999]
        raise unclear from None
    if at != len(todo) or not math.isfinite(out[0]) or not all(map(math.isfinite, out[1])):
        raise unclear
    return out


def times(a, b):
    return tuple(_round(x + y) for x, y in zip(a, b))


def over(a, b):
    return tuple(_round(x - y) for x, y in zip(a, b))


def power(a, e):
    return tuple(_round(x * e) for x in a)


def _round(x):
    return round(x, 9) + 0.0


for _k, _b in enumerate(BASE):
    UNITS[_b] = (1.0, tuple(1.0 if _i == _k else 0.0 for _i in range(len(BASE))))
for _like, _members in _GROUPS:
    _dim = read(_like)[1] if _like else PURE
    UNITS.update({_name: (_f, _dim) for _name, _f in _members.items()})
UNITS.update({_name: (_f, read("K")[1]) for _name, (_f, _) in OFFSET_UNITS.items()})
read.cache_clear()


def dimension(text):
    """The dimension of a unit as a settings list writes it, or None when it is not one unit."""
    try:
        return read(text)[1] if text else PURE
    except UnitError:
        return None


def same(a, b):
    """Whether two dimensions measure the same, an angle counting as a plain number. Powers may differ by a little: three
    times 1/3 is not quite 1, and fitted formulas are often written with 0.33 for a third."""
    return all(abs(x - y) < 0.03 for x, y in zip(a[:-1], b[:-1]))


def is_pure(d):
    return same(d, PURE)


def by_mass(d):
    """A dimension with amounts counted in kilograms in place of moles."""
    return (d[0], _round(d[1] + d[5]), *d[2:5], 0.0, 0.0)


# ---------------------------------------------------------------- what a dimension is called and which units are offered

# (what it is, the SI unit, other units in common use)
MEASURES = [
    ("a length", "m", "cm mm um nm in ft"),
    ("an area", "m^2", "cm^2 mm^2 um^2 in^2"),
    ("a volume", "m^3", "L mL uL cm^3 mm^3"),
    ("a time", "s", "ms us min h day"),
    ("a mass", "kg", "g mg ug lb"),
    ("a temperature", "K", "degC degF"),
    ("an amount", "mol", "mmol umol nmol"),
    ("a speed", "m/s", "cm/s mm/s um/s m/h cm/h ft/s"),
    ("a flow rate", "m^3/s", "L/min mL/min mL/h uL/min"),
    ("a mass flow", "kg/s", "g/s g/min kg/h"),
    ("a rate", "1/s", "1/min 1/h 1/day"),
    ("a frequency", "Hz", "kHz MHz GHz THz"),
    ("an angular speed", "rad/s", "rpm deg/s"),
    ("an angle", "rad", "deg mrad"),
    ("a density", "kg/m^3", "g/cm^3 g/mL g/L mg/L"),
    ("a concentration", "mol/m^3", "mol/L mmol/L umol/L nmol/L"),
    ("an amount per mass", "mol/kg", "mmol/g umol/g"),
    ("a volume per mass", "m^3/kg", "L/kg L/g mL/g cm^3/g"),
    ("a volume per amount", "m^3/mol", "L/mol L/mmol cm^3/mol"),
    ("a diffusivity", "m^2/s", "cm^2/s mm^2/s um^2/s"),
    ("a molar flux", "mol/(m^2*s)", "mmol/(m^2*s) mol/(cm^2*s) umol/(cm^2*s)"),
    ("a reaction rate", "mol/(m^3*s)", "mol/(L*s) mmol/(L*s) mol/(L*min) mmol/(L*h)"),
    ("a pressure or stress", "Pa", "kPa MPa GPa bar mbar atm psi torr"),
    ("a force", "N", "mN kN lbf"),
    ("a viscosity", "Pa*s", "mPa*s cP P"),
    ("a force per volume", "N/m^3", "kN/m^3 MN/m^3 N/cm^3 N/mm^3"),
    ("a force per length", "N/m", "mN/m N/mm kN/m"),
    ("an energy", "J", "mJ kJ MJ cal kcal Wh kWh eV"),
    ("a power", "W", "mW uW kW MW"),
    ("a power per length", "W/m", "W/cm W/mm kW/m"),
    ("a heat flux", "W/m^2", "kW/m^2 W/cm^2 mW/cm^2 W/mm^2"),
    ("a heat source", "W/m^3", "kW/m^3 MW/m^3 W/cm^3 W/mm^3 W/L"),
    ("a heat transfer coefficient", "W/(m^2*K)", "kW/(m^2*K) W/(cm^2*K)"),
    ("a thermal conductivity", "W/(m*K)", "W/(cm*K) mW/(m*K)"),
    ("a heat capacity", "J/(kg*K)", "kJ/(kg*K) J/(g*K) cal/(g*K)"),
    ("an energy per amount", "J/mol", "kJ/mol cal/mol kcal/mol"),
    ("an energy per mass", "J/kg", "J/g kJ/kg cal/g"),
    ("an energy per volume", "J/m^3", "kJ/m^3 MJ/m^3 J/cm^3"),
    ("an energy per area", "J/m^2", "mJ/cm^2 J/cm^2 kJ/m^2"),
    ("a value per kelvin", "1/K", "ppm/K percent/K"),
    ("a value per length", "1/m", "1/cm 1/mm 1/um"),
    ("an electric potential", "V", "mV kV"),
    ("an electric field", "V/m", "V/cm V/mm kV/mm"),
    ("an electric current", "A", "mA uA kA"),
    ("a current density", "A/m^2", "A/cm^2 mA/cm^2 A/mm^2"),
    ("a current per volume", "A/m^3", "A/cm^3 mA/cm^3"),
    ("a current per length", "A/m", "kA/m A/cm A/mm"),
    ("an electric charge", "C", "mC uC nC"),
    ("a charge density", "C/m^3", "mC/m^3 uC/cm^3"),
    ("a charge per area", "C/m^2", "mC/m^2 uC/cm^2"),
    ("an electrical conductivity", "S/m", "S/cm mS/cm uS/cm"),
    ("a resistance", "ohm", "kohm Mohm"),
    ("a resistivity", "ohm*m", "ohm*cm ohm*mm"),
    ("a capacitance", "F", "uF nF pF"),
    ("an inductance", "H", "mH uH"),
    ("a magnetic flux density", "T", "mT gauss"),
    ("a vector potential", "Wb/m", "T*mm"),
    ("a permeability of a porous body", "m^2", "um^2 darcy cm^2"),
]
_BY_DIM: dict = {}
for _what, _si, _others in MEASURES:
    _BY_DIM.setdefault(read(_si)[1], (_what, _si, tuple(_others.split())))


def measure(dim, unit=""):
    """(what it is, SI unit, other common units) for a dimension. A dimension without a name of its own has '' for a name.
    ``unit`` picks among the names of one dimension: J/cm^3 is an energy per volume and MPa a pressure."""
    unit, dim = shown(unit), tuple(round(x) + 0.0 if abs(x - round(x)) < 0.03 else round(x, 3) for x in dim)
    hit = next(((w, s, tuple(o.split())) for w, s, o in MEASURES if unit and unit in (s, *o.split())), None) or _BY_DIM.get(dim)
    if hit is None and dim[-1]:                                 # 1/(m*rad) and the like: the angle is a number
        hit = _BY_DIM.get((*dim[:-1], 0.0))
    if hit:
        return hit
    return ("a plain number", "", ("percent", "ppm")) if is_pure(dim) else ("", spell(dim), ())


def spell(dim):
    """A dimension written out in base units, e.g. kg/(m*s^2)."""
    powers = dict(zip(BASE, dim))

    def part(sign):
        out = []
        for b in ("kg", "mol", "A", "K", "m", "s"):
            e = powers[b]
            if e * sign > 0:
                e = abs(e)
                out.append(b if e == 1 else f"{b}^{e:g}")
        return out
    top, below = part(1), part(-1)
    if not below:
        return "*".join(top)
    return ("*".join(top) or "1") + "/" + (below[0] if len(below) == 1 else "(" + "*".join(below) + ")")


def offered(unit, current=""):
    """The units to choose from for a setting with this SI unit, the SI unit first. Nothing for a setting without one.
    ``current`` is added when it is not among them, in the spelling a model file takes."""
    dim = dimension(unit)
    if not unit or dim is None:
        return []
    text = shown(unit)
    listed = [s for _, s, _ in MEASURES]
    si = text if text in listed else next((s for s in listed if read(s) == read(text)), None) or measure(dim)[1]
    others = next((o.split() for _, s, o in MEASURES if s == si), [])
    out = [si, *others]
    if current and shown(current) not in out:
        out.append(shown(current))
    return out


def shown(unit):
    """A unit in the spelling a model file takes, W/(m K) as W/(m*K) and kg/m3 as kg/m^3."""
    s = re.sub(r"\s*([*/^])\s*", r"\1", tidy(unit or ""))             # W / m^2: the spaces beside a sign mean nothing
    s = re.sub(r"\(\s+|\s+\)", lambda m: m.group().strip(), s)
    s = re.sub(r"(?<![\d.][eE])(?<=[A-Za-z])(?=\d)", "^", s)
    return re.sub(r"\s+", "*", s)


def pretty(unit):
    """A unit as it is shown: W/(m²·K), µm, °C."""
    s = re.sub(r"\bu(?=(m|s|g|L|N|W|A|V|C|S|F|H|M|mol)\b)", "\u00b5", shown(unit))
    s = re.sub(r"\^(-?\d+)(?![\d.])", lambda m: m.group(1).translate(str.maketrans("-0123456789", "\u207b\u2070\u00b9\u00b2\u00b3\u2074"
                                                                            "\u2075\u2076\u2077\u2078\u2079")), s)
    return s.replace("*", "\u00b7").replace("degC", "\u00b0C").replace("degF", "\u00b0F")


def convert(number, unit, to):
    """A value given in one unit as the number that stands for the same value in another."""
    f, off = OFFSET_UNITS.get(unit) or (read(unit)[0] if unit else 1.0, 0.0)
    g, back = OFFSET_UNITS.get(to) or (read(to)[0] if to else 1.0, 0.0)
    return float(f"{(float(number) * f + off - back) / g:.12g}")
