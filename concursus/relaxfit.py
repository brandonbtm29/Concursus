"""Turn relaxation or DMA measurements into the constants of a viscoelastic solid.

The data are a table with a header, one row per reading, units in brackets:

    t [s], E [MPa]                              stress relaxation
    f [Hz], E' [MPa], E'' [MPa]                 DMA: storage and loss modulus (or omega [rad/s])
    ... , T [degC]                              either of them at several temperatures

G in place of E means shear. The model is a sum of exponentials, E(t) = E0 (1 - sum e_k + sum e_k exp(-t/tau_k)).
The relaxation times are spread evenly over the decades that were measured and the shares follow from linear
least squares with no share below zero (NNLS), so the same data always give the same answer. Errors are
relative, because a polymer's modulus runs through several powers of ten.

With several temperatures the curves are first slid along the time axis until they fall on one another
(time-temperature superposition). The slides are the shift factors aT, which are then described by the WLF
or the Arrhenius form, or by straight lines between the measured temperatures when neither follows them.
"""
from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .expr import ExprError, numeric, unit_factor

R_GAS = 8.31446261815324
DENSITIES = (0.5, 1.0, 1.5, 2.0)        # relaxation times per decade that are tried, fewest first
GOOD = 0.01                             # a misfit this small needs no more terms
POOR = 0.05                             # a misfit this large is said in words
SAME_T = 1.0                            # K: readings closer than this belong to one temperature
FOLLOWS = 0.15                          # decades: a shift law this close to the measured shifts is good enough
LN10 = math.log(10.0)


# ---------------------------------------------------------------- data
@dataclass
class Data:
    kind: str                           # "time" or "frequency"
    modulus: str                        # "E" or "G"
    x: np.ndarray                       # s, or rad/s
    y: np.ndarray                       # Pa, one column (relaxation) or two (storage, loss)
    T: np.ndarray = None                # K
    skipped: list = field(default_factory=list)

    def __len__(self):
        return len(self.x)

    @property
    def log_time(self):
        """log10 of the time each reading speaks for: t, or 1/omega."""
        return np.log10(self.x) * (1.0 if self.kind == "time" else -1.0)

    def sets(self):
        """Rows of each temperature, coldest first: [(mean temperature, rows)]."""
        if self.T is None:
            return [(None, np.arange(len(self)))]
        order = np.argsort(self.T, kind="stable")
        cuts = np.flatnonzero(np.diff(self.T[order]) > SAME_T) + 1
        return [(float(self.T[rows].mean()), rows) for rows in np.split(order, cuts)]


def _column(name):
    """What a column holds: t, f, w, T, E, E', E'', G, G', G'' or None. Only t and T depend on the case."""
    if name in ("T", "t"):
        return name
    s = name.lower().replace("\u2032\u2032", "''").replace("\u2033", "''").replace("\u2032", "'").replace('"', "''")
    s = re.sub(r"[\s_-]+", " ", s).strip()
    plain = {"time": "t", "temp": "T", "temperature": "T", "f": "f", "freq": "f", "frequency": "f", "w": "w", "omega": "w"}
    if s in plain:
        return plain[s]
    if s in ("storage", "storage modulus", "loss", "loss modulus"):
        return "E'" if s.startswith("storage") else "E''"
    hit = re.fullmatch(r"([eg])( ?t| ?\(t\)| relax| relaxation)?", s)
    if hit:
        return hit.group(1).upper()
    hit = re.fullmatch(r"([eg]) ?('{1,2}| ?stor| ?storage| ?loss)", s)
    if hit:
        return hit.group(1).upper() + ("''" if hit.group(2).strip() in ("''", "loss") else "'")
    return None


