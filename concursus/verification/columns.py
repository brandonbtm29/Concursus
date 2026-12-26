"""Particles with pores, columns of them, and isotherm fits. Numbers from other programs are stored here with
the program, its version and its grid, so the comparison needs none of them installed."""
import math

import numpy as np

from . import Check, case, quiet

# the column shared by the comparisons with the general rate model of CADET
L, U, EPS, DAX, R, EP, RHO = 0.05, 1e-3, 0.4, 1e-6, 2.5e-4, 0.5, 800.0


def _bed(solute, c_in, n_r=5, **extra):
    return {"type": "porous_bed", "name": f"bed_{solute}", "solute": solute, "velocity": [U], "eps": EPS, "D_L": DAX, "R_p": R,
            "rho_p": RHO, "eps_p": EP, "n_r": n_r, **extra, "boundaries": {"left": {"type": "inflow", "c_in": c_in}}}


def _column(beds, times, length=L, h=None, tol=1e-4):
    return quiet({"geometry": {"template": "line", "params": {"L": length}}, "mesh": {"h": h or length / 100}, "physics": beds,
                  "study": {"type": "transient", "times": [float(t) for t in times], "tol": tol}})


@case("stirred_jar", "Uptake by porous spheres from a stirred jar", ["porous_bed"],
      "Crank (1975), The Mathematics of Diffusion, sphere in a stirred solution of limited volume, series over the roots of "
      "tan x = 3 x / (3 + a x^2)")
def stirred_jar():
    from scipy.optimize import brentq
    eps, KH, D = 0.98, 0.02, 1e-10
    hold = EP + RHO * KH
    t1, a = R * R * hold / D, eps / ((1 - eps) * hold)
    part = (0.01, 0.03, 0.1)
    r = quiet({"geometry": {"template": "line", "params": {"L": 0.01}}, "mesh": {"h": 0.01},
               "physics": [{"type": "porous_bed", "velocity": "none", "eps": eps, "R_p": R, "rho_p": RHO, "eps_p": EP, "D_p": D,
                            "k_f": 1.0, "isotherm": "linear", "KH": KH, "n_r": 8, "initial": {"c": 1.0}}],
               "study": {"type": "transient", "times": [t1 * x for x in part], "tol": 1e-6}})
    x = np.array([brentq(lambda y: math.sin(y) * (3 + a * y * y) - 3 * y * math.cos(y), k * math.pi + 1e-9,
                         (k + 1) * math.pi - 1e-9) for k in range(1, 200)])
    for i, p in enumerate(part, 1):
        done = 1 - np.sum(6 * a * (a + 1) * np.exp(-x ** 2 * p) / (9 + 9 * a + x ** 2 * a ** 2))
        yield Check(f"left in the liquid at t = {p:g} R^2/D", r.at(i).value("c", 0.005), 1 - done / (1 + a), 1e-5)
    yield Check("mass balance gap", r.balance()["c"]["gap"], 0.0, 1e-9)


@case("porous_column_linear", "Breakthrough with film, pore and dispersion resistance", ["porous_bed"],
      "Exact transfer function of the general rate model with a linear isotherm (Rosen 1952, with axial dispersion between "
      "closed ends), inverted by quadrature")
def porous_column_linear():
    KH, D, kf = 0.02, 5e-10, 5e-5
    hold = EP + RHO * KH
    ts = L / U * (EPS + (1 - EPS) * hold)
    w = np.exp(np.linspace(math.log(1e-9), math.log(3.0), 200001))
    s = 1j * w
    q = R * np.sqrt(s * hold / D)
    sphere = q / np.tanh(q) - 1
    lam = (EPS * s + (1 - EPS) * 3 / R * (D * sphere / R) / (1 + D * sphere / (R * kf))) * L / U
    pe = U * L / (EPS * DAX)
    a = np.sqrt(1 + 4 * lam / pe)
    G = 4 * a * np.exp(pe * (1 - a) / 2) / ((1 + a) ** 2 - (1 - a) ** 2 * np.exp(-a * pe))
    part = (0.5, 0.8, 1.0, 1.3, 1.8)
    r = _column([_bed("c", 1.0, D_p=D, k_f=kf, isotherm="linear", KH=KH)], [p * ts for p in part], tol=1e-5)
    for i, p in enumerate(part, 1):
        ref = 0.5 + np.trapezoid(np.imag(np.exp(1j * w * p * ts) * G), np.log(w)) / math.pi
        yield Check(f"outlet c/c0 at {p:g} of the stoichiometric time", r.at(i).value("c", L), float(ref), 1e-3)
    yield Check("mass balance gap", r.at(3).balance()["c"]["gap"], 0.0, 1e-4)


