import math

import numpy as np

from . import Check, case, quiet


@case("thiele_sphere", "First-order reaction in a porous sphere", ["species"],
      "Effectiveness factor = 3/phi^2 (phi coth(phi) - 1); centre c/c0 = phi / sinh(phi)")
def thiele_sphere():
    R, D, k, c0 = 1e-3, 1e-9, 0.009, 5.0
    phi = R * math.sqrt(k / D)
    r = quiet({"geometry": {"template": "sphere_axi", "params": {"R": R}}, "order": 3,
               "physics": [{"type": "species", "species": {"A": {"D": D, "R": f"-{k}*A"}}, "velocity": "none",
                            "boundaries": {"surface": {"type": "concentration", "c": c0}}}]})
    eta = r.inflow("A", "surface") / (k * c0 * 4 / 3 * math.pi * R ** 3)
    yield Check("effectiveness factor", eta, 3 / phi ** 2 * (phi / math.tanh(phi) - 1), 1e-5)
    yield Check("centre concentration (mol/m3)", r.value("A", [0, 0]), c0 * phi / math.sinh(phi), 1e-4)
    yield Check("mass balance gap", r.balance()["A"]["gap"], 0.0, 1e-9)


@case("ogata_banks", "Front moving through a column with dispersion", ["species"],
      "Ogata and Banks (1961): c/c0 = 0.5 [erfc((x - vt)/(2 sqrt(Dt))) + exp(vx/D) erfc((x + vt)/(2 sqrt(Dt)))]")
def ogata_banks():
    from scipy.special import erfc
    v, D, L, t = 1e-3, 1e-5, 1.0, 400.0
    r = quiet({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 400},
               "physics": [{"type": "species", "species": {"c": {"D": D}}, "velocity": [v], "initial": {"c": 0},
                            "boundaries": {"left": {"type": "concentration", "c": 1.0}}}],
               "study": {"type": "transient", "times": [t], "tol": 3e-6}})
    for x in (0.3, 0.4, 0.5):
        ref = 0.5 * (erfc((x - v * t) / (2 * math.sqrt(D * t))) + math.exp(v * x / D) * erfc((x + v * t) / (2 * math.sqrt(D * t))))
        yield Check(f"c/c0 at x = {x:g} m", r.value("c", x), ref, 2e-3)


@case("taylor_aris", "Spreading of a pulse in pipe flow", ["species"],
      "Taylor (1953), Aris (1956): D_eff = D (1 + Pe^2/48), Pe = U R / D", slow=True)
def taylor_aris():
    U, L = 20.0, 60.0
    outs = {f"m{i}": {"kind": "integral", "expr": f"c*(z-{L / 2})^{i}" if i else "c"} for i in range(3)}
    r = quiet({"geometry": {"template": "cylinder_axi", "params": {"R": 1.0, "L": L}}, "mesh": {"h": 0.3},
               "physics": [{"type": "species", "species": {"c": {"D": 1.0}},
                            "velocity": ["0", f"2*{U}*(1-r^2)-{U}"],
                            "initial": {"c": f"exp(-(z-{L / 2})^2/2)"}}],
               "outputs": outs, "study": {"type": "transient", "times": [1.5, 3.0], "tol": 1e-5}})
    t, h = np.array(r.history["t"]), r.history
    var = np.array(h["m2"]) / np.array(h["m0"]) - (np.array(h["m1"]) / np.array(h["m0"])) ** 2
    slope = (np.interp(3.0, t, var) - np.interp(1.5, t, var)) / 1.5
    yield Check("effective dispersion / D", slope / 2, 1 + U * U / 48, 5e-3)
    yield Check("amount of solute kept (the tails just reach the open ends)", h["m0"][-1] / h["m0"][0], 1.0, 1e-4)


@case("prater", "Exothermic reaction in a catalyst pellet", ["species", "heat"],
      "Prater (1958): T - Ts = (-dH) D (cs - c) / k at every point, for any rate law")
def prater():
    R, D, k, cs, Ts, dH = 2e-3, 1e-6, 0.2, 40.0, 500.0, -8e4
    r = quiet({"geometry": {"template": "sphere_axi", "params": {"R": R}}, "order": 3, "T_ref": Ts,
               "parameters": {"rate": "2*exp(-6e4/R_gas*(1/T-1/500))*A"},
               "materials": {"domain": {"k": k}},
               "physics": [{"type": "species", "species": {"A": {"D": D, "R": "-rate"}}, "velocity": "none",
                            "initial": {"A": cs}, "boundaries": {"surface": {"type": "concentration", "c": cs}}},
                           {"type": "heat", "Q": f"{-dH}*rate",
                            "boundaries": {"surface": {"type": "temperature", "T": Ts}}}]})
    cc, Tc = r.value("A", [0, 0]), r.value("T", [0, 0])
    yield Check("centre temperature rise (K)", Tc - Ts, -dH * D * (cs - cc) / k, 1e-4)
    yield Check("heat out / (reaction in x heat of reaction)", r.inflow("T", "surface") / (dH * r.inflow("A", "surface")), 1.0, 1e-6)
    yield Check("heat balance gap", r.balance()["T"]["gap"], 0.0, 1e-9)


