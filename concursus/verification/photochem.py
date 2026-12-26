"""Light driving chemistry: bleaching and photo-initiated cure."""
import math

import numpy as np

from . import Check, case, quiet

# CODATA 2018 (exact since the 2019 redefinition of the SI), typed here and not taken from the module
H_PLANCK, C_LIGHT, N_AVOGADRO = 6.62607015e-34, 299792458.0, 6.02214076e23


def _einstein(lam):
    """Moles of photons in one joule of light of wavelength ``lam`` (m)."""
    return lam / (H_PLANCK * C_LIGHT * N_AVOGADRO)


def _crossing(z, f, level):
    """Depth at which a profile that falls (or rises) through ``level`` crosses it, by linear interpolation."""
    s = np.sign(f - level)
    i = int(np.flatnonzero(s[:-1] * s[1:] <= 0)[0])
    return float(z[i] + (level - f[i]) * (z[i + 1] - z[i]) / (f[i + 1] - f[i]))


@case("photobleach_front", "Light bleaching its own absorber: the front that eats into a layer", ["beam", "state"],
      "Wegscheider, Z. Phys. Chem. 103, 273 (1922) (original not read), as restated by Glasser, "
      "arXiv:physics/0611296, eq. 4, and Terrones and Pearlstein, Macromolecules 34, 3195 (2001), eqs. "
      "(13) to (15): c/c0 = 1/(1 + exp(-A z)(exp(K t) - 1)), I/I0 = exp(K t)/(exp(A z) + exp(K t) - 1), A = eps "
      "c0, K = phi eps I0 lambda/(h c N_A), eps the base e absorptivity (2.3026 times the base 10 one), h c "
      "N_A = 0.119626566 J m/mol")
def photobleach_front():
    lam, eps, c0, phi, I0, L = 365e-9, 20.0, 50.0, 0.6, 300.0, 3e-3        # eps in m2/mol, base e
    A, K = eps * c0, phi * eps * I0 * _einstein(lam)
    marks = (1.0, 2.0, 5.0)                                                 # K t
    r = quiet({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 150}, "order": 3,
               "parameters": {"eps": eps, "phi": phi},
               "physics": [{"type": "state", "field": "c", "rate": "-phi*photons", "initial": {"c": c0}},
                           {"type": "beam", "I0": I0, "direction": 1, "absorption": "eps*c", "wavelength": lam}],
               "study": {"type": "transient", "times": [m / K for m in marks], "tol": 1e-6}})
    zs = np.linspace(0, L, 601)
    for i, kt in enumerate(marks, 1):
        r.at(i)
        grow = math.exp(kt) - 1
        for z in (0.0, 1e-3, 2e-3, 3e-3):
            den = math.exp(A * z) + grow
            # the time step is controlled against the largest value of c, so where less than a hundredth of
            # the absorber is left (K t = 5) the same absolute error is a larger share of the value
            yield Check(f"absorber at {z * 1e3:g} mm, K t = {kt:g} (mol/m3)", r.value("c", z),
                        c0 * math.exp(A * z) / den, 5e-4 if kt <= 2 else 3e-3)
            if z:
                yield Check(f"irradiance at {z * 1e3:g} mm, K t = {kt:g} (W/m2)", r.value("I", z),
                            I0 * math.exp(kt) / den, 1e-4)
        left = c0 / A * math.log((math.exp(A * L) + grow) / math.exp(kt))
        yield Check(f"absorber left in the layer, K t = {kt:g} (mol/m2)", r.integral("c"), left, 5e-4)
        # every absorbed photon comes out of the beam: total = (I0 - I(L)) lambda/(h c N_A)
        gone = I0 * (1 - math.exp(kt) / (math.exp(A * L) + grow)) * _einstein(lam)
        yield Check(f"photons absorbed, K t = {kt:g} (mol/(m2 s))", r.integral("photons"), gone, 5e-4)
        if kt <= 2:
            front = math.log(grow) / A                                      # where half the absorber is left
            yield Check(f"depth of the bleaching front, K t = {kt:g} (m)", _crossing(zs, r.value("c", zs.reshape(-1, 1)), c0 / 2),
                        front, 2e-4)


