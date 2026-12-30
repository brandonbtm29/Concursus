"""What a number and its unit look like in a field, and what a typed text means in the model file.

The model file is the only place a unit is kept: a field that shows 25 beside mm stands for ``25[mm]``, and one that
shows 0.025 beside the SI unit for the plain number ``0.025``. Nothing here needs a window.
"""
from __future__ import annotations

import re

from .. import units
from ..expr import ExprError, evaluate

NUMBER = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
_SUM = r"[\d\s.+\-*/^()eE]+"                                    # arithmetic with plain numbers and nothing else
_LETTER = r"A-Za-z\u00b5\u03bc\u00b0\u03a9\u2126\u00c5\u212b%"
_DEGREES = {"C": "degC", "F": "degF", "c": "degC", "f": "degF"}


def _closed(text):
    """Whether the bracket that opens a text is the one that ends it: true for (1+2), not for (1)+(2)."""
    depth = 0
    for i, ch in enumerate(text):
        depth += (ch == "(") - (ch == ")")
        if depth == 0:
            return i == len(text) - 1
    return False


def _sum(text):
    """Whether a text is arithmetic with plain numbers that comes to a number, such as 2*25."""
    if not re.fullmatch(_SUM, text) or re.search("[eE]", re.sub(r"(?:\d+\.?\d*|\.\d+)[eE][+-]?\d+", "", text)):
        return False                                            # an e by itself is a name
    try:
        value(text)
        return True
    except (ExprError, ArithmeticError, ValueError, KeyError, TypeError):           # (-2)^0.5 is no real number
        return False


def split(text):
    """The number and the unit of a single quantity: ('25', 'mm') for 25[mm], ('2*25', 'mm') for (2*25)[mm] and ('25', '')
    for a plain number or a sum of them. None for anything else, such as a name or a formula."""
    t = str(text).strip()
    if re.fullmatch(NUMBER, t) or _sum(t):
        return t, ""
    m = re.fullmatch(rf"({NUMBER}|\({_SUM}\))\s*\[([^\[\]]+)\]", t)
    if not m:
        return None
    number, unit = m.group(1), units.tidy(m.group(2))
    if number.startswith("("):
        if not _closed(number):
            return None
        number = number[1:-1].strip()
    return number, unit


def join(number, unit):
    """The text that stands for a number in a unit, the plain number when there is none."""
    number = str(number).strip()
    if not unit or not number:
        return number
    if unit in units.OFFSET_UNITS and not re.fullmatch(NUMBER, number):     # only a plain number can have degrees
        number = f"{value(number):.12g}"
    return f"{number}[{unit}]" if re.fullmatch(NUMBER, number) else f"({number})[{unit}]"


def value(number):
    return float(evaluate(number, {}.__getitem__))


def typed(text, si=None, unit=""):
    """What a text typed into a field means. ``25`` takes the unit that stands beside the field, ``25 mm`` and ``25[mm]``
    bring their own, and a formula is left as it is. ``si`` is the SI unit of the setting where it has one."""
    t = str(text).strip()
    if not t:
        return ""
    q = split(t)
    if q and q[1]:
        return join(*q)
    m = re.fullmatch(rf"({NUMBER})\s*((?:(?<![\d.])1\s*/\s*)?[{_LETTER}].*)", t)     # the 1 of 0.1/s belongs to the number
    if m and not re.search(r"[\[\]=<>,+]", m.group(2)):          # 25 mm, 25mm, 5 W/(m K), 3 1/min
        word = units.tidy(m.group(2))
        if si == "K":
            word = _DEGREES.get(word, word)
        if re.fullmatch(r"[A-Za-z_]+", word) or units.dimension(word) is not None:
            return f"{m.group(1)}[{units.shown(word)}]"
    return join(t, unit) if unit and q else t


def typed_together(texts, si=None, unit=""):
    """What the values of one list or range mean. A unit after one of them stands for all of them: 20, 30, 40 mm."""
    got = [split(typed(t, si)) for t in texts]
    own = {q[1] for q in got if q and q[1]}
    if len(own) == 1 and not any("[" in str(t) for t in texts):
        unit = own.pop()
    return [typed(t, si, unit) for t in texts]