def read(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(line for line in f if line.strip() and not line.lstrip().startswith("#"))]
    if len(rows) < 2:
        raise ExprError(f"{path} needs a header line and at least one row")
    at, units = {}, {}
    for i, h in enumerate(rows[0]):
        hit = re.fullmatch(r"([^\[]+?)\s*(?:\[([^\]]*)\])?", h.strip())
        what = _column(hit.group(1).strip()) if hit else None
        if what is None:
            continue
        if what in at:
            raise ExprError(f"{path} has more than one column for {what}")
        at[what], units[what] = i, (hit.group(2) or "").strip()
    M = "G" if any(k.startswith("G") for k in at) else "E"
    if "t" in at and M in at:
        kind, need = "time", ["t", M]
    elif ("f" in at or "w" in at) and {M + "'", M + "''"} <= set(at):
        kind, need = "frequency", ["w" if "w" in at else "f", M + "'", M + "''"]
    else:
        raise ExprError("the table needs the columns t and E, or f, E' and E'', with units in brackets such as t [s], "
                        "E [MPa], f [Hz]. G in place of E means shear, omega [rad/s] can stand in for f, and T [degC] is "
                        f"for several temperatures. It has: {', '.join(h.strip() for h in rows[0])}")
    if "T" in at:
        need.append("T")
    left_out = [k for k in need if not units[k]]
    if left_out:
        raise ExprError(f"the column {left_out[0]} needs its unit in brackets, such as "
                        + {"t": "t [s]", "f": "f [Hz]", "w": "omega [rad/s]", "T": "T [degC]"}.get(left_out[0], f"{left_out[0]} [MPa]"))
    keep, skipped = [], []
    for k, r in enumerate(rows[1:], 1):
        try:
            v = [float(r[at[n]]) for n in need]
            if not all(map(math.isfinite, v)) or any(x <= 0 for n, x in zip(need, v) if n != "T"):
                raise ValueError
            keep.append(v)
        except (ValueError, IndexError):
            skipped.append(f"row {k}: every value has to be a number, and time, frequency and modulus above zero")
    if len(keep) < 4:
        raise ExprError(f"{path} has {len(keep)} usable rows, and at least 4 are needed")
    a = {n: _si(n, np.array(c), units[n]) for n, c in zip(need, zip(*keep))}
    return Data(kind, M, a[need[0]] * (2 * math.pi if need[0] == "f" else 1.0),
                np.array([a[n] for n in need[1:] if n != "T"]).T, a.get("T"), skipped)


def _si(name, v, unit):
    if name == "T":
        if unit in ("degC", "C", "\u00b0C"):
            return v + 273.15
        if unit in ("degF", "F", "\u00b0F"):
            return (v + 459.67) * 5.0 / 9.0
        return v * unit_factor(unit)
    return v * unit_factor("1/s" if unit.replace(" ", "") == "rad/s" else unit)


# ---------------------------------------------------------------- a sum of exponentials
@dataclass
class Prony:
    """M(t) = M0 (1 - sum shares + sum shares exp(-t/times))"""
    M0: float
    shares: np.ndarray
    times: np.ndarray

    @property
    def rest(self):
        """The part of the stiffness that never relaxes."""
        return max(1.0 - float(self.shares.sum()), 0.0)

    def relaxation(self, t):
        return self.M0 * (self.rest + np.exp(-np.asarray(t, float)[..., None] / self.times) @ self.shares)

    def dynamic(self, w):
        """(storage, loss) at the angular frequency w."""
        z = np.asarray(w, float)[..., None] * self.times
        return self.M0 * (self.rest + (z * z / (1 + z * z)) @ self.shares), self.M0 * ((z / (1 + z * z)) @ self.shares)

    def at(self, kind, x):
        return self.relaxation(x)[..., None] if kind == "time" else np.stack(self.dynamic(x), -1)


def _matrix(kind, x, times):
    """Response of a constant and of one exponential per time, one block of rows per measured column."""
    z = x[:, None] / times if kind == "time" else x[:, None] * times
    if kind == "time":
        return [np.c_[np.ones(len(x)), np.exp(-z)]]
    return [np.c_[np.ones(len(x)), z * z / (1 + z * z)], np.c_[np.zeros(len(x)), z / (1 + z * z)]]


def _solve(kind, x, y, times, use):
    """Shares for given times by relative least squares: (constant and moduli, relative errors per column)."""
    from scipy.optimize import nnls
    blocks = [b / y[:, [j]] for j, b in enumerate(_matrix(kind, x, times))]
    rows = np.concatenate([blocks[j] for j in use])
    c, _ = nnls(rows, np.ones(len(rows)), maxiter=50 * rows.shape[1])
    return c, np.array([b @ c - 1.0 for b in blocks]).T