@case("double_layer", "Electric double layer at a charged wall", ["species", "electrostatics"],
      "Gouy-Chapman: tanh(F psi/4RT) = tanh(F psi0/4RT) exp(-kappa x); charge = sqrt(8 eps R T c0) sinh(F psi0/2RT)")
def double_layer():
    F, Rg, T, c0, psi0, er = 96485.33212331001, 8.31446261815324, 298.15, 10.0, 0.05, 78.4
    eps = er * 8.8541878188e-12
    kappa = math.sqrt(2 * F * F * c0 / (eps * Rg * T))
    L = 20 / kappa
    r = quiet({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 400}, "T_ref": T,
               "materials": {"domain": {"eps_r": er}},
               "physics": [{"type": "species", "species": {"cp": {"D": 1e-9, "z": 1}, "cm": {"D": 1e-9, "z": -1}},
                            "velocity": "none", "initial": {"cp": c0, "cm": c0},
                            "boundaries": {"right": {"type": "concentration", "c": c0}}},
                           {"type": "electrostatics", "rho_e": "F_const*(cp-cm)",
                            "boundaries": {"left": {"type": "potential", "V": psi0}, "right": {"type": "ground"}}}]})
    g = math.tanh(F * psi0 / (4 * Rg * T))
    for xk in (0.5, 1.0, 2.0):
        ref = 4 * Rg * T / F * math.atanh(g * math.exp(-xk))
        yield Check(f"potential at {xk:g} Debye lengths (V)", r.value("V", xk / kappa), ref, 1e-4)
    yield Check("surface charge (C/m2)", r.inflow("V", "left"),
                math.sqrt(8 * eps * Rg * T * c0) * math.sinh(F * psi0 / (2 * Rg * T)), 1e-4)
    yield Check("counter-ion concentration at the wall (mol/m3)", r.value("cm", 0.0), c0 * math.exp(F * psi0 / (Rg * T)), 1e-4)


def anzelius_j(a, b):
    """J(a, b) = 1 - int_0^a exp(-b - s) I0(2 sqrt(b s)) ds"""
    from scipy.integrate import quad
    from scipy.special import i0e
    f = lambda s: i0e(2 * math.sqrt(b * s)) * math.exp(-(math.sqrt(b) - math.sqrt(s)) ** 2)
    return 1 - quad(f, 0, a, limit=200, points=[b] if 0 < b < a else None)[0]


def _column(extra, times, L=0.05, u=1e-3, h=None, tol=1e-4):
    return quiet({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": h or L / 400},
                  "physics": [{"type": "packed_bed", "velocity": [u], "eps": 0.4, "rho_b": 500.0, "D_L": 1e-9,
                               "initial": {"c": 0, "q_c": 0}, **extra,
                               "boundaries": {"left": {"type": "inflow", "c_in": 1.0}}}],
                  "outputs": {"c_out": {"kind": "point", "expr": "c", "at": [L]}},
                  "study": {"type": "transient", "times": times, "tol": tol}})


@case("linear_ldf_column", "Breakthrough of a column, linear isotherm", ["packed_bed"],
      "Anzelius (1926) / Hougen-Marshall J function for linear driving force uptake, no dispersion")
def linear_ldf_column():
    L, u, eps, rho, K, k = 0.05, 1e-3, 0.4, 500.0, 0.02, 0.05
    xi = k * K * rho * L / u
    ts = L / u * (eps + rho * K)
    times = [0.6 * ts, 0.9 * ts, 1.2 * ts, 1.6 * ts]
    r = _column({"isotherm": "linear", "KH": K, "k": k}, times)
    for i, t in enumerate(times, 1):
        r.at(i)
        yield Check(f"outlet c/c0 at {t / ts:.1f} stoichiometric times", r.value("c", L),
                    anzelius_j(xi, k * (t - L * eps / u)), 1e-2)
    yield Check("mass balance gap at the last time", r.balance()["c"]["gap"], 0.0, 1e-5)


@case("langmuir_column", "Breakthrough of a column, Langmuir isotherm", ["packed_bed"],
      "Constant-pattern front for linear driving force uptake: k (1-R)(t2 - t1) = R ln(phi2/phi1) + "
      "ln((1-phi1)/(1-phi2)), R = 1/(1 + b c0); mid-point at the stoichiometric time")
