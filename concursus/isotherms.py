"""Adsorption isotherms, written once for the column models and for fitting measured data.

Every formula takes its functions from ``M`` (the solver's or numpy's), so what is fitted to a set of
measurements is exactly what a column is then run with. ``d`` is a concentration far below any that
matters. It rounds off the formulas at c = 0, where some have an infinite slope, and keeps a small
undershoot below zero ahead of a sharp front away from their poles.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


class NumpyMath:
    """The functions the formulas need, on numpy arrays."""

    @staticmethod
    def call(name, *a):
        return getattr(np, name)(*a)


@dataclass(frozen=True)
class Isotherm:
    name: str
    label: str
    formula: str
    params: tuple                   # names of its settings, in the order the formula takes them
    fn: object                      # fn(size, power, c, *params): see value()
    note: str = ""


def _toth(S, P, M, c, qm, b, m):
    return qm * b * c / M.call("exp", M.call("log", 1.0 + S(b, m)) / m)


FORMS = {i.name: i for i in (
    Isotherm("linear", "Linear", "q = KH c", ("KH",), lambda S, P, M, c, KH: KH * c),
    Isotherm("langmuir", "Langmuir", "q = qm b c / (1 + b c)", ("qm", "b"),
             lambda S, P, M, c, qm, b: qm * b * c / (1.0 + b * S(1.0, 1.0)),
             "one kind of site, no interaction, a finite capacity qm"),
    Isotherm("freundlich", "Freundlich", "q = Kf c^nf", ("Kf", "nf"), lambda S, P, M, c, Kf, nf: Kf * P(1.0, nf),
             "a wide spread of site strengths, no capacity limit"),
    Isotherm("sips", "Sips (Langmuir-Freundlich)", "q = qm (b c)^m / (1 + (b c)^m)", ("qm", "b", "m"),
             lambda S, P, M, c, qm, b, m: qm * P(b, m) / (1.0 + S(b, m)),
             "Freundlich at low concentration with a finite capacity qm"),
    Isotherm("toth", "Toth", "q = qm b c / (1 + (b c)^m)^(1/m)", ("qm", "b", "m"), _toth,
             "linear at low concentration, a finite capacity qm, a spread of site strengths"),
    Isotherm("redlich_peterson", "Redlich-Peterson", "q = qm b c / (1 + (b c)^m)", ("qm", "b", "m"),
             lambda S, P, M, c, qm, b, m: qm * b * c / (1.0 + S(b, m)),
             "linear at low concentration, Freundlich-like above; qm is a capacity only when m = 1. "
             "In the usual symbols K_R = qm b, a_R = b^m and beta = m"),
    Isotherm("dual_langmuir", "Two-site Langmuir", "q = qm b c / (1 + b c) + qm2 b2 c / (1 + b2 c)", ("qm", "b", "qm2", "b2"),
             lambda S, P, M, c, qm, b, qm2, b2: qm * b * c / (1.0 + b * S(1.0, 1.0)) + qm2 * b2 * c / (1.0 + b2 * S(1.0, 1.0)),
             "strong and weak sites, each with its own capacity"),
)}


def value(name, M, c, params, d):
    """Loading in equilibrium with ``c``. ``params`` follow ``FORMS[name].params``."""
    size = M.call("sqrt", c * c + d * d)

    def S(b, m):
        """(b |c|)^m"""
        if isinstance(m, float) and m == 1.0:
            return b * size
        return M.call("exp", m * M.call("log", b * size))

    def P(b, m):
        """(b c)^m for c > 0, continued through zero as an odd function"""
        return c / size * S(b, m)

    return FORMS[name].fn(S, P, M, c, *params)


def loading(name, c, params):
    """The same on plain numbers or arrays, for c >= 0."""
    c = np.asarray(c, float)
    top = float(np.max(c)) if c.size else 1.0
    return value(name, NumpyMath, c, [float(p) for p in params], 1e-14 * (top or 1.0))