def _grid(log_time, per_decade):
    lo, hi = float(log_time.min()), float(log_time.max())
    n = max(int(round((hi - lo) * per_decade)) + 1, 1)
    return np.logspace(lo, hi, n) if n > 1 else np.array([10 ** (0.5 * (lo + hi))])


def _rms(e):
    return np.sqrt(np.mean(np.square(e), axis=0))


def prony(kind, x, y, terms=None, use=None):
    """The fewest exponentials that follow the data about as well as many do, and the relative errors."""
    use = list(range(y.shape[1])) if use is None else use
    log_time = np.log10(x) * (1.0 if kind == "time" else -1.0)
    if terms:
        grids = [np.logspace(log_time.min(), log_time.max(), terms) if terms > 1 else _grid(log_time, 0)]
    else:
        grids = [_grid(log_time, d) for d in DENSITIES]
    tries = [(t, *_solve(kind, x, y, t, use)) for t in grids]
    worst = [float(np.sqrt(np.mean(e[:, use] ** 2))) for _, _, e in tries]
    times, c, err = tries[next(i for i, w in enumerate(worst) if w <= max(GOOD, 1.1 * min(worst)))]
    M0 = float(c.sum())
    if M0 <= 0:
        raise ExprError("no sum of exponentials follows these data")
    keep = c[1:] > 1e-7 * M0
    return Prony(M0, c[1:][keep] / M0, times[keep]), err


def to_shear(p, nu):
    """The shear relaxation that belongs to a tensile one when the bulk modulus stays constant.

    In the Laplace domain G = 3 K E / (9 K - E), with E(s) = E0 (rest + sum e_k s/(s + 1/tau_k)). E(s) rises from
    minus to plus infinity between two neighbouring poles, so 9 K - E has exactly one zero in each gap, and
    the shear relaxation has as many exponentials as the tensile one, with times a little longer."""
    from scipy.optimize import brentq
    if not -1.0 < nu <= 0.5:
        raise ExprError("Poisson's ratio has to be between -1 and 0.5")
    if nu == 0.5 or not len(p.times):
        return Prony(p.M0 / (2 * (1 + nu)), p.shares.copy(), p.times.copy())
    nine_K = 3.0 / (1 - 2 * nu)                         # in units of E0
    order = np.argsort(p.times)
    e, a = p.shares[order], 1.0 / p.times[order]        # a falls: the poles sit at s = -a
    far = [a - r for r in a]                            # distance of every pole from pole k
    # s = -(a_k + d): counting from the pole keeps the digits when the zero sits right beside it
    f = lambda d, k: p.rest + float(np.sum(e * (a[k] + d) / (d - far[k]))) - nine_K
    d = np.empty(len(a))
    for k in range(len(a)):
        low = 1e-3 * e[k] * a[k] / nine_K
        high = (a[k - 1] - a[k]) * (1 - 1e-12) if k else a[k]
        while not k and f(high, k) > 0:
            high *= 2
        d[k] = brentq(f, low, high, args=(k,), xtol=1e-300, rtol=1e-14, maxiter=500) if f(high, k) < 0 else high
    b = a + d                                           # rates of the shear relaxation
    G0 = 1.0 / (2 * (1 + nu))
    # near s = -b: G(s) = 3 K E / (9 K - E) with E = 9 K there, so its residue is -27 K^2 / E'(s)
    slope = np.array([np.sum(e * a / (far[k] - d[k]) ** 2) for k in range(len(a))])
    K = nine_K / 9.0
    g = 27.0 * K * K / slope / b / G0                   # g s/(s + b) has the residue -g b
    return Prony(p.M0 * G0, g, 1.0 / b)


