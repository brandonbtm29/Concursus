"""Diffuse light in scattering media (P1 approximation).

Every reference here is the closed-form solution of the P1 (diffusion) equations with Marshak
boundaries, taken from the cited source or derived from its equations, and confirmed apart from
this code with scipy (a boundary-value solve or finite differences). They check that the module solves the P1 model
correctly; how far the P1 model is from full radiative transfer is a separate question, and one
check in ``diffuse_marshak`` puts a number on it.
"""
import math

import numpy as np

from . import Check, case, quiet

SIG = 5.670374419e-8


_solve = quiet


def _line(L, mua, mus, physics, n=40, **more):
    return _solve({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / n}, "order": 3,
                   "materials": {"domain": {"mu_a": mua, "mu_s": mus, "k": 1.0}}, "physics": physics, **more})


@case("diffuse_slab", "Diffuse light through a scattering slab", ["diffuse_light"],
      "Diffusion equation with D = 1/(3(mu_a + mu_s')) and the partial-current boundary G + 2 A D dG/dn = 0 "
      "(Haskell et al., J. Opt. Soc. Am. A 11, 2727, 1994): G = G0 cosh(kx) + b sinh(kx), k = sqrt(mu_a/D)")
def diffuse_slab():
    mua, mus, L, G0, A = 20.0, 480.0, 0.01, 100.0, 2.95
    D = 1 / (3 * (mua + mus))
    k = math.sqrt(mua / D)
    sh, ch = math.sinh(k * L), math.cosh(k * L)
    b = -G0 * (D * k * sh + ch / (2 * A)) / (D * k * ch + sh / (2 * A))
    G = lambda x: G0 * math.cosh(k * x) + b * math.sinh(k * x)
    r = _line(L, mua, mus, [{"type": "diffuse_light", "wavelength": "500[nm]", "boundaries": {
        "left": {"type": "fluence", "G": G0}, "right": {"type": "surface", "A": A}}}])
    for x in (0.002, 0.005, 0.01):
        yield Check(f"fluence rate at x = {x * 1e3:g} mm (W/m2)", r.value("G", x), G(x), 1e-7)
    q_in, q_out = -D * k * b, G(L) / (2 * A)
    yield Check("light entering at the fixed side (W/m2)", r.inflow("G", "left"), q_in, 1e-6)
    yield Check("light leaving the open side (W/m2)", -r.inflow("G", "right"), q_out, 1e-6)
    yield Check("absorbed in the slab (W/m2)", r.integral("Q_rad"), q_in - q_out, 1e-6)
    yield Check("net flux at mid depth (W/m2)", r.value("qradx", L / 2),
                -D * k * (G0 * math.sinh(k * L / 2) + b * math.cosh(k * L / 2)), 1e-5)
    photons = mua * G(0.005) * 500e-9 / (6.62607015e-34 * 299792458.0 * 6.02214076e23)
    yield Check("absorbed photons at mid depth (mol/(m3 s))", r.value("photons_G", 0.005), photons, 1e-7)
    yield Check("light balance gap", r.balance()["G"]["gap"], 0.0, 1e-8)
    # the same slab, warm and emitting to cold black surroundings on both sides (the medium's own
    # temperature is given, 600 K, refractive index 1.5): G = 4 n^2 sigma T^4 (1 - cosh(k xi) / (cosh(k h) + 2 D k sinh(k h)))
    T, h = 600.0, L / 2
    r = _line(L, mua, mus, [{"type": "diffuse_light", "emission": True, "T": T, "index": 1.5, "field": "G_ir",
                             "boundaries": {"left": {"type": "surface"}, "right": {"type": "surface"}}}])
    Eb4 = 4 * 1.5 ** 2 * SIG * T ** 4
    den = math.cosh(k * h) + 2 * D * k * math.sinh(k * h)
    yield Check("emitting slab: fluence rate at the centre (W/m2)", r.value("G_ir", h), Eb4 * (1 - 1 / den), 1e-7)
    yield Check("emitting slab: radiated from one face (W/m2)", -r.inflow("G_ir", "left"),
                Eb4 * (1 - math.cosh(k * h) / den) / 2, 1e-6)
    yield Check("emitting slab: heat lost by the medium (W/m2)", -r.integral("Q_rad_G_ir"),
                Eb4 * (1 - math.cosh(k * h) / den), 1e-6)