def _bleach_reference(eps, phi, I0, lam, c0, mu_bg, L, times, n=401):
    """Method of lines for dc/dt = -phi eps c I, I = I0 exp(-int_0^z (eps c + mu_bg)): Simpson's rule in depth,
    an explicit Runge-Kutta method of order 8 in time. Shares nothing with Concursus."""
    from scipy.integrate import cumulative_simpson, solve_ivp
    z = np.linspace(0, L, n)

    def light(c):
        return I0 * np.exp(-cumulative_simpson(eps * c + mu_bg, x=z, initial=0.0))

    sol = solve_ivp(lambda t, c: -phi * eps * c * light(c) * _einstein(lam), [0, max(times)], np.full(n, c0),
                    method="DOP853", rtol=1e-10, atol=1e-12, t_eval=times)
    return z, sol.y, np.array([light(sol.y[:, k]) for k in range(len(times))]).T


@case("photobleach_background", "Bleaching absorber in a medium that also absorbs", ["beam", "state"],
      "Same equations by an independent method of lines (Simpson's rule in depth, Runge-Kutta of order 8 in "
      "time, SciPy). Without the background that method reproduces Wegscheider's solution to 3e-10; with "
      "it, it agrees to 4e-11 with the exact implicit solution z = integral from theta to K t of d "
      "theta'/D(theta'), theta = -ln(c/c0), D = mu_bg theta + eps c0 (1 - exp(-theta)), I/I0 = D(theta)/D(K "
      "t), derived separately for this project (the mathematics of the partial bleaching case of Warren, "
      "Cabral and Douglas, Phys. Rev. E 72, 021801 (2005))")
def photobleach_background():
    lam, eps, c0, phi, I0, L, mu_bg = 405e-9, 20.0, 50.0, 0.6, 300.0, 3e-3, 400.0
    K = phi * eps * I0 * _einstein(lam)
    times = [1.0 / K, 4.0 / K]
    r = quiet({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 150}, "order": 3,
               "parameters": {"eps": eps, "phi": phi, "mu_bg": mu_bg, "ein": _einstein(lam)},
               # 'photons' counts every absorbed photon, the background's too, so the absorber's own share
               # is written out: eps c I, in photon units
               "physics": [{"type": "state", "field": "c", "rate": "-phi*eps*c*I*ein", "initial": {"c": c0}},
                           {"type": "beam", "I0": I0, "direction": 1, "absorption": "eps*c + mu_bg",
                            "wavelength": lam}],
               "study": {"type": "transient", "times": times, "tol": 1e-6}})
    z, c_ref, I_ref = _bleach_reference(eps, phi, I0, lam, c0, mu_bg, L, times)
    for i, t in enumerate(times, 1):
        r.at(i)
        for zp in (0.6e-3, 1.5e-3, 3e-3):                     # points of the reference grid
            j = int(round(zp / L * (len(z) - 1)))
            yield Check(f"absorber at {zp * 1e3:g} mm, K t = {K * t:g} (mol/m3)", r.value("c", zp), c_ref[j, i - 1], 5e-4)
            yield Check(f"irradiance at {zp * 1e3:g} mm, K t = {K * t:g} (W/m2)", r.value("I", zp), I_ref[j, i - 1], 1e-4)
        # the background takes its share: the heat it leaves is mu_bg * integral of I
        from scipy.integrate import simpson
        yield Check(f"light absorbed by the background, K t = {K * t:g} (W/m2)", r.integral("mu_bg*I"),
                    mu_bg * simpson(I_ref[:, i - 1], x=z), 1e-4)
        total = simpson((eps * c_ref[:, i - 1] + mu_bg) * I_ref[:, i - 1], x=z) * _einstein(lam)
        yield Check(f"photons absorbed by both, K t = {K * t:g} (mol/(m2 s))", r.integral("photons"), total, 1e-4)