@case("porous_column_langmuir", "Breakthrough of porous particles, Langmuir isotherm", ["porous_bed"],
      "CADET-Core 5.2.0, general rate model, 200 axial and 80 radial cells")
def porous_column_langmuir():
    qm, b = 0.05, 4.0
    ts = L / U * (EPS + (1 - EPS) * (EP + RHO * qm * b / (1 + b)))
    part = (0.6, 0.8, 1.0, 1.2, 1.5)
    r = _column([_bed("c", 1.0, D_p=5e-10, k_f=5e-5, isotherm="langmuir", qm=qm, b=b)], [p * ts for p in part])
    for i, (p, ref) in enumerate(zip(part, (0.190114, 0.350383, 0.517716, 0.676003, 0.866014)), 1):
        yield Check(f"outlet c/c0 at {p:g} of the stoichiometric time", r.at(i).value("c", L), ref, 2e-3)


@case("porous_column_two_solutes", "Two solutes competing for the same sites, one also moving along the pore walls", ["porous_bed"],
      "CADET-Core 5.2.0, general rate model with the multicomponent Langmuir isotherm, 200 axial and 80 radial cells")
def porous_column_two_solutes():
    both = "/(1 + 1*a + 6*b)"
    r = _column([_bed("a", 1.0, D_p=5e-10, D_s=1e-12, k_f=5e-5, isotherm="custom", q_star=f"0.05*1*a{both}"),
                 _bed("b", 0.5, D_p=3e-10, k_f=4e-5, isotherm="custom", q_star=f"0.05*6*b{both}")], (400, 700, 1000, 1400, 2000))
    ref = {"a": (0.433953, 0.843374, 1.066017, 1.114152, 1.078242), "b": (0.055123, 0.147606, 0.224054, 0.291763, 0.364122)}
    for i, t in enumerate((400, 700, 1000, 1400, 2000), 1):
        r.at(i)
        for k in ("a", "b"):
            yield Check(f"outlet {k} at {t} s (mol/m3)", r.value(k, L), ref[k][i - 1], 4e-3)


@case("porous_column_displacement", "A strongly held solute pushes a weakly held one out ahead of itself", ["porous_bed"],
      "Theory of coherent fronts (Helfferich and Klein 1970): the plateau between the two fronts from the mass balance over the "
      "second one, for Freundlich isotherms with one exponent n in ideal adsorbed solution theory, q_i = K_i c_i S^(n - 1) with "
      "S = sum of K_j c_j")