@case("diffuse_surface", "Surfaces lit by diffuse light, with a refractive index step", ["diffuse_light"],
      "Partial-current boundary with A = (1+R)/(1-R); R = 0.493 for n = 1.40 against air (Haskell et al., "
      "J. Opt. Soc. Am. A 11, 2727 (1994), table 2, to three digits; the Fresnel integrals give 0.4935). "
      "Slab solution a exp(-kx) + b exp(kx)")
def diffuse_surface():
    mua, mus, L, E = 30.0, 970.0, 0.004, 50.0
    A1, A2 = (1 + 0.493) / (1 - 0.493), 3.0          # index step on the lit side; a grey wall of emissivity 0.5 behind
    D = 1 / (3 * (mua + mus))
    k = math.sqrt(mua / D)
    em, ep = math.exp(-k * L), math.exp(k * L)
    M = np.array([[-D * k - 1 / (2 * A1), D * k - 1 / (2 * A1)],
                  [D * k * em - em / (2 * A2), -D * k * ep - ep / (2 * A2)]])
    a, b = np.linalg.solve(M, [-4 * E / (2 * A1), 0.0])
    G = lambda x: a * math.exp(-k * x) + b * math.exp(k * x)
    r = _line(L, mua, mus, [{"type": "diffuse_light", "boundaries": {
        "left": {"type": "surface", "A": A1, "incident": E},
        "right": {"type": "surface", "emissivity": 0.5}}}])
    for x in (0.0, 0.001, 0.004):
        yield Check(f"fluence rate at x = {x * 1e3:g} mm (W/m2)", r.value("G", x), G(x), 1e-7)
    q_in, q_out = (4 * E - G(0)) / (2 * A1), G(L) / (2 * A2)
    yield Check("net light entering the lit surface (W/m2)", r.inflow("G", "left"), q_in, 1e-6)
    yield Check("light taken by the wall behind (W/m2)", -r.inflow("G", "right"), q_out, 1e-6)
    yield Check("absorbed in the slab (W/m2)", r.integral("P_abs_G"), q_in - q_out, 1e-6)
    # a net flux prescribed on the left instead: -D G'(0) = q
    q = 12.0
    M[0] = [D * k, -D * k]
    a, b = np.linalg.solve(M, [q, 0.0])
    r = _line(L, mua, mus, [{"type": "diffuse_light", "boundaries": {
        "left": {"type": "flux", "q": q}, "right": {"type": "surface", "emissivity": 0.5}}}])
    yield Check("prescribed flux: fluence rate at the lit side (W/m2)", r.value("G", 0.0), G(0.0), 1e-7)
    yield Check("prescribed flux: light reaching the wall (W/m2)", -r.inflow("G", "right"), G(L) / (2 * A2), 1e-6)


@case("diffuse_layers", "Diffuse light through three layers", ["diffuse_light"],
      "Diffusion equation in each layer, a exp(-kx) + b exp(kx), joined by continuous fluence rate and flux "
      "(Haskell et al. 1994 for the equation and the surfaces); the six constants from a linear solve")
