"""Fit adsorption isotherms to measured data and say how far the data can be trusted to choose one.

The data are a table with a header, one row per sample, units in brackets:

    Ce [mg/L], q [mg/g]                      loadings already worked out
    C0 [mg/L], Ce [mg/L], V [mL], m [mg]     a batch test: q follows from the mass balance

For a batch test the residual is taken on Ce, the thing that was measured, by solving the mass balance
C0 V = Ce V + q(Ce) m for each sample. Fitting a computed q against Ce instead would put the same
measurement error on both axes. Every parameter gets a 95 % interval from the profile of the sum of
squares, which stays honest where the usual standard error does not: with data that never bend toward
a plateau the capacity comes out with no upper limit. Isotherms are ranked by AICc, which charges for
every extra parameter.
"""
from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .expr import ExprError, unit_factor
from .isotherms import FORMS, NumpyMath, loading, value

COLUMNS = {"c": "Ce", "ce": "Ce", "cw": "Ce", "q": "q", "qe": "q", "c0": "C0", "ci": "C0", "v": "V", "volume": "V",
           "m": "m", "mass": "m", "sd": "sd", "sigma": "sd"}
MOLAR = {"mol", "mmol", "umol", "nmol", "kmol", "M", "mM", "uM", "nM"}
MASS = {"g", "mg", "ug", "ng", "kg", "lb"}
BOUNDS = {"nf": (0.05, 5.0), "m": (0.05, 1.0)}          # the rest: any positive number
SIPS_M = (0.05, 5.0)
AS_GOOD, POSSIBLE = 2.0, 7.0                            # AICc above the best: Burnham and Anderson (2002)
NARROW = 3.0                                            # a smaller span of Ce than this gets a warning in words


# ---------------------------------------------------------------- data
@dataclass
class Data:
    Ce: np.ndarray
    q: np.ndarray
    C0: np.ndarray = None
    dose: np.ndarray = None             # adsorbent per volume of liquid, in units that give q in q's units
    sd: np.ndarray = None
    c_unit: str = ""
    q_unit: str = ""
    skipped: list = field(default_factory=list)

    @property
    def batch(self):
        return self.C0 is not None

    def __len__(self):
        return len(self.Ce)


def _basis(unit):
    """'mol', 'g' or None for what a unit counts, taken from its first part (mg/L, mmol/g)."""
    words = re.findall(r"[A-Za-z]+", unit.split("/")[0])
    return "mol" if set(words) & MOLAR else "g" if set(words) & MASS else None