def fits(unit, si):
    """Whether a unit can stand beside a field with this SI unit: it measures the same, or mass where moles are counted.
    Without ``si`` any unit can."""
    if not unit or si is None:
        return True
    have, want = units.dimension(unit), units.dimension(si)
    return have is not None and want is not None and (units.same(have, want) or units.by_mass(have) == units.by_mass(want))


def shared(texts, si=None):
    """The numbers of some quantities and the one unit they have in common, or None when there is no such unit. A blank
    stays blank, and a zero goes with every unit except degrees."""
    got = [split(t) if str(t).strip() else ("", None) for t in texts]
    if None in got:
        return None
    real = [(n, u) for n, u in got if n]
    own = {u for n, u in real if not _is_zero(n)} or {u for _, u in real if u} or {""}
    if len(own) > 1:
        return None
    unit, scales = own.pop(), units.OFFSET_UNITS
    if any(u != unit and (unit in scales or u in scales) for _, u in real):         # 0 K is not 0 degC
        return None
    if not fits(unit, si) or any(not fits(u, unit if si is None else si) for _, u in real):
        return None
    return [n for n, _ in got], unit


def _is_zero(number):
    return bool(re.fullmatch(r"[+-]?0*\.?0*(?:[eE][+-]?\d+)?", number)) and "0" in number


def together(numbers, unit):
    """The texts of some numbers in one unit. A zero stays a plain 0, unless nothing else would keep the unit."""
    keep = unit in units.OFFSET_UNITS or all(_is_zero(n) for n in numbers if n)
    return [n if _is_zero(n) and not keep else join(n, unit) for n in numbers]


def neat(texts):
    """Quantities in the one spelling the window writes, so that the same value reads the same."""
    texts = [str(t).strip() for t in texts]
    got = shared(texts)
    return together(*got) if got else [join(*split(t)) if split(t) else t for t in texts]


def change(numbers, unit, to, convert):
    """The numbers for another unit: the same ones, or with ``convert`` those that stand for the same size."""
    return [f"{units.convert(value(n), unit, to):.12g}" if n and convert else n for n in numbers]


def convertible(unit, to):
    """Whether a value in one unit has a value in the other. A concentration by mass has none in mol."""
    a, b = units.dimension(unit), units.dimension(to)
    return a is not None and b is not None and a[:-1] == b[:-1] and a[-1] == b[-1]


def standing(texts, si, unit, one=True):
    """The numbers of the texts in a field and the unit they stand in; ``unit`` is the one beside them. The unit is None for
    quantities in different units, or in one that does not fit. None when one of the texts is a formula. ``one`` tells that the
    texts stand in one line, where a unit after the last is for all of them."""
    now = typed_together(texts, si, unit) if one else [typed(t, si, unit) for t in texts]
    parts = [split(t) if t else ("", "") for t in now]
    if None in parts:
        return None
    return shared(now, si) or ([n for n, _ in parts], None)


def repick(texts, si, unit, to, convert, one=True):
    """What the texts of a field become when the unit ``to`` is picked for them; ``unit`` stood beside them until now.
    None when one of them is a formula. Quantities in different units, or in one that does not fit, keep their numbers."""
    got = standing(texts, si, unit, one)
    if got is None:
        return None
    numbers, now = got
    return together(change(numbers, now or si or "", to or si or "", convert and now is not None), to)


def swept(text, by_hand=False, si=None):
    """The quantities in the values of a sweep and what puts them back: '1[mm]:5[mm]:9' holds the first two. ``by_hand`` is
    for a text just typed, in which a unit at the end is for the whole range: 5:15:5 mm."""
    t = str(text).strip()
    if ":" in t:
        parts = t.split(":")
        log = parts[0].strip() == "log"
        ends = parts[1:3] if log else parts[:2]
        rest = parts[3:] if log else parts[2:]
        last = split(typed(rest[-1], si)) if by_hand and rest else None
        if last and last[1] and len(ends) == 2 and all((split(e) or ("", "?"))[1] == "" for e in ends):
            ends, rest = [join(e.strip(), last[1]) for e in ends], [*rest[:-1], last[0]]
        return ends, lambda new: ":".join([*(["log"] if log else []), *new, *(r.strip() for r in rest)])
    return t.split(","), lambda new: ", ".join(n.strip() for n in new)