def diffuse_layers():
    Ls, mua, mus, E, A1 = (0.001, 0.003, 0.002), (5.0, 80.0, 20.0), (2000.0, 500.0, 1200.0), 100.0, 2.948
    D = [1 / (3 * (a + s)) for a, s in zip(mua, mus)]
    k = [math.sqrt(a / d) for a, d in zip(mua, D)]
    x0 = [0.0, Ls[0], Ls[0] + Ls[1]]
    xe = x0[1:] + [sum(Ls)]
    # layer i: a_i exp(-k_i (x - x0_i)) + b_i exp(k_i (x - xe_i)), scaled so that nothing overflows
    val = lambda i, x: (math.exp(-k[i] * (x - x0[i])), math.exp(k[i] * (x - xe[i])))
    flux = lambda i, x: (D[i] * k[i] * math.exp(-k[i] * (x - x0[i])), -D[i] * k[i] * math.exp(k[i] * (x - xe[i])))
    M, rhs = np.zeros((6, 6)), np.zeros(6)
    v, f = val(0, 0.0), flux(0, 0.0)                    # lit surface: flux in = (4E - G)/(2 A1)
    M[0, 0:2] = [f[0] + v[0] / (2 * A1), f[1] + v[1] / (2 * A1)]
    rhs[0] = 4 * E / (2 * A1)
    for j in (0, 1):                                    # interfaces
        xi = xe[j]
        M[1 + 2 * j, 2 * j:2 * j + 4] = [*val(j, xi), *(-w for w in val(j + 1, xi))]
        M[2 + 2 * j, 2 * j:2 * j + 4] = [*flux(j, xi), *(-w for w in flux(j + 1, xi))]
    v, f = val(2, xe[2]), flux(2, xe[2])                # far surface, open: flux out = G/2
    M[5, 4:6] = [f[0] - v[0] / 2, f[1] - v[1] / 2]
    c = np.linalg.solve(M, rhs)
    layer = lambda x: 0 if x < x0[1] else (1 if x < x0[2] else 2)
    G = lambda x: float(np.dot(c[2 * layer(x):2 * layer(x) + 2], val(layer(x), x)))
    r = _solve({"geometry": {"template": "layered_wall", "params": {"L1": Ls[0], "L2": Ls[1], "L3": Ls[2]}},
                "mesh": {"h": 5e-5}, "order": 3,
                "materials": {f"layer{i + 1}": {"mu_a": mua[i], "mu_s": mus[i]} for i in range(3)},
                "physics": [{"type": "diffuse_light", "boundaries": {
                    "left": {"type": "surface", "A": A1, "incident": E}, "right": {"type": "surface"}}}]})
    for x in (0.0, 0.0005, 0.002, 0.005, 0.006):
        yield Check(f"fluence rate at x = {x * 1e3:g} mm (W/m2)", r.value("G", x), G(x), 1e-7)
    for i in range(3):
        a, b = c[2 * i:2 * i + 2]
        absorbed = mua[i] / k[i] * (a * (1 - math.exp(-k[i] * Ls[i])) + b * (1 - math.exp(-k[i] * Ls[i])))
        yield Check(f"absorbed in layer {i + 1} (W/m2)", r.integral("Q_rad", f"layer{i + 1}"), absorbed, 1e-7)
    yield Check("light leaving the far side (W/m2)", -r.inflow("G", "right"), G(xe[2] - 1e-15) / 2, 1e-6)
    yield Check("light balance gap", r.balance()["G"]["gap"], 0.0, 1e-8)


@case("diffuse_point_source", "Small light source inside a scattering sphere", ["diffuse_light"],
      "Point source in an infinite medium, G = P exp(-k r)/(4 pi D r), the Green's function of the "
      "diffusion equation (Haskell et al., J. Opt. Soc. Am. A 11, 2727 (1994), sec. 2.2, at zero "
      "frequency), with the exact factors for a source of finite radius and a sphere of finite size")
def diffuse_point_source():
    mua, mus, a, Ro, P = 10.0, 990.0, 0.001, 0.03, 1.0
    D = 1 / (3 * (mua + mus))
    k = math.sqrt(mua / D)
    S0 = P / (4 / 3 * math.pi * a ** 3)
    # inside the source: S0/mu_a + c3 sinh(kr)/r; outside: (c1 exp(-kr) + c2 exp(kr))/r; G and dG/dr continuous
    f = lambda x: np.array([math.exp(-k * x) / x, math.exp(k * x) / x, math.sinh(k * x) / x])
    df = lambda x: np.array([-(k * x + 1) * math.exp(-k * x) / x ** 2, (k * x - 1) * math.exp(k * x) / x ** 2,
                             (k * x * math.cosh(k * x) - math.sinh(k * x)) / x ** 2])
    M = np.array([[f(a)[0], f(a)[1], -f(a)[2]], [df(a)[0], df(a)[1], -df(a)[2]],
                  [-D * df(Ro)[0] - f(Ro)[0] / 2, -D * df(Ro)[1] - f(Ro)[1] / 2, 0.0]])
    c1, c2, c3 = np.linalg.solve(M, [S0 / mua, 0.0, 0.0])
    G = lambda x: S0 / mua + c3 * math.sinh(k * x) / x if x < a else (c1 * math.exp(-k * x) + c2 * math.exp(k * x)) / x
    r = _solve({"geometry": {"template": "coated_sphere", "params": {"R": a, "tc": Ro - a}},
                "mesh": {"h": 0.002, "refine": {"core": 0.00025, "interface": 0.00025}}, "order": 3,
                "materials": {"all": {"mu_a": mua, "mu_s": mus}},
                "physics": [{"type": "diffuse_light", "per_domain": {"core": {"source": S0}},
                             "boundaries": {"surface": {"type": "surface"}}}]})
    for rr in (0.0005, 0.003, 0.01, 0.02):
        got = np.mean([r.value("G", [rr * math.sin(t), rr * math.cos(t)]) for t in (0.4, 1.3, 2.4)])
        yield Check(f"fluence rate at r = {rr * 1e3:g} mm (W/m2)", got, G(rr), 5e-4)
    form = 3 * (k * a * math.cosh(k * a) - math.sinh(k * a)) / (k * a) ** 3     # 1.003: the source is not a point
    yield Check("at r = 3 mm against the infinite-medium point source (W/m2)", r.value("G", [0.003, 0.0]),
                form * P * math.exp(-k * 0.003) / (4 * math.pi * D * 0.003), 1e-3)
    out = G(Ro) / 2 * 4 * math.pi * Ro ** 2
    yield Check("power leaving the sphere (W)", -r.inflow("G", "surface"), out, 1e-3)
    yield Check("power absorbed (W)", r.integral("Q_rad"), P - out, 1e-4)      # the meshed source ball is 1e-5 too big
    yield Check("light balance gap", r.balance()["G"]["gap"], 0.0, 1e-8)