def read(path, only=None):
    """``only``: {column: text} keeps the rows with that text, for a file that holds several solutes."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(line for line in f if line.strip() and not line.lstrip().startswith("#"))]
    if len(rows) < 2:
        raise ExprError(f"{path} needs a header line and at least one row")
    heads = [h.strip() for h in rows[0]]
    names, units = [], []
    for h in heads:
        hit = re.fullmatch(r"([^\[\(]+?)\s*(?:[\[\(]([^\]\)]*)[\]\)])?", h)
        name = hit.group(1).strip() if hit else h
        names.append(COLUMNS.get(name.lower(), name))
        units.append((hit.group(2) or "").strip() if hit else "")
    for k in only or {}:
        if k not in names:
            raise ExprError(f"there is no column '{k}' in {path} ({', '.join(names)})")
    body = [r for r in rows[1:] if all(r[names.index(k)].strip() == v for k, v in (only or {}).items())]
    if not body:
        raise ExprError(f"no row of {path} fits " + ", ".join(f"{k} = {v}" for k, v in (only or {}).items()))
    twice = {n for n in names if names.count(n) > 1 and n in COLUMNS.values()}
    if twice:
        raise ExprError(f"{path} has more than one column for {', '.join(sorted(twice))}")
    if "Ce" not in names or not ("q" in names or {"C0", "V", "m"} <= set(names)):
        raise ExprError("the table needs the columns Ce and q, or C0, Ce, V and m, with units in brackets "
                        "such as Ce [mg/L]")
    need = [n for n in (("C0", "Ce", "V", "m") if {"C0", "V", "m"} <= set(names) else ("Ce", "q")) if n in names]
    if "sd" in names:
        need.append("sd")
    cols, skipped = {n: [] for n in need}, []
    for k, r in enumerate(body, 1):
        try:
            vals = [float(r[names.index(n)]) for n in need]
            if not all(math.isfinite(v) for v in vals):
                raise ValueError
        except (ValueError, IndexError):
            skipped.append(f"row {k}: not a number in every column that is needed (a non-detect or a gap)")
            continue
        for n, v in zip(need, vals):
            cols[n].append(v)
    unit = {n: units[names.index(n)] for n in need}
    a = {n: np.array(v, float) for n, v in cols.items()}
    return _data(a, unit, skipped)


def _data(a, unit, skipped):
    if "q" in a:
        return Data(a["Ce"], a["q"], sd=a.get("sd"), c_unit=unit["Ce"], q_unit=unit["q"], skipped=skipped)
    C0 = a["C0"]
    if unit["C0"] != unit["Ce"]:
        C0 = C0 * _factor(unit["C0"]) / _factor(unit["Ce"])
    if np.any(a["V"] <= 0) or np.any(a["m"] <= 0):
        raise ExprError("every volume and every mass must be above zero (leave blanks without adsorbent out)")
    top = re.split(r"\s*/", unit["Ce"])[0] if "/" in unit["Ce"] else ""
    if top and unit["V"] and unit["m"]:                 # mg/L with mL and mg gives q in mg/g
        q_unit = f"{top}/g"
        dose = (a["m"] * _factor(unit["m"])) / (a["V"] * _factor(unit["V"]))        # kg/m3
        dose = dose * _factor(q_unit) / _factor(unit["Ce"])
    else:
        if any(unit[n] for n in ("Ce", "V", "m")):
            raise ExprError("give units for all of C0, Ce, V and m, with Ce as an amount per volume such as [mg/L], or for none")
        q_unit, dose = "", a["m"] / a["V"]
    return Data(a["Ce"], (C0 - a["Ce"]) / dose, C0, dose, a.get("sd"), unit["Ce"], q_unit, skipped)


def _factor(unit):
    return unit_factor(unit) if unit else 1.0


def to_model(data, molar_mass=None):
    """Factors (fc, fq, amount) that turn the data's units into the model's: amount per m3 and per kg, with
    amount in mol, or in g when the data are masses and no molar mass (g/mol) is given."""
    if not data.c_unit or not data.q_unit:
        return None
    bc, bq = _basis(data.c_unit), _basis(data.q_unit)
    if bc is None or bq is None:
        return None
    if bc != bq and not molar_mass:
        raise ExprError("one column counts mass and the other moles: give the molar mass (--molar-mass, in g/mol)")
    amount = "mol" if molar_mass or bc == "mol" else "g"

    def f(unit, basis):
        if basis == "mol":
            return unit_factor(unit)
        return unit_factor(unit) * 1e3 / (molar_mass or 1.0)        # kg to g, and to mol
    return f(data.c_unit, bc), f(data.q_unit, bq), amount


def model_values(name, p, fc, fq):
    """The parameters in the model's units."""
    out = {}
    for k, v in p.items():
        if k in ("qm", "qm2"):
            v = v * fq
        elif k in ("b", "b2"):
            v = v / fc
        elif k == "KH":
            v = v * fq / fc
        elif k == "Kf":
            v = v * fq / fc ** p["nf"]
        out[k] = v
    return out