def porous_column_displacement():
    from scipy.optimize import brentq
    n, Ka, Kb, ca, cb = 0.6, 0.02, 0.2, 1.0, 0.5                # K in m3/kg at S = 1
    length = 0.2
    total = (Ka * ca + Kb * cb) / Ka                            # S/Ka, so that S is in units of a
    slope = Kb * total ** (n - 1)                               # q_b/c_b behind the second front
    # over that front a goes from the plateau to its feed: its loading and its concentration change in the ratio of b's
    plateau = brentq(lambda x: Ka * x ** n - Ka * ca * total ** (n - 1) - slope * (x - ca), 1.0001, 50)
    passed = lambda s: length / U * (EPS + (1 - EPS) * (EP + RHO * s))
    first, second = passed(Ka * plateau ** (n - 1)), passed(slope)
    grains = {"D_p": 5e-9, "k_f": 5e-4, "D_L": 1e-7, "isotherm": "custom"}
    r = _column([_bed("a", ca, q_star=f"{Ka}*a*((a + {Kb / Ka}*b)^2 + 1e-8)^(({n} - 1)/2)", **grains),
                 _bed("b", cb, q_star=f"{Kb}*b*((a + {Kb / Ka}*b)^2 + 1e-8)^(({n} - 1)/2)", **grains)],
                [first * 0.8, (first + second) / 2, second * 1.3], length, h=length / 40, tol=5e-4)
    yield Check("a before its front (mol/m3), plus 1", 1 + r.at(1).value("a", length), 1.0, 1e-3)
    yield Check("a on the plateau between the fronts (mol/m3)", r.at(2).value("a", length), plateau, 5e-3)
    yield Check("b on that plateau (mol/m3), plus 1", 1 + r.value("b", length), 1.0, 1e-3)
    yield Check("a after both fronts (mol/m3)", r.at(3).value("a", length), ca, 5e-3)
    yield Check("b after both fronts (mol/m3)", r.value("b", length), cb, 5e-3)
    for k in ("a", "b"):
        yield Check(f"mass balance gap of {k}", r.balance()[k]["gap"], 0.0, 1e-4)


@case("porous_column_freundlich", "Carbon column at trace level, Freundlich isotherm, months long", ["porous_bed"],
      "US EPA Water Treatment Models, pore and surface diffusion model (PSDM, Python), 14 radial and 7 axial points, 8 elements")
def porous_column_freundlich():
    length, area = 0.10, math.pi * 0.015 ** 2 / 4
    c0, n = 5e-3, 0.45                                  # g/m3; 200 (ug/g)(L/ug)^0.45 below
    eps = 1 - 450.0 / 800.0
    bed = {"type": "porous_bed", "velocity": [5e-6 / 60 / area], "eps": eps, "D_L": 1e-9, "R_p": 2.5e-4, "rho_p": 800.0,
           "eps_p": 0.64, "D_p": 0.64 * 2e-10, "D_s": 2e-14, "k_f": 3e-5, "isotherm": "freundlich", "Kf": 0.2 * 1000 ** n, "nf": n,
           "boundaries": {"left": {"type": "inflow", "c_in": c0}}}
    days = (82, 90, 100, 115)
    r = _column([bed], [d * 86400 for d in days], length)
    for i, (d, ref) in enumerate(zip(days, (0.0641, 0.50786, 0.8847, 0.99007)), 1):
        # both programs approximate here, so the size of the difference is judged against the feed
        yield Check(f"1 + outlet c/c0 after {d} days", 1 + r.at(i).value("c", length) / c0, 1 + ref, 2e-3)
    yield Check("mass balance gap", r.balance()["c"]["gap"], 0.0, 1e-4)


@case("trace_jar_freundlich", "Uptake from a stirred jar at trace level, Freundlich isotherm, in two units", ["porous_bed"],
      "Mass balance with film diffusion only, one ordinary differential equation integrated by scipy (LSODA, 1e-12)")
def trace_jar_freundlich():
    from scipy.integrate import solve_ivp
    from scipy.optimize import brentq
    eps, r_p, rho, ep, kf, n = 1 - 3e-4, 3e-5, 800.0, 0.6, 2e-5, 0.4
    dose = (1 - eps) * rho                                      # kg/m3
    held = 0.9 / dose                                           # loading when 90 % is taken up, per c0
    times = [float(x) * 3600 for x in (0.25, 0.75, 1.5, 6)]

    def surface(c):
        """liquid at the surface when the grains hold what the jar has lost, with c0 = 1"""
        lost = eps * (1 - c) / (1 - eps)
        return brentq(lambda y: ep * y + rho * held * (y / 0.1) ** n - lost, 0.0, 1.0, xtol=1e-15) if lost > 0 else 0.0

    ode = solve_ivp(lambda t, c: [-3 * (1 - eps) / r_p * kf / eps * (c[0] - surface(min(c[0], 1.0)))], (0, times[-1]), [1.0],
                    method="LSODA", t_eval=times, rtol=1e-12, atol=1e-14)
    for c0, unit in ((1.0, "1"), (2.4e-9, "2.4e-9 mol/m3, 1 ng/L of PFOA")):
        bed = {"type": "porous_bed", "velocity": "none", "eps": eps, "R_p": r_p, "rho_p": rho, "eps_p": ep, "D_p": 1e-5, "k_f": kf,
               "isotherm": "freundlich", "Kf": held * c0 / (0.1 * c0) ** n, "nf": n, "n_r": 1, "initial": {"c": c0}}
        r = quiet({"geometry": {"template": "line", "params": {"L": 0.01}}, "mesh": {"h": 0.01}, "physics": [bed],
                   "study": {"type": "transient", "times": times, "tol": 1e-6}})
        for i, (t, ref) in enumerate(zip(times, ode.y[0]), 1):
            yield Check(f"left after {t / 3600:g} h, starting from {unit}", r.at(i).value("c", 0.005) / c0, float(ref), 1e-3)