@case("diffuse_marshak", "Radiation between two plates through a scattering medium", ["diffuse_light"],
      "P1 with Marshak boundaries, radiative equilibrium: q = n^2 sigma (T1^4 - T2^4)/(3 tau/4 + 1/e1 + "
      "1/e2 - 1), which follows from the P1 equations and wall condition as printed in the ANSYS Fluent "
      "Theory Guide, eqs. 5.3-2 to 5.3-6 and 5.3-21 (also in Modest, Radiative Heat Transfer; from memory, "
      "not re-read). Exact transfer for black plates at tau = 1: 0.553406, computed for this project by "
      "three separate transport solutions that agree to 2e-6")
def diffuse_marshak():
    # In radiative equilibrium a medium emits what it absorbs, so for the light it behaves as a pure
    # scatterer with the same extinction: mu_a = 0 here, and its temperature follows from G = 4 sigma T^4.
    T1, T2, L = 1000.0, 500.0, 0.1
    dE = SIG * (T1 ** 4 - T2 ** 4)
    for e1, e2, beta, n in ((1.0, 1.0, 10.0, 1.0), (0.8, 0.5, 50.0, 1.5)):
        tau, s4 = beta * L, 4 * n * n * SIG
        r = _line(L, 0.0, beta, [{"type": "diffuse_light", "index": n, "boundaries": {
            "left": {"type": "surface", "emissivity": e1, "T_wall": T1},
            "right": {"type": "surface", "emissivity": e2, "T_wall": T2}}}])
        q = n * n * dE / (0.75 * tau + 1 / e1 + 1 / e2 - 1)
        name = f"optical thickness {tau:g}, emissivities {e1:g} and {e2:g}" + (f", index {n:g}" if n != 1 else "")
        yield Check(f"{name}: heat flux (W/m2)", r.inflow("G", "left"), q, 1e-8)
        yield Check(f"{name}: flux arriving at the cold plate (W/m2)", -r.inflow("G", "right"), q, 1e-8)
        # temperature jump at the hot wall: G(0) = 4 sigma T1^4 - 2 (2 - e1)/e1 q, then linear in between
        G0 = s4 * T1 ** 4 - 2 * (2 - e1) / e1 * q
        T_mid = ((G0 - 3 * beta * q * L / 2) / s4) ** 0.25
        yield Check(f"{name}: medium temperature next to the hot plate (K)",
                    (r.value("G", 0.0) / s4) ** 0.25, (G0 / s4) ** 0.25, 1e-9)
        yield Check(f"{name}: medium temperature at mid gap (K)",
                    (r.value("G", L / 2) / s4) ** 0.25, T_mid, 1e-9)
        if e1 == e2 == 1.0:
            yield Check("black plates, optical thickness 1: flux over sigma (T1^4 - T2^4), against exact "
                        "transfer (P1 is 3.3 % high)", r.inflow("G", "left") / dE, 0.553406, 0.04)