# ---------------------------------------------------------------- several temperatures
@dataclass
class Shift:
    T: np.ndarray                       # K, one per measured temperature
    log_aT: np.ndarray
    Tr: float
    sd: np.ndarray = None               # standard deviation of each shift, in decades
    form: str = "table"
    constants: dict = field(default_factory=dict)
    off: dict = field(default_factory=dict)     # form -> rms distance from the measured shifts, in decades

    def log_a(self, T):
        T = np.asarray(T, float)
        if self.form == "wlf":
            return -self.constants["C1"] * (T - self.Tr) / (self.constants["C2"] + T - self.Tr)
        if self.form == "arrhenius":
            return self.constants["Ea"] / R_GAS / LN10 * (1 / T - 1 / self.Tr)
        k = np.clip(np.searchsorted(self.T, T) - 1, 0, len(self.T) - 2)     # straight on at both ends
        s = np.diff(self.log_aT) / np.diff(self.T)
        return self.log_aT[k] + s[k] * (T - self.T[k])

    def settings(self):
        """The shift as settings of the solid."""
        out = {"shift": {"table": "custom"}.get(self.form, self.form)}
        if self.form != "table":
            return {**out, "T_shift": self.Tr, **self.constants}
        s = np.diff(self.log_aT) / np.diff(self.T)
        text = f"{self.log_aT[0]:.6g} + ({s[0]:.6g})*(T - {self.T[0]:.6g})"
        for T, more in zip(self.T[1:-1], np.diff(s)):
            text += f" + ({more:.6g})*max(T - {T:.6g}, 0)"
        return {**out, "aT": f"10^({text})"}


def _slide(xa, ya, xb, yb):
    """How far curve b (log time, log modulus) has to go along the time axis to continue curve a. Of all
    slides that fit equally well, as on a plateau, the shortest is taken."""
    ia, ib = np.argsort(xa), np.argsort(xb)
    xa, ya, xb, yb = xa[ia], ya[ia], xb[ib], yb[ib]
    least = 0.1 * min(np.ptp(xa), np.ptp(xb))
    best = (math.inf, 0.0)
    for s in np.linspace(xa[0] - xb[-1], xa[-1] - xb[0], 1200):
        lo, hi = max(xa[0], xb[0] + s), min(xa[-1], xb[-1] + s)
        if hi - lo < least:
            continue
        at = np.linspace(lo, hi, 25)
        miss = np.mean((np.interp(at, xa, ya) - np.interp(at - s, xb, yb)) ** 2)
        best = min(best, (miss + 1e-7 * s * s, s))
    return best[1]


def master(data, ref=None):
    """Slide the curves of all temperatures onto the one nearest to ``ref``: (Shift, reduced x).

    Neighbours are first matched by the storage modulus, which only rises with frequency, so that there is one
    best slide. Then all curves are matched together, with the loss modulus, which tells more on a plateau."""
    from scipy.optimize import least_squares
    sets = data.sets()
    T = np.array([t for t, _ in sets])
    if any(len(rows) < 3 for _, rows in sets):
        few = next(t for t, rows in sets if len(rows) < 3)
        raise ExprError(f"at {few - 273.15:.4g} degC there are fewer than 3 readings, too few to slide them onto the others")
    lt, ly = data.log_time, np.log10(data.y[:, 0])
    steps = [_slide(lt[a], ly[a], lt[b], ly[b]) for (_, a), (_, b) in zip(sets, sets[1:])]
    log_a = -np.r_[0.0, np.cumsum(steps)]               # reduced log time = log time - log aT
    mid = int(np.argmin(np.abs(T - ref))) if ref is not None else len(T) // 2
    log_a -= log_a[mid]
    which = np.empty(len(data), int)
    for k, (_, rows) in enumerate(sets):
        which[rows] = k
    free = [k for k in range(len(T)) if k != mid]
    sign = 1.0 if data.kind == "time" else -1.0

    lr = lt - log_a[which]                              # fixed times, so that the misfit is smooth in the slides
    grid = 10 ** np.arange(lr.min() - 1, lr.max() + 1.01, 0.5)
    every = range(data.y.shape[1])

    def reduced(z):
        a = np.zeros(len(T))
        a[free] = z
        return data.x * 10 ** (-sign * a[which])

    def miss(z):
        """All curves together against one sum of exponentials: this decides better than neighbour by neighbour."""
        return _solve(data.kind, reduced(z), data.y, grid, every)[1].ravel()
    # soft_l1: a reading off by more than 5 % pulls only in proportion, so a bad corner of the data does not decide
    s = least_squares(miss, log_a[free], diff_step=1e-3, x_scale=1.0, max_nfev=40, loss="soft_l1", f_scale=0.05)
    spare = max(s.fun.size - len(free) - len(grid), 1)
    sd = np.zeros(len(T))
    sd[free] = np.sqrt(np.diag(np.linalg.pinv(s.jac.T @ s.jac)) * float(s.fun @ s.fun) / spare)
    log_a[free] = s.x
    shift = Shift(T, log_a, float(T[mid]), sd)
    _law(shift)
    if ref is not None and abs(ref - shift.Tr) > 1e-9:          # a reference between two measured temperatures
        shift = Shift(T, log_a - float(shift.log_a(ref)), float(ref), sd)
        _law(shift)
    return shift, data.x * 10 ** (-sign * shift.log_aT[which])