@case("steep_jar_surface_diffusion", "Uptake from a stirred jar into grains with surface diffusion only, steep Freundlich isotherm",
      ["porous_bed"],
      "Finite volumes over the radius of the grain (200 shells, finer toward the surface) with the loading as unknown, "
      "integrated by scipy (BDF, 1e-7)")
def steep_jar_surface_diffusion():
    from scipy.integrate import solve_ivp
    from scipy.optimize import brentq
    from scipy.sparse import lil_matrix
    dose, rho, r_p, kf, Ds, K, n, shells = 0.03, 600.0, 5e-5, 2e-5, 1e-15, 200.0, 0.25, 200
    eps = 1 - dose / rho
    edge = r_p * (1 - np.linspace(1, 0, shells + 1) ** 2.2)
    mid, volume = (edge[1:] + edge[:-1]) / 2, np.diff(edge ** 3) / 3
    inward = rho * Ds / (r_p - mid[-1])
    times = [float(x) * 86400 for x in (0.1, 0.5, 1.5, 10)]

    def rates(t, y):
        # the liquid at the surface: what crosses the film is what spreads from the surface into the outer shell
        c, q = y[0], y[1:]
        top = max(c, (max(q[-1], 0.0) / K) ** (1 / n)) * (1 + 1e-9) + 1e-30
        flux = kf * (c - brentq(lambda s: kf * (c - s) - inward * (K * s ** n - q[-1]), 0.0, top, xtol=1e-16))
        through = np.concatenate([[0.0], Ds * np.diff(q) / np.diff(mid) * edge[1:-1] ** 2, [flux / rho * r_p ** 2]])
        return np.concatenate([[-3 * (1 - eps) / r_p * flux / eps], np.diff(through) / volume])

    pattern = lil_matrix((shells + 1, shells + 1))
    for k in (-1, 0, 1):
        pattern.setdiag(1, k)
    pattern[0, -1] = 1
    ref = solve_ivp(rates, (0, times[-1]), np.eye(1, shells + 1)[0], method="BDF", t_eval=times, rtol=1e-7, atol=1e-10,
                    jac_sparsity=pattern)
    bed = {"type": "porous_bed", "velocity": "none", "eps": eps, "R_p": r_p, "rho_p": rho, "D_p": 0, "D_s": Ds, "k_f": kf,
           "isotherm": "freundlich", "Kf": K, "nf": n, "n_r": 15, "initial": {"c": 1.0}}
    r = quiet({"geometry": {"template": "line", "params": {"L": 0.01}}, "mesh": {"h": 0.01}, "physics": [bed],
               "study": {"type": "transient", "times": times}})
    for i, (t, left) in enumerate(zip(times, ref.y[0]), 1):
        # both programs approximate here, so the size of the difference is judged against the start
        yield Check(f"1 + left after {t / 86400:g} days", 1 + r.at(i).value("c", 0.005), 1 + float(left), 5e-4)


@case("isotherm_columns", "Breakthrough width for the isotherms with more parameters", ["packed_bed"],
      "Constant-pattern front for linear driving force uptake: k dt = dq / (q*(c) - q) with q = q0 c/c0, by quadrature")