# ---------------------------------------------------------------- one isotherm
@dataclass
class Fit:
    name: str
    params: dict
    interval: dict                      # name -> (low, high), None where the data set no limit
    error: dict                         # standard errors from the curvature, for comparison with other programs
    rss: float
    n: int
    aicc: float = math.nan
    delta: float = math.nan
    weight: float = 0.0
    notes: list = field(default_factory=list)

    @property
    def scatter(self):
        """Standard deviation of the residuals: a fraction for relative errors, else in the data's units."""
        return math.sqrt(self.rss / (self.n - len(self.params)))

    def __call__(self, c):
        return loading(self.name, c, list(self.params.values()))


def predict_ce(name, p, data):
    """Concentration left in each jar: the root of C + dose q(C) = C0. The left side grows with C, so
    a bracketed Newton iteration always finds it."""
    lo, hi = np.zeros(len(data)), np.maximum(data.C0, 0.0)
    c = np.clip(data.Ce, 1e-12 * np.max(hi), hi)
    d = 1e-14 * float(np.max(hi))
    f = lambda x: x + data.dose * value(name, NumpyMath, x, list(p), d) - data.C0
    for _ in range(200):
        r = f(c)
        lo, hi = np.where(r < 0, c, lo), np.where(r < 0, hi, c)
        h = 1e-6 * np.maximum(c, d)
        new = c - r * h / (f(c + h) - r)
        new = np.where((new > lo) & (new < hi) & np.isfinite(new), new, 0.5 * (lo + hi))
        if np.all(np.abs(new - c) <= 1e-13 * np.maximum(new, d)):
            return new
        c = new
    return c


def _residuals(name, data, errors):
    y = data.Ce if data.batch else data.q

    def f(logp):
        p = np.exp(logp)
        with np.errstate(all="ignore"):
            yp = predict_ce(name, p, data) if data.batch else loading(name, data.Ce, p)
            if errors == "relative":
                r = np.log(np.maximum(yp, 1e-300) / y)
            else:
                r = (yp - y) / (data.sd if errors == "given" else 1.0)
        return np.where(np.isfinite(r), r, 1e10)

    def jac(logp):
        """Slopes of the residuals. In a jar C + dose q(C) = C0 is differentiated, so it is solved only once."""
        p, h = np.exp(logp), 1e-6
        with np.errstate(all="ignore"):
            c = predict_ce(name, p, data) if data.batch else data.Ce
            up = np.eye(len(p)) * h
            dq = np.array([loading(name, c, np.exp(logp + e)) - loading(name, c, np.exp(logp - e)) for e in up]) / (2 * h)
            yp = c if data.batch else loading(name, c, p)
            if data.batch:
                slope = (loading(name, c * (1 + h), p) - loading(name, c * (1 - h), p)) / (2 * h * c)
                dq = -data.dose * dq / (1 + data.dose * slope)
            out = dq / yp if errors == "relative" else dq / (data.sd if errors == "given" else 1.0)
        return np.where(np.isfinite(out), out, 0.0).T
    return f, jac


def _bounds(name, params):
    lo, hi = [], []
    for k in params:
        a, b = (SIPS_M if (name, k) == ("sips", "m") else BOUNDS.get(k, (0.0, math.inf)))
        lo.append(math.log(a) if a > 0 else -200.0)
        hi.append(math.log(b) if math.isfinite(b) else 200.0)
    return np.array(lo), np.array(hi)


def _starts(name, data):
    ok = (data.Ce > 0) & (data.q > 0)
    if not ok.any():
        raise ExprError("no sample took anything up, so there is nothing to fit")
    c, q = data.Ce[ok], data.q[ok]
    top, slope = float(q.max()), float(np.median(q / c))
    if name == "linear":
        return [[slope]]
    if name == "freundlich":
        out = []
        for n in (0.3, 0.6, 1.0):
            out.append([float(np.median(q / c ** n)), n])
        if len(np.unique(c)) > 1:
            n, k = np.polyfit(np.log(c), np.log(q), 1)
            out.append([math.exp(k), min(max(n, 0.06), 4.9)])
        return out
    bs = [1 / x for x in np.geomspace(c.min() / 3, c.max() * 30, 5)]
    sized = [(float(np.median(q * (1 + b * c) / (b * c))), b) for b in bs]
    if name == "langmuir":
        return [list(s) for s in sized]
    if name == "dual_langmuir":
        return [[top * f, b1, top, b2] for f in (0.1, 0.5) for b1 in bs[:3] for b2 in bs[1:] if b1 > b2]
    return [[qm, b, m] for qm, b in sized for m in (0.4, 0.8)]