@case("photocure_depth", "Depth of cure against exposure: the working curve", ["beam", "state"],
      "Dose model: a = 1 - exp(-k I0 t exp(-mu z)), so the depth cured to a threshold is Cd = Dp ln(E/Ec) "
      "with Dp = 1/mu, the working curve of Jacobs (Proc. Solid Freeform Fabrication Symp. 1992, 196-211, "
      "eq. (22); see also Kolibaba et al., Addit. Manuf. 84, 104082 (2024)). Rate proportional to "
      "sqrt(I) (steady radical concentration with bimolecular termination: Jakubiak and Rabek, Polimery 45, "
      "659 (2000); Lee, Prud'homme and Aksay, J. Mater. Res. 16, 3536 (2001)): the depth goes with ln(t^2 "
      "I0)/mu, twice the slope in time and the same in irradiance")
def photocure_depth():
    mu, L, I0, gel = 2000.0, 3e-3, 100.0, 0.2          # Dp = 0.5 mm; cured means 20 % conversion here
    G = -math.log(1 - gel)
    kd = G / 50.0                                       # dose model: Ec = G/kd = 50 J/m2
    ks = 0.07 * G                                       # sqrt model: threshold at ks sqrt(I0) t exp(-mu z/2) = G
    times = [2.0, 4.0, 8.0, 16.0]
    zs = np.linspace(0, L, 1201)

    def run(I_lamp, ts):
        return quiet({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 120}, "order": 3,
                      "parameters": {"kd": kd, "ks": ks, "mu": mu},
                      "physics": [{"type": "beam", "I0": I_lamp, "direction": 1, "absorption": "mu"},
                                  {"type": "state", "name": "dose", "field": "a1", "rate": "kd*I*(1-a1)"},
                                  {"type": "state", "name": "radical", "field": "a2", "rate": "ks*sqrt(I)*(1-a2)"}],
                      "study": {"type": "transient", "times": ts, "tol": 1e-6}})

    r = run(I0, times)
    depth = {"a1": [], "a2": []}
    for i, t in enumerate(times, 1):
        r.at(i)
        for f in depth:
            depth[f].append(_crossing(zs, r.value(f, zs.reshape(-1, 1)), gel))
        yield Check(f"dose model: cure depth at {I0 * t:g} J/m2 (m)", depth["a1"][-1],
                    math.log(I0 * t * kd / G) / mu, 5e-5)
        yield Check(f"sqrt model: cure depth after {t:g} s (m)", depth["a2"][-1],
                    2 * math.log(ks * math.sqrt(I0) * t / G) / mu, 5e-5)
    r.at(2)
    for z in (0.0, 0.5e-3, 1.5e-3):
        yield Check(f"dose model: conversion at {z * 1e3:g} mm, 4 s", r.value("a1", z),
                    1 - math.exp(-kd * I0 * math.exp(-mu * z) * 4.0), 1e-4)
        yield Check(f"sqrt model: conversion at {z * 1e3:g} mm, 4 s", r.value("a2", z),
                    1 - math.exp(-ks * math.sqrt(I0) * math.exp(-mu * z / 2) * 4.0), 1e-4)
    lnE = np.log(I0 * np.array(times))
    s1, i1 = np.polyfit(lnE, depth["a1"], 1)
    s2, _ = np.polyfit(lnE, depth["a2"], 1)
    yield Check("dose model: slope of the working curve, Dp (m)", s1, 1 / mu, 1e-5)
    yield Check("dose model: critical exposure Ec from the fit (J/m2)", math.exp(-i1 / s1), G / kd, 5e-5)
    yield Check("sqrt model: slope against ln(exposure) when time is varied (m)", s2, 2 / mu, 1e-5)
    # four times the irradiance for the same time: the dose model cannot tell this from four times the
    # time, the sqrt model can (no reciprocity)
    r4 = run(4 * I0, [4.0])
    r4.at(1)
    for f, gain in (("a1", math.log(4) / mu), ("a2", math.log(4) / mu)):
        d4 = _crossing(zs, r4.value(f, zs.reshape(-1, 1)), gel)
        yield Check(f"{'dose' if f == 'a1' else 'sqrt'} model: depth gained by 4x the irradiance (m)",
                    d4 - depth[f][1], gain, 1e-5)
    yield Check("sqrt model: depth gained by 4x the time instead (m)", depth["a2"][3] - depth["a2"][1],
                2 * math.log(4) / mu, 1e-5)