def isotherm_columns():
    from scipy.integrate import quad
    rho, k = 500.0, 0.02
    forms = {
        "sips": ({"qm": 0.05, "b": 4.0, "m": 0.7}, lambda c: 0.05 * (4 * c) ** 0.7 / (1 + (4 * c) ** 0.7)),
        "toth": ({"qm": 0.05, "b": 10.0, "m": 0.6}, lambda c: 0.05 * 10 * c / (1 + (10 * c) ** 0.6) ** (1 / 0.6)),
        "redlich_peterson": ({"qm": 0.05, "b": 6.0, "m": 0.8}, lambda c: 0.05 * 6 * c / (1 + (6 * c) ** 0.8)),
        "dual_langmuir": ({"qm": 0.02, "b": 20.0, "qm2": 0.04, "b2": 1.0},
                          lambda c: 0.02 * 20 * c / (1 + 20 * c) + 0.04 * c / (1 + c))}
    for name, (values, f) in forms.items():
        q0 = f(1.0)
        ts = L / U * (EPS + rho * q0)
        r = quiet({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 100},
                   "physics": [{"type": "packed_bed", "velocity": [U], "eps": EPS, "rho_b": rho, "D_L": 1e-9, "k": k,
                                "isotherm": name, **values, "initial": {"c": 0, "q_c": 0},
                                "boundaries": {"left": {"type": "inflow", "c_in": 1.0}}}],
                   "outputs": {"c_out": {"kind": "point", "expr": "c", "at": [L]}},
                   "study": {"type": "transient", "times": [2 * ts], "tol": 1e-4}})
        t, c = np.array(r.history["t"]), np.array(r.history["c_out"])
        width = quad(lambda x: q0 / (k * (f(x) - q0 * x)), 0.1, 0.9)[0]
        yield Check(f"{name}: time from 10 % to 90 % breakthrough (s)", float(np.interp(0.9, c, t) - np.interp(0.1, c, t)), width, 1e-2)
        yield Check(f"{name}: final loading (mol/kg)", r.value("q_c", L / 2), q0, 1e-4)


@case("isotherm_fit", "Fitted isotherm constants and their uncertainty", [],
      "NIST Statistical Reference Datasets, Misra1d (certified values); R 4 nls and confint (profile intervals) on the Puromycin "
      "data of Bates and Watts (1988)")
def isotherm_fit():
    from ..isofit import Data, fit_one
    x = [77.6, 114.9, 141.1, 190.8, 239.9, 289.0, 332.8, 378.4, 434.8, 477.3, 536.8, 593.1, 689.1, 760.0]
    y = [10.07, 14.73, 17.94, 23.93, 29.61, 35.18, 40.02, 44.82, 50.76, 55.05, 61.01, 66.40, 75.47, 81.78]
    f = fit_one("langmuir", Data(np.array(x), np.array(y)), "absolute")
    yield Check("Misra1d: qm", f.params["qm"], 437.36970754, 1e-6)
    yield Check("Misra1d: b", f.params["b"], 3.0227324449e-4, 1e-6)
    yield Check("Misra1d: standard error of qm", f.error["qm"], 3.6489174345, 1e-5)
    yield Check("Misra1d: standard error of b", f.error["b"], 2.9334354479e-6, 1e-5)
    yield Check("Misra1d: residual sum of squares", f.rss, 5.6419295283e-2, 1e-6)
    c = np.repeat([0.02, 0.06, 0.11, 0.22, 0.56, 1.1], 2)
    v = np.array([76, 47, 97, 107, 123, 139, 159, 152, 191, 201, 207, 200.0])
    f = fit_one("langmuir", Data(c, v), "absolute")
    yield Check("Puromycin: qm", f.params["qm"], 212.68358, 1e-5)
    for label, got, ref in zip(("lower", "upper"), f.interval["qm"], (197.3021, 229.2901)):
        yield Check(f"Puromycin: {label} 95 % limit of qm", got, ref, 1e-4)
    for label, got, ref in zip(("lower", "upper"), f.interval["b"], (1 / 0.086160, 1 / 0.046925)):
        yield Check(f"Puromycin: {label} 95 % limit of b", got, ref, 3e-4)