def fit_one(name, data, errors, level=0.95, intervals=True):
    """Least squares in the logarithms of the parameters, from several starting points."""
    from scipy.optimize import least_squares
    from scipy.stats import f as fdist
    keys = list(FORMS[name].params)
    res, jac = _residuals(name, data, errors)
    lo, hi = _bounds(name, keys)
    n, k = len(data), len(keys)
    if n <= k:
        raise ExprError(f"{FORMS[name].label} has {k} parameters, so it needs more than {k} samples")

    def solve(x0, fixed=None):
        """Minimum over all parameters, or over the others with parameter ``fixed`` held at x0."""
        x0 = np.clip(np.asarray(x0, float), lo + 1e-9, hi - 1e-9)
        free = [i for i in range(k) if i != fixed]
        if not free:
            return x0, float(np.sum(res(x0) ** 2))

        def g(z):
            x = x0.copy()
            x[free] = z
            return res(x)
        def dg(z):
            x = x0.copy()
            x[free] = z
            return jac(x)[:, free]
        s = least_squares(g, x0[free], dg, bounds=(lo[free], hi[free]), xtol=1e-12, ftol=1e-12, gtol=1e-12, max_nfev=400,
                          x_scale=1.0)
        x = x0.copy()
        x[free] = s.x
        return x, float(2 * s.cost)

    tries = [solve(np.log(p)) for p in _starts(name, data)]
    x, rss = min(tries, key=lambda t: t[1])
    if name == "dual_langmuir" and x[3] > x[1]:         # the strong site comes first
        x = x[[2, 3, 0, 1]]
    p = np.exp(x)
    J = jac(x) / p
    try:
        cov = np.linalg.inv(J.T @ J) * rss / (n - k)
        se = np.sqrt(np.maximum(np.diag(cov), 0.0))
    except np.linalg.LinAlgError:
        se = np.full(k, math.inf)
    # a perfect fit has no scatter to profile against
    floor = 1e-20 * n * (1.0 if errors == "relative" else float(np.max(np.abs(data.Ce if data.batch else data.q))) ** 2)
    limit = max(rss, floor) * (1 + fdist.ppf(level, 1, n - k) / (n - k))
    interval = {}
    for i, key in enumerate(keys if intervals else ()):
        interval[key] = tuple(_edge(solve, x, i, sign, se[i] / p[i], limit, lo[i], hi[i]) for sign in (-1, 1))
    fit = Fit(name, dict(zip(keys, map(float, p))), interval, dict(zip(keys, map(float, se))), rss, n)
    for key, a, b, v in zip(keys, lo, hi, x):
        if key in ("m", "nf") and min(v - a, b - v) < 1e-4:
            fit.notes.append(f"{key} ended at the edge of what is allowed ({math.exp(v):.3g})"
                             + (", where this is the Langmuir isotherm" if key == "m" and v > -1e-3 and b < 1e-9 else ""))
    if any(key in interval and not interval[key][0] and interval[key][1] is None for key in ("qm", "b", "b2")):
        fit.notes.append("these data do not fix qm and b separately, so read only the curve, not the numbers")
    if n > k + 2:
        kk = k + 1                                      # the scatter is estimated as well
        fit.aicc = n * math.log(max(rss, floor) / n) + 2 * kk + 2 * kk * (kk + 1) / (n - kk - 1)
    else:
        fit.notes.append("too few samples to rank it")
    return fit