_FILM = dict(Lf=1e-3, Ls=3e-3, kf=0.2, rhof=1100.0, cpf=1800.0, ks=1.1, rhos=2200.0, cps=800.0, Hr=3.0e5,
             c0=30.0, eps=60.0, mu_bg=300.0, phi=0.3, lam=365e-9, I0=2000.0, kc=0.1, Ea=2.0e4, T0=293.15, h=25.0)


def _film_reference(P, times, n1, n2):
    """A film that cures under light on a substrate, by a method that shares nothing with Concursus:
    vertex-centred finite volumes for heat, Simpson's rule for the optical depth, BDF in time (SciPy).
    Returns the film's node positions and T, c, a, I there at each time. ``n1`` must be even."""
    from scipy.integrate import cumulative_simpson, solve_ivp
    ein, Rg = _einstein(P["lam"]), 8.31446261815324
    xf = np.linspace(0, P["Lf"], n1 + 1)
    x = np.r_[xf, P["Lf"] + np.linspace(0, P["Ls"], n2 + 1)[1:]]
    n, dx = len(x), np.diff(x)
    k_cell = np.r_[np.full(n1, P["kf"]), np.full(n2, P["ks"])]
    c_cell = np.r_[np.full(n1, P["rhof"] * P["cpf"]), np.full(n2, P["rhos"] * P["cps"])]
    cap, w_film = np.zeros(n), np.zeros(n1 + 1)
    cap[:-1] += c_cell * dx / 2
    cap[1:] += c_cell * dx / 2
    w_film[:-1] += dx[:n1] / 2                      # the part of each control volume that lies in the film
    w_film[1:] += dx[:n1] / 2

    def parts(y):
        T = np.r_[y[:n - 1], P["T0"]]               # the far face is held at T0
        c, a = y[n - 1:n + n1], y[n + n1:]
        light = P["I0"] * np.exp(-cumulative_simpson(P["eps"] * c + P["mu_bg"], x=xf, initial=0.0))
        split = P["phi"] * P["eps"] * c * light * ein
        cure = (P["kc"] * np.exp(-P["Ea"] / Rg * (1 / T[:n1 + 1] - 1 / P["T0"]))
                * np.sqrt(np.maximum(split, 0)) * (1 - a))
        return T, c, a, light, split, cure

    def rhs(t, y):
        T, c, a, light, split, cure = parts(y)
        q = -k_cell * np.diff(T) / dx
        dT = np.zeros(n)
        dT[:-1] -= q
        dT[1:] += q
        dT[0] -= P["h"] * (T[0] - P["T0"])
        dT[:n1 + 1] += ((P["eps"] * c + P["mu_bg"]) * light + P["rhof"] * P["Hr"] * cure) * w_film
        return np.r_[(dT / cap)[:-1], -split, cure]

    y0 = np.r_[np.full(n - 1, P["T0"]), np.full(n1 + 1, P["c0"]), np.zeros(n1 + 1)]
    # which unknown feeds which equation, so that the stiff solver can use a sparse factorisation:
    # heat conducts to its neighbours, and the light at a node depends on the initiator at every node
    from scipy.sparse import lil_matrix
    m, i_c, i_a = n1 + 1, n - 1, n + n1
    pattern = lil_matrix((len(y0), len(y0)))
    for i in range(n - 1):
        pattern[i, max(i - 1, 0):min(i + 2, n - 1)] = 1
    for i in range(m):
        for row in (i, i_c + i, i_a + i):
            pattern[row, i_c:i_c + m] = 1
        pattern[i, i_a + i] = pattern[i_a + i, i_a + i] = pattern[i_a + i, i] = 1
    sol = solve_ivp(rhs, [0, max(times)], y0, method="BDF", rtol=1e-9, atol=1e-11, t_eval=times,
                    jac_sparsity=pattern.tocsc())
    return xf, [dict(zip("TcaI", parts(sol.y[:, j])[:4])) for j in range(len(times))]


@case("photocure_film_heat", "Film curing under light on glass: light, bleaching, cure and heat together",
      ["beam", "state", "heat"],
      "Same equations by an independent method of lines (finite volumes for heat, Simpson's rule for the "
      "optical depth, BDF in time, SciPy), extrapolated from two grids; finer grids move it by less than 1e-7")