@case("diffuse_beam_source", "Beam scattered into diffuse light in a turbid slab", ["beam", "diffuse_light"],
      "Diffusion equation with the scattered beam as source, S = mu_s' I0 exp(-(mu_a + mu_s') x), and "
      "partial-current boundaries: the one-dimensional model of Farrell and Patterson, J. Biomed. Opt. 6, "
      "468 (2001); boundaries after Haskell et al., J. Opt. Soc. Am. A 11, 2727 (1994). Particular solution "
      "mu_s' I0 exp(-mu_t x)/(mu_a - D mu_t^2) plus exp(+-kx)")
def diffuse_beam_source():
    mua, mus, L, I0 = 50.0, 450.0, 0.01, 1000.0
    D, mt = 1 / (3 * (mua + mus)), mua + mus
    k = math.sqrt(mua / D)
    C = mus * I0 / (mua - D * mt * mt)
    em, ep, et = math.exp(-k * L), math.exp(k * L), math.exp(-mt * L)
    M = np.array([[-D * k - 0.5, D * k - 0.5], [D * k * em - em / 2, -D * k * ep - ep / 2]])
    a, b = np.linalg.solve(M, [D * mt * C + C / 2, -D * mt * C * et + C * et / 2])
    G = lambda x: a * math.exp(-k * x) + b * math.exp(k * x) + C * math.exp(-mt * x)
    r = _line(L, mua, mus, [
        {"type": "beam", "I0": I0, "direction": 1, "scattering": "mat.mu_s"},
        {"type": "diffuse_light", "source": "mat.mu_s*I",
         "boundaries": {"left": {"type": "surface"}, "right": {"type": "surface"}}}], n=100)
    for x in (0.0, 0.0025, 0.01):
        yield Check(f"diffuse fluence rate at x = {x * 1e3:g} mm (W/m2)", r.value("G", x), G(x), 1e-6)
    yield Check("total fluence rate at 2.5 mm, beam plus diffuse (W/m2)", r.value("G + I", 0.0025),
                G(0.0025) + I0 * math.exp(-mt * 0.0025), 1e-6)
    back, fwd = G(0) / 2, G(L) / 2
    yield Check("diffuse light sent back out of the lit face (W/m2)", -r.inflow("G", "left"), back, 1e-6)
    yield Check("diffuse light leaving the far face (W/m2)", -r.inflow("G", "right"), fwd, 1e-6)
    scattered = I0 * mus / mt * (1 - et)
    yield Check("power handed from the beam to the diffuse field (W/m2)", r.integral("mat.mu_s*I"), scattered, 1e-7)
    absorbed = r.integral("P_abs") + r.integral("P_abs_G")
    yield Check("absorbed from beam and diffuse light together (W/m2)", absorbed,
                I0 * mua / mt * (1 - et) + scattered - back - fwd, 1e-6)
    through = -r.inflow("tau", "right")
    yield Check("beam left at the far face (W/m2)", through, I0 * et, 1e-9)
    yield Check("all light accounted for: absorbed + leaving, over entering",
                (absorbed + through - r.inflow("G", "left") - r.inflow("G", "right")) / I0, 1.0, 1e-7)


@case("diffuse_emission", "Heated slab that cools by radiation alone", ["heat", "diffuse_light"],
      "P1 with emission, uniform heating Q between cold walls and no conduction: G = 2 A Q h + Q (h^2 - "
      "x^2)/(2 D), 4 sigma T^4 = G + Q/mu_a, derived from the P1 equations and the Marshak wall condition "
      "(ANSYS Fluent Theory Guide, eqs. 5.3-2 to 5.3-6 and 5.3-21). Inside, T^4 follows the Rosseland "
      "conductivity 16 sigma T^3/(3 beta) (same guide, eq. 5.3-26). With conduction there is no closed "
      "form: the reference is a SciPy boundary value solve of the same two equations, which a second, "
      "separately written solve reproduces to 2e-11")