def langmuir_column():
    L, u, eps, rho, qm, b, k = 0.05, 1e-3, 0.4, 500.0, 0.05, 4.0, 0.02
    q0 = qm * b / (1 + b)
    ts = L / u * (eps + rho * q0)
    r = _column({"isotherm": "langmuir", "qm": qm, "b": b, "k": k}, [2.0 * ts])
    t, c = np.array(r.history["t"]), np.array(r.history["c_out"])
    when = lambda phi: float(np.interp(phi, c, t))
    Rf = 1 / (1 + b)
    width = (Rf * math.log(0.9 / 0.1) + math.log(0.9 / 0.1)) / (k * (1 - Rf))
    yield Check("time from 10 % to 90 % breakthrough (s)", when(0.9) - when(0.1), width, 1e-2)
    area = np.trapezoid(1 - c, t)
    yield Check("area above the curve = stoichiometric time (s)", area, ts, 2e-3)
    yield Check("amount held at the end (mol/m2)", r.integral("held_c"), (eps + rho * q0) * L, 2e-3)
    yield Check("mass balance gap at the end", r.balance()["c"]["gap"], 0.0, 1e-5)


@case("frank_kamenetskii", "Self-heating slab (nonlinear source)", ["pde"],
      "Frank-Kamenetskii: theta'' + delta exp(theta) = 0 has centre value theta_m when "
      "delta = 2 exp(-theta_m) arccosh(exp(theta_m/2))^2")
def frank_kamenetskii():
    for tm in (0.5, 1.0):
        delta = 2 * math.exp(-tm) * math.acosh(math.exp(tm / 2)) ** 2
        r = quiet({"geometry": {"template": "line", "params": {"L": 1.0}}, "parameters": {"delta": delta},
                   "physics": [{"type": "pde", "field": "theta", "S": "delta*exp(theta)",
                                "boundaries": {"right": {"type": "value", "f": 0}}}]})
        yield Check(f"centre value for delta = {delta:.4f}", r.value("theta", 0.0), tm, 1e-6)


@case("adiabatic_cure", "Runaway cure of a resin without heat loss", ["state", "heat"],
      "Same rate law integrated as an ordinary differential equation (SciPy, tolerance 1e-10)")
def adiabatic_cure():
    from scipy.integrate import solve_ivp
    A, Ea, n, Hr, rho, cp, T0 = 5e5, 6e4, 1.5, 3e5, 1200.0, 1500.0, 350.0
    Rg = 8.31446261815324
    r = quiet({"geometry": {"template": "line", "params": {"L": 0.01}}, "mesh": {"h": 0.005}, "T_ref": T0,
               "materials": {"domain": {"k": 0.2, "rho": rho, "cp": cp}},
               "physics": [{"type": "state", "field": "a", "rate": f"{A}*exp(-{Ea}/(R_gas*T))*max(1-a,0)^{n}",
                            "initial": {"a": 0}},
                           {"type": "heat", "Q": f"{rho * Hr}*rate_a"}],
               "study": {"type": "transient", "times": [300, 600, 1200], "tol": 1e-5}})
    f = lambda t, y: [A * math.exp(-Ea / (Rg * (T0 + Hr / cp * y[0]))) * max(1 - y[0], 0) ** n]
    ref = solve_ivp(f, [0, 1200], [0.0], rtol=1e-10, atol=1e-12, dense_output=True)
    for i, t in ((1, 300), (2, 600), (3, 1200)):
        r.at(i)
        yield Check(f"degree of cure at {t} s", r.value("a", 0.005), float(ref.sol(t)[0]), 2e-3)
        yield Check(f"temperature at {t} s (K)", r.value("T", 0.005), T0 + Hr / cp * float(ref.sol(t)[0]), 2e-3)


@case("adsorption_heat", "Heat released by adsorption in a closed, insulated bed", ["packed_bed", "heat"],
      "Energy balance: temperature rise = (-dH) rho_b q_end / (rho cp), with q_end from the mass balance")
def adsorption_heat():
    eps, rho_b, K, c0, dH, rcp = 0.4, 500.0, 0.004, 2.0, -40e3, 1.5e6
    r = quiet({"geometry": {"template": "line", "params": {"L": 0.01}}, "T_ref": 300,
               "materials": {"domain": {"k": 1.0, "rho": 1500.0, "cp": 1000.0}},
               "physics": [{"type": "packed_bed", "velocity": "none", "eps": eps, "rho_b": rho_b, "D_L": 1e-9,
                            "isotherm": "linear", "KH": K, "k": 0.05, "dH": dH, "initial": {"c": c0, "q_c": 0}},
                           {"type": "heat", "velocity": "none", "Q": "Q_ads", "initial": {"T": 300}}],
               "study": {"type": "transient", "times": [2000.0], "tol": 1e-6}})
    c_end = eps * c0 / (eps + rho_b * K)
    yield Check("loading at the end (mol/kg)", r.value("q_c", 0.005), K * c_end, 1e-4)
    yield Check("temperature rise (K)", r.value("T", 0.005) - 300, -dH * rho_b * K * c_end / rcp, 1e-3)