def _law(shift):
    """Describe the shifts by WLF and Arrhenius. The closer one is used if it is close enough. A shift that is
    itself uncertain, as on a plateau, counts for less."""
    from scipy.optimize import minimize_scalar
    d, y, found = shift.T - shift.Tr, shift.log_aT, {}
    v = (1 / shift.T - 1 / shift.Tr) / R_GAS / LN10
    w = 1.0 / (shift.sd ** 2 + 0.05 ** 2)
    Ea = float((w * v) @ y / ((w * v) @ v))
    if Ea > 0:
        found["arrhenius"] = ({"Ea": Ea}, Ea * v)

    def wlf(z):
        C2 = max(-float(d.min()), 0.0) + math.exp(z)    # the formula ends at Tr - C2, below every measured temperature
        u = -d / (C2 + d)
        return C2, float((w * u) @ y / ((w * u) @ u)), u
    if len(d) > 2:
        z = min((minimize_scalar(lambda z: np.sum(w * (wlf(z)[1] * wlf(z)[2] - y) ** 2), bounds=b, method="bounded")
                 for b in ((-2, 2), (2, 5), (5, 8))), key=lambda r: r.fun).x
        C2, C1, u = wlf(z)
        if C1 > 0:
            found["wlf"] = ({"C1": C1, "C2": C2}, C1 * u)
    shift.off = {k: float(np.sqrt(w @ (fit - y) ** 2 / w.sum())) for k, (_, fit) in found.items()}
    if shift.off:
        best = min(shift.off, key=shift.off.get)
        if shift.off[best] <= FOLLOWS:
            shift.form, shift.constants = best, found[best][0]


# ---------------------------------------------------------------- all of it
@dataclass
class Fit:
    data: Data
    x: np.ndarray                       # time or frequency at the reference temperature
    prony: Prony
    error: np.ndarray                   # rms relative error of each measured column
    alone: np.ndarray = None            # the same when storage and loss are fitted each by itself
    shift: Shift = None
    used: str = "both"

    @property
    def decades(self):
        return math.log10(self.x.max() / self.x.min())

    @property
    def shear_or_tension(self):
        return "shear" if self.data.modulus == "G" else "tension"


def fit(data, terms=None, ref=None, use="both"):
    if use not in ("both", "storage", "loss"):
        raise ExprError("use is both, storage or loss")
    if use != "both" and data.kind == "time":
        raise ExprError("storage and loss belong to DMA data, and these are relaxation data")
    x, shift = data.x, None
    if data.T is not None and len(data.sets()) > 1:
        shift, x = master(data, ref)
    elif ref is not None and data.T is None:
        raise ExprError("a reference temperature needs a column T in the data")
    p, e = prony(data.kind, x, data.y, terms, {"both": None, "storage": [0], "loss": [1]}[use])
    alone = None
    if data.kind == "frequency":
        alone = np.array([_rms(prony(data.kind, x, data.y, terms, [j])[1])[j] for j in (0, 1)])
    return Fit(data, x, p, _rms(e), alone, shift, use)


def settings(f, nu):
    """The settings of ``solid`` that these data stand for. ``nu`` is Poisson's ratio under a sudden load."""
    p = f.prony if f.data.modulus == "G" else to_shear(f.prony, nu)
    out = {"E": 2 * (1 + nu) * p.M0, "nu": float(nu), "relax_g": [float(v) for v in p.shares],
           "relax_tau": [float(v) for v in p.times]}
    return {**out, **(f.shift.settings() if f.shift else {})}