def _edge(solve, x, i, sign, step, limit, lo, hi):
    """Where the best achievable sum of squares crosses ``limit`` as parameter i moves away from the optimum.
    None when it never does within a factor of a million."""
    from scipy.optimize import brentq
    reach = math.log(1e6)
    end = min(hi - x[i], reach) if sign > 0 else min(x[i] - lo, reach)
    step = min(max(step if math.isfinite(step) else 1.0, 1e-8), 1.0)
    warm, last, at = x.copy(), 0.0, step

    def excess(dist, start):
        y = start.copy()
        y[i] = x[i] + sign * dist
        z, r = solve(y, fixed=i)
        return z, r - limit

    while True:
        at = min(at, end)
        z, e = excess(at, warm)
        if e > 0:
            break
        warm, last = z, at
        if at >= end:                                   # ran into a bound, or no limit at all
            return None if end == reach else math.exp(x[i] + sign * end)
        at *= 1.6
    dist = brentq(lambda s: excess(s, warm)[1], last, at, xtol=1e-6, rtol=1e-6) if at > last else at
    return math.exp(x[i] + sign * dist)


# ---------------------------------------------------------------- all of them
@dataclass
class Report:
    data: Data
    errors: str
    fits: list                          # best first
    failed: dict
    lack_of_fit: float = None           # p-value of the best one against repeated samples
    spread: dict = field(default_factory=dict)
    other_best: str = ""                # the best one if the errors were taken the other way

    @property
    def best(self):
        return self.fits[0]

    @property
    def as_good(self):
        return [f for f in self.fits if f.delta <= AS_GOOD]

    @property
    def unsettled(self):
        """Ranked forms that follow the samples as well as the best one does and stand far below it only
        because they have more parameters than so few samples can fix. That is no evidence against them."""
        from scipy.stats import f as fdist
        best = self.best
        free = len(self.data) - len(best.params)
        limit = best.rss * (1 + fdist.ppf(0.95, 1, free) / free) if free > 0 else math.inf
        return [f for f in self.fits if f.delta > POSSIBLE and f.rss <= limit]

    @property
    def possible(self):
        return [f for f in self.fits if f.delta <= POSSIBLE] + self.unsettled


def fit(data, forms=None, errors=None, intervals=True):
    """Fit every form and rank them. ``errors``: 'relative' (the same percentage everywhere, the default when
    no sd column is given), 'absolute' (the same size everywhere) or 'given' (the sd column)."""
    forms = list(forms or FORMS)
    unknown = [f for f in forms if f not in FORMS]
    if unknown:
        raise ExprError(f"unknown isotherm {', '.join(unknown)} (use {', '.join(FORMS)})")
    errors = errors or ("given" if data.sd is not None else "relative")
    if errors not in ("relative", "absolute", "given"):
        raise ExprError("errors must be relative, absolute or given")
    if errors == "given" and (data.sd is None or np.any(data.sd <= 0)):
        raise ExprError("errors 'given' needs a column sd with a value above zero in every row")
    y, what = (data.Ce, "Ce") if data.batch else (data.q, "q")
    if np.any(data.Ce < 0) or (data.batch and np.any(data.C0 <= 0)):
        raise ExprError("concentrations cannot be below zero")
    if errors == "relative" and np.any(y <= 0):
        raise ExprError(f"a relative error needs every {what} above zero. Leave non-detects out, or use --errors absolute")
    if len(data) < 3:
        raise ExprError("at least three samples are needed")
    fits, failed = [], {}
    for name in forms:
        try:
            fits.append(fit_one(name, data, errors, intervals=intervals))
        except ExprError as exc:
            failed[name] = str(exc)
    if not fits:
        raise ExprError("; ".join(failed.values()))
    ranked = sorted((f for f in fits if math.isfinite(f.aicc)), key=lambda f: f.aicc)
    if ranked:
        for f in ranked:
            f.delta = f.aicc - ranked[0].aicc
        total = sum(math.exp(-f.delta / 2) for f in ranked)
        for f in ranked:
            f.weight = math.exp(-f.delta / 2) / total
    rest = sorted((f for f in fits if not math.isfinite(f.aicc)), key=lambda f: f.rss)
    rep = Report(data, errors, ranked + rest, failed)
    if ranked:
        rep.lack_of_fit = _lack_of_fit(rep.best, data, errors)
        rep.spread = _spread(rep)
        if intervals and errors != "given" and np.all(y > 0):
            other = fit(data, forms, "absolute" if errors == "relative" else "relative", intervals=False)
            rep.other_best = other.best.name if other.best.weight else ""
    return rep