def diffuse_emission():
    mua, mus, h, Q0, e = 50.0, 150.0, 0.025, 1.0e6, 0.7
    D, A = 1 / (3 * (mua + mus)), (2 - e) / e
    G = lambda xi: 2 * A * Q0 * h + Q0 / (2 * D) * (h * h - xi * xi)
    T = lambda xi: ((G(xi) + Q0 / mua) / (4 * SIG)) ** 0.25
    wall = {"type": "surface", "emissivity": e}
    # conduction is made negligible (k = 1e-9 W/(m K)): the heat equation then says absorbed + Q0 = emitted
    r = _solve({"geometry": {"template": "line", "params": {"L": 2 * h}}, "mesh": {"h": h / 25}, "order": 3,
                "materials": {"domain": {"mu_a": mua, "mu_s": mus, "k": 1e-9}}, "parameters": {"Q0": Q0},
                "physics": [{"type": "heat", "Q": "Q0 + Q_rad"},
                            {"type": "diffuse_light", "emission": True, "boundaries": {"left": wall, "right": wall}}]})
    for xi in (0.0, 0.015, 0.025):
        yield Check(f"temperature {xi * 1e3:g} mm from the centre (K)", r.value("T", h + xi), T(xi), 1e-5)
        yield Check(f"fluence rate {xi * 1e3:g} mm from the centre (W/m2)", r.value("G", h + xi), G(xi), 1e-6)
    yield Check("radiated from each face (W/m2)", -r.inflow("G", "right"), Q0 * h, 1e-7)
    rosseland = 3 * (mua + mus) * Q0 * h * h / (8 * SIG)
    yield Check("T^4 at the centre minus T^4 at the edge, against Rosseland conduction (K^4)",
                r.value("T", h) ** 4 - r.value("T", 2 * h) ** 4, rosseland, 1e-5)
    yield Check("heat lost by the medium equals the heating (W/m2)", -r.integral("Q_rad"), 2 * Q0 * h, 1e-7)
    # With real conduction there is no closed form. The reference is the same pair of equations (conduction
    # with the radiative source, P1 with emission, black walls at fixed temperatures) solved by scipy alone.
    from scipy.integrate import solve_bvp
    mua, L, T1, T2, k = 100.0, 0.01, 1000.0, 500.0, 0.2268        # optical thickness 1, k beta/(4 sigma T1^3) = 0.1
    D = 1 / (3 * mua)
    rhs = lambda x, y: np.vstack([y[1], -mua * (y[2] - 4 * SIG * y[0] ** 4) / k,
                                  y[3], mua * (y[2] - 4 * SIG * y[0] ** 4) / D])
    ends = lambda ya, yb: [ya[0] - T1, yb[0] - T2, D * ya[3] - (ya[2] - 4 * SIG * T1 ** 4) / 2,
                           -D * yb[3] - (yb[2] - 4 * SIG * T2 ** 4) / 2]
    x = np.linspace(0, L, 41)
    start = np.vstack([T1 + (T2 - T1) * x / L, np.full_like(x, (T2 - T1) / L),
                       np.full_like(x, 2 * SIG * (T1 ** 4 + T2 ** 4)), 0 * x])
    ref = solve_bvp(rhs, ends, x, start, tol=1e-7, max_nodes=20000)
    if not ref.success:
        raise RuntimeError("the scipy reference solution did not converge")
    r = _solve({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 60}, "order": 3,
                "materials": {"domain": {"mu_a": mua, "mu_s": 0.0, "k": k}},
                "physics": [{"type": "heat", "Q": "Q_rad", "boundaries": {
                                "left": {"type": "temperature", "T": T1}, "right": {"type": "temperature", "T": T2}}},
                            {"type": "diffuse_light", "emission": True, "boundaries": {
                                "left": {"type": "surface", "T_wall": T1}, "right": {"type": "surface", "T_wall": T2}}}]})
    yield Check("with conduction: temperature at mid gap, against a scipy solution (K)", r.value("T", L / 2),
                float(ref.sol(L / 2)[0]), 1e-6)
    yield Check("with conduction: conducted heat at the hot wall (W/m2)", r.inflow("T", "left"),
                float(-k * ref.sol(0)[1]), 1e-6)
    yield Check("with conduction: radiated heat at the hot wall (W/m2)", r.inflow("G", "left"),
                float(-D * ref.sol(0)[3]), 1e-6)
    yield Check("with conduction: total heat flux is the same at both walls (ratio)",
                (r.inflow("T", "left") + r.inflow("G", "left")) / -(r.inflow("T", "right") + r.inflow("G", "right")),
                1.0, 1e-8)