def _pct(v):
    return f"{100 * v:.2g} %"


def verdict(f):
    """What to know before using the numbers, in plain sentences."""
    out, d = [], f.data
    if f.alone is not None and f.used == "both" and f.error.max() > POOR and f.error.max() > 2 * f.alone.max():
        out.append(f"The storage and the loss modulus contradict each other. Each can be followed by itself (within {_pct(f.alone[0])} "
                   f"and {_pct(f.alone[1])}), but no viscoelastic material has both. Usual reasons are curves that also need a "
                   "shift of their height, give in the machine or the clamps, and a sample that changed during the test. "
                   "--use storage or --use loss follows one of them.")
    elif f.error[[0] if f.used == "storage" else [-1] if f.used == "loss" else slice(None)].max() > POOR:
        out.append("The fit is poor. Look at the picture (-o) before using the numbers. Noise, a jump between two tests or "
                   "curves that do not fall on one another are the usual reasons.")
    if f.prony.rest < 1e-3:
        out.append("The data do not reach a final plateau, so the fitted material goes on creeping without an end. "
                   "Do not use it for times beyond the data.")
    if f.shift:
        off = f.shift.off
        if f.shift.form == "table":
            near = ", ".join(f"{k} misses by {v:.2g} decades" for k, v in sorted(off.items(), key=lambda t: t[1]))
            out.append("The shifts are described by straight lines between the measured temperatures"
                       + (f", because no usual formula follows them ({near})." if near else "."))
        out.append(f"The shifts were measured between {f.shift.T.min() - 273.15:.4g} and {f.shift.T.max() - 273.15:.4g} degC. "
                   "Outside that range they are a guess.")
    out.append("The single terms have no meaning of their own. Only their sum was measured, and only over "
               + (f"{f.decades:.3g} decades of time." if d.kind == "time" else f"{f.decades:.3g} decades of frequency."))
    return out


def as_dict(f, nu=None):
    d, p = f.data, f.prony
    names = ["relaxation"] if d.kind == "time" else ["storage", "loss"]
    out = {"readings": len(d), "test": "relaxation" if d.kind == "time" else "DMA", "load": f.shear_or_tension,
           "range": {"from": float(f.x.min()), "to": float(f.x.max()), "unit": "s" if d.kind == "time" else "rad/s"},
           "modulus_at_once_Pa": p.M0, "modulus_at_the_end_Pa": p.M0 * p.rest,
           "terms": [{"share": float(g), "time_s": float(t)} for g, t in zip(p.shares, p.times)],
           "misfit": {n: float(v) for n, v in zip(names, f.error)}, "fitted": f.used, "skipped": d.skipped, "verdict": verdict(f)}
    if f.alone is not None:
        out["misfit_when_fitted_alone"] = {n: float(v) for n, v in zip(names, f.alone)}
    if f.shift:
        s = f.shift
        out["shift"] = {"reference_K": s.Tr, "form": s.form, **s.constants, "off_in_decades": s.off,
                        "measured": [{"T_K": float(t), "log10_aT": float(a), "sd": float(e)} for t, a, e in zip(s.T, s.log_aT, s.sd)]}
    if nu is not None:
        out["model"] = settings(f, nu)
    return out