def _lack_of_fit(best, data, errors):
    """Compares the misfit with the scatter between repeated samples (the same C, or the same C0 and dose)."""
    from scipy.stats import f as fdist
    y = data.Ce if data.batch else data.q
    z = np.log(y) if errors == "relative" else y / (data.sd if errors == "given" else 1.0)
    keys = list(zip(data.C0, data.dose)) if data.batch else list(data.Ce)
    groups = {}
    for key, v in zip(keys, z):
        groups.setdefault(key, []).append(v)
    if errors == "given" and np.ptp(data.sd) > 0:
        return None
    pure = sum(float(np.sum((np.array(v) - np.mean(v)) ** 2)) for v in groups.values())
    df_pure, df_fit = len(data) - len(groups), len(groups) - len(best.params)
    if df_pure < 2 or df_fit < 1 or pure <= 0:
        return None
    F = max(best.rss - pure, 0.0) / df_fit / (pure / df_pure)
    return float(fdist.sf(F, df_fit, df_pure))


def _spread(rep):
    """How far the isotherms that are still possible differ: inside the data, and a factor of ten beyond."""
    c = rep.data.Ce[rep.data.Ce > 0]
    if len(rep.possible) < 2 or not len(c):
        return {}

    def ratio(x):
        q = np.array([f(x) for f in rep.possible])
        return q.max(axis=0) / q.min(axis=0) - 1
    a, b = float(c.min()), float(c.max())
    return {"inside": float(np.max(ratio(np.geomspace(a, b, 60)))), "low": float(ratio(np.array([a / 10]))[0]),
            "high": float(ratio(np.array([b * 10]))[0]), "range": (a, b)}


# ---------------------------------------------------------------- words, tables and pictures
def _apart(x):
    """A largest relative difference in words."""
    return f"{100 * x:.0f} %" if x < 1 else f"a factor of {1 + x:.2g}" if x < 1e3 else "more than a factor of 1000"


def _num(v):
    return "0" if v is None else f"{v:.4g}"             # no lower limit: any value down to zero will do


def param_units(name, data):
    c, q = data.c_unit, data.q_unit
    if not c or not q:
        return {k: "" for k in FORMS[name].params}
    inv = {"b": f"1/({c})", "b2": f"1/({c})", "qm": q, "qm2": q, "KH": f"({q})/({c})", "Kf": f"({q})/({c})^nf"}
    return {k: inv.get(k, "") for k in FORMS[name].params}