def photocure_film_heat():
    P = _FILM
    times = [2.0, 6.0, 15.0]
    Lf, T0 = P["Lf"], P["T0"]
    glass = {"k": P["ks"], "rho": P["rhos"], "cp": P["cps"]}
    r = quiet({
        "geometry": {"template": "layered_wall", "params": {"L1": Lf, "L2": 1e-3, "L3": P["Ls"] - 1e-3}},
        "mesh": {"h": 5e-5}, "order": 3, "T_ref": T0,
        "parameters": {k: P[k] for k in ("eps", "phi", "mu_bg", "kc", "Ea", "Hr", "T0")} | {"ein": _einstein(P["lam"])},
        "materials": {"layer1": {"k": P["kf"], "rho": P["rhof"], "cp": P["cpf"]}, "layer2": glass, "layer3": glass},
        "physics": [
            {"type": "state", "name": "initiator", "domains": ["layer1"], "field": "c",
             "rate": "-phi*eps*c*I*ein", "initial": {"c": P["c0"]}},
            {"type": "state", "name": "cure", "domains": ["layer1"], "field": "a",
             "rate": "kc*exp(-Ea/R_gas*(1/T-1/T0))*sqrt(phi*eps*max(c,0)*I*ein)*(1-a)", "initial": {"a": 0}},
            {"type": "beam", "domains": ["layer1"], "I0": P["I0"], "direction": 1, "absorption": "eps*c+mu_bg"},
            {"type": "heat", "per_domain": {"layer1": {"Q": "Q_light + mat.rho*Hr*rate_a"}},
             "boundaries": {"left": {"type": "convection", "h": P["h"], "T_ext": T0},
                            "right": {"type": "temperature", "T": T0}}}],
        # the light is solved once before time starts, so that the state stored at t = 0 already has it
        "study": {"steps": [{"type": "stationary", "physics": ["beam"]},
                            {"type": "transient", "times": times, "tol": 1e-6}]},
        "outputs": {"P_light": {"kind": "integral", "expr": "P_abs", "on": "layer1"},
                    "q_top": {"kind": "inflow", "expr": "T", "on": "left"},
                    "q_back": {"kind": "inflow", "expr": "T", "on": "right"}}})
    _, coarse = _film_reference(P, times, 40, 30)
    _, fine = _film_reference(P, times, 80, 60)

    def ref(j, key, frac):                          # second-order method: Richardson from the two grids
        return (4 * fine[j][key][round(frac * 80)] - coarse[j][key][round(frac * 40)]) / 3

    r.at(0)
    yield Check("irradiance in mid film before any bleaching (W/m2)", r.value("I", Lf / 2),
                P["I0"] * math.exp(-(P["eps"] * P["c0"] + P["mu_bg"]) * Lf / 2), 1e-6)
    for j, t in enumerate(times):
        r.at(j + 1)
        for frac, where in ((0.0, "top of the film"), (0.5, "mid film"), (1.0, "the glass")):
            yield Check(f"temperature rise at {where}, {t:g} s (K)", r.value("T", frac * Lf) - T0,
                        ref(j, "T", frac) - T0, 1e-4)
        for frac in (0.5, 0.9):
            yield Check(f"cure at {frac:g} of the film depth, {t:g} s", r.value("a", frac * Lf), ref(j, "a", frac), 1e-4)
            yield Check(f"initiator at {frac:g} of the film depth, {t:g} s (mol/m3)", r.value("c", frac * Lf),
                        ref(j, "c", frac), 1e-4)
        yield Check(f"irradiance at 0.9 of the film depth, {t:g} s (W/m2)", r.value("I", 0.9 * Lf), ref(j, "I", 0.9), 1e-4)
    b = r.balance()
    yield Check("energy balance gap at the end", b["T"]["gap"], 0.0, 1e-5)
    h, tt = r.history, np.array(r.history["t"])
    supplied = np.trapezoid(h["P_light"], tt) + P["rhof"] * P["Hr"] * r.integral("a", "layer1")
    lost = -np.trapezoid(h["q_top"], tt) - np.trapezoid(h["q_back"], tt)
    stored = r.integral("mat.rho*mat.cp*(T-T0)")
    yield Check("energy balance over the run: (light + reaction - lost - stored) / supplied",
                (supplied - lost - stored) / supplied, 0.0, 1e-4)