def as_text(f):
    d, p, out = f.data, f.prony, []
    what = "relaxation" if d.kind == "time" else "DMA"
    out.append(f"{len(d)} readings, {what} in {f.shear_or_tension}"
               + (f", {len(f.shift.T)} temperatures slid onto {f.shift.Tr - 273.15:.4g} degC" if f.shift else ""))
    out += [f"Left out, {s}" for s in d.skipped]
    M = d.modulus
    out.append(f"{len(p.times)} exponentials. {M} falls from {p.M0 / 1e6:.5g} MPa to {p.M0 * p.rest / 1e6:.4g} MPa")
    names = ["modulus"] if d.kind == "time" else ["storage modulus", "loss modulus"]
    out.append("Misfit (rms): " + ", ".join(f"{n} {_pct(v)}" for n, v in zip(names, f.error))
               + ("" if f.used == "both" else f" (fitted to the {f.used} modulus only)"))
    out += ["", f"{'relaxation time (s)':>20}{'share':>12}"]
    out += [f"{t:20.4g}{g:12.5f}" for g, t in zip(p.shares, p.times)]
    if f.shift:
        s = f.shift
        out += ["", f"{'T (degC)':>20}{'log10 aT':>12}{'+- (sd)':>10}" + (f"{s.form:>12}" if s.form != "table" else "")]
        out += [f"{t - 273.15:20.4g}{a:12.3f}{e:10.2g}" + (f"{float(s.log_a(t)):12.3f}" if s.form != "table" else "")
                for t, a, e in zip(s.T, s.log_aT, s.sd)]
        if s.form != "table":
            c = ", ".join(f"{k} = {v:.5g}" + {"C2": " K", "Ea": " J/mol"}.get(k, "") for k, v in s.constants.items())
            out.append(f"{ {'wlf': 'WLF', 'arrhenius': 'Arrhenius'}[s.form]}: {c}, within {s.off[s.form]:.2g} decades (rms)")
    return "\n".join([*out, "", *verdict(f)])


def write_table(f, path):
    """Terms of the fit, and the readings beside their fitted values, as two CSV files: ``path`` and ``..._curve``."""
    path = Path(path)
    with open(path, "w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["share", "time (s)"])
        w.writerows(zip(f.prony.shares, f.prony.times))
    curve = path.with_name(path.stem + "_curve.csv")
    order = np.argsort(f.x)
    names = ["modulus"] if f.data.kind == "time" else ["storage", "loss"]
    with open(curve, "w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["time at reference (s)" if f.data.kind == "time" else "angular frequency at reference (rad/s)",
                    *(f"{n} measured (Pa)" for n in names), *(f"{n} fitted (Pa)" for n in names)])
        w.writerows(np.c_[f.x, f.data.y, f.prony.at(f.data.kind, f.x)][order])
    return path, curve


def plot(f, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d, s = f.data, f.shift
    fig, axes = plt.subplots(1, 2 if s else 1, figsize=(10.5 if s else 6.2, 4.3), constrained_layout=True, squeeze=False)
    ax = axes[0][0]
    x = np.geomspace(f.x.min(), f.x.max(), 400)
    names = ["relaxation modulus"] if d.kind == "time" else ["storage modulus", "loss modulus"]
    fitted, colour = f.prony.at(d.kind, x), ("#1f4e79", "#c55a11")
    for j, n in enumerate(names):
        ax.plot(f.x, d.y[:, j] / 1e6, "o", ms=3.5, mfc="none", mew=0.8, color=colour[j], label=f"{n}, measured")
        ax.plot(x, fitted[:, j] / 1e6, "-", lw=1.6, color=colour[j], label=f"{n}, fitted")
    ax.set(xscale="log", yscale="log", ylabel="MPa",
           xlabel=("time (s)" if d.kind == "time" else "angular frequency (rad/s)")
           + (f" at {s.Tr - 273.15:.4g} \u00b0C" if s else ""))
    ax.legend(frameon=False, fontsize=8)
    if s:
        T = np.linspace(s.T.min(), s.T.max(), 200)
        axes[0][1].errorbar(s.T - 273.15, s.log_aT, 2 * s.sd, fmt="o", ms=5, mfc="none", lw=1, color=colour[0],
                            label="measured (bars: 2 standard deviations)")
        axes[0][1].plot(T - 273.15, s.log_a(T), "-", lw=1.6, color=colour[1],
                        label={"wlf": "WLF", "arrhenius": "Arrhenius"}.get(s.form, "straight lines"))
        axes[0][1].set(xlabel="temperature (\u00b0C)", ylabel="log10 aT")
        axes[0][1].legend(frameon=False, fontsize=8)
    for a in axes[0]:
        a.spines[["top", "right"]].set_visible(False)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return Path(path)


def temperature(text):
    """A temperature typed on the command line, in K: 293.15 or 20[degC]."""
    return numeric(text, {})