def verdict(rep):
    """What the data can and cannot say, in plain sentences."""
    out, label = [], lambda f: FORMS[f.name].label
    if not rep.best.weight:
        return ["There are too few samples to compare isotherms. Each fit stands on its own."]
    good, maybe, unsettled = rep.as_good, [f for f in rep.fits if AS_GOOD < f.delta <= POSSIBLE], rep.unsettled
    if len(good) == 1:
        out.append(f"{label(good[0])} describes these data best"
                   + (" for the number of constants it has." if unsettled else "." if maybe else
                      ", and none of the others comes close."))
    else:
        out.append(f"The data cannot tell these apart: {', '.join(label(f) for f in good)}. "
                   f"{label(good[0])} is first by a margin that means nothing.")
    if maybe:
        out.append(f"Weaker but not ruled out: {', '.join(label(f) for f in maybe)}.")
    if unsettled:
        out.append(f"Not ruled out either: {', '.join(label(f) for f in unsettled)}. They follow the samples as well as the "
                   f"first one does, and rank lower only because {len(rep.data)} samples cannot settle their constants.")
    c = rep.data.Ce[rep.data.Ce > 0]
    if len(rep.possible) > 1 and len(c) and c.max() < NARROW * c.min():
        out.append(f"The concentrations in equilibrium span only a factor of {c.max() / c.min():.2g}. That gives the loading at "
                   "this one concentration and says next to nothing about the shape of the isotherm: for that, use jars "
                   "with other starting concentrations or doses.")
    if rep.spread:
        s = rep.spread
        out.append(f"Between {s['range'][0]:.3g} and {s['range'][1]:.3g}{' ' * bool(rep.data.c_unit)}{rep.data.c_unit} the isotherms still possible differ by at "
                   f"most {_apart(s['inside'])}. Ten times below that they differ by {_apart(s['low'])}, ten times above "
                   f"by {_apart(s['high'])}"
                   + (", so a sample there would help to choose." if max(s["low"], s["high"]) > 0.2 else "."))
    for f in good:
        top = float(np.max(rep.data.q))
        if "qm" in f.params and f.interval["qm"][1] is None and f.name != "redlich_peterson":
            out.append(f"{label(f)}: these data set no upper limit on the capacity qm. The highest loading measured is "
                       f"{top:.3g} {rep.data.q_unit}.".replace(" .", "."))
        elif f.name in ("langmuir", "sips", "toth") and f.params["qm"] > 2 * top:
            out.append(f"{label(f)}: the capacity is an extrapolation. The highest loading measured is "
                       f"{100 * top / f.params['qm']:.0f} % of it.")
    if rep.errors == "relative" and rep.best.scatter > 0.4:
        out.append(f"No isotherm here follows these data: the best one still misses by {100 * rep.best.scatter:.0f} %. Check that "
                   "the table holds one adsorbent at one temperature (`--only COL=TEXT` picks rows), and the units.")
    if rep.lack_of_fit is not None and rep.lack_of_fit < 0.05:
        out.append(f"Even the best one misses by more than the repeated samples scatter (p = {rep.lack_of_fit:.2g}), so none "
                   "of these may be the right description.")
    if rep.other_best and rep.other_best != rep.best.name:
        now, other = rep.errors, "absolute" if rep.errors == "relative" else "relative"
        out.append(f"The choice leans on the assumption about the errors: with {other} instead of {now} errors "
                   f"{FORMS[rep.other_best].label} comes first.")
    return out


def as_dict(rep, molar_mass=None):
    conv = to_model(rep.data, molar_mass)
    fits = []
    for f in rep.fits:
        d = {"isotherm": f.name, "label": FORMS[f.name].label, "formula": FORMS[f.name].formula, "parameters": {
            k: {"value": v, "low95": f.interval[k][0], "high95": f.interval[k][1],
                "standard_error": f.error[k] if math.isfinite(f.error[k]) else None, "unit": param_units(f.name, rep.data)[k]}
            for k, v in f.params.items()}, "rss": f.rss, "scatter": f.scatter,
            "AICc": f.aicc if math.isfinite(f.aicc) else None,
            "delta_AICc": f.delta if math.isfinite(f.delta) else None, "weight": f.weight, "notes": f.notes}
        if conv:
            d["model"] = {"isotherm": f.name, **model_values(f.name, f.params, conv[0], conv[1])}
        fits.append(d)
    return {"samples": len(rep.data), "residual_on": "Ce" if rep.data.batch else "q", "errors": rep.errors,
            "fits": fits, "not_fitted": rep.failed, "as_good_as_the_best": [f.name for f in rep.as_good],
            "still_possible": [f.name for f in rep.possible], "lack_of_fit_p": rep.lack_of_fit, "spread": rep.spread,
            "verdict": verdict(rep), "skipped": rep.data.skipped,
            **({"model_units": {"amount": conv[2], "c": f"{conv[2]}/m3", "q": f"{conv[2]}/kg"}} if conv else {})}


def as_text(rep):
    d, out = rep.data, []
    what = {"relative": "the same percentage error on every sample", "absolute": "the same absolute error on every sample",
            "given": "the errors of the sd column"}[rep.errors]
    out.append(f"{len(d)} samples, fitted on {'Ce through the mass balance of each jar' if d.batch else 'q'}, with {what}.")
    out += [f"Left out, {s}" for s in d.skipped] + [""]
    out.append(f"{'isotherm':26}{'AICc above best':>16}{'weight':>9}{'scatter':>10}   parameters with 95 % intervals")
    for f in rep.fits:
        u = param_units(f.name, d)
        sc = f"{100 * f.scatter:.1f} %" if rep.errors == "relative" else f"{f.scatter:.3g}"
        first = f"{FORMS[f.name].label:26}{f.delta:16.1f}{f.weight:9.2f}{sc:>10}   " if f.weight or math.isfinite(f.delta) else \
            f"{FORMS[f.name].label:26}{'not ranked':>16}{'':9}{sc:>10}   "
        for i, (k, v) in enumerate(f.params.items()):
            lo, hi = f.interval[k]
            out.append((first if i == 0 else " " * 64) + f"{k} = {_num(v)} ({_num(lo)} to "
                       + ("no limit" if hi is None else _num(hi)) + f") {u[k]}".rstrip())
        out += [" " * 64 + s for s in f.notes]
    out += [f"{FORMS[k].label}: {v}" for k, v in rep.failed.items()] + [""]
    return "\n".join(out + verdict(rep))


def plot(rep, path):
    """Data with the fitted curves: linear axes, and logarithmic ones where the low end can be seen."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d = rep.data
    show = rep.possible or rep.fits[:3]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.3), constrained_layout=True)
    pos = d.Ce[d.Ce > 0]
    for ax, log in zip(axes, (False, True)):
        c = np.geomspace(pos.min() / 3, pos.max() * 3, 300) if log else np.linspace(0, pos.max() * 1.05, 300)
        for f, style in zip(show, ("-", "--", "-.", ":", (0, (5, 1)), (0, (3, 1, 1, 1)), (0, (1, 3)))):
            ax.plot(c, f(c), ls=style, lw=1.6, label=f"{FORMS[f.name].label} (+{f.delta:.1f})" if f.weight else FORMS[f.name].label)
        ax.plot(d.Ce, d.q, "o", ms=5, mfc="white", mec="black", mew=1.2, label="measured", zorder=5)
        if log:
            ax.set_xscale("log")
            ax.set_yscale("log")
        else:
            ax.set_ylim(bottom=0)
            ax.set_xlim(left=0)
        ax.set_xlabel("concentration in equilibrium" + (f" ({d.c_unit})" if d.c_unit else ""))
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("loading" + (f" ({d.q_unit})" if d.q_unit else ""))
    axes[0].legend(frameon=False, fontsize=8, title="AICc above the best" if show[0].weight else None, title_fontsize=8)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return Path(path)


def write_table(rep, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["isotherm", "parameter", "value", "low95", "high95", "standard_error", "unit", "delta_AICc", "weight"])
        for r in rep.fits:
            for k, v in r.params.items():
                lo, hi = r.interval[k]
                w.writerow([r.name, k, v, "" if lo is None else lo, "" if hi is None else hi, r.error[k],
                            param_units(r.name, rep.data)[k], r.delta, r.weight])
    return Path(path)
