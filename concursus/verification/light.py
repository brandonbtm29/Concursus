"""Light beams: absorption along the path, and the heat it leaves."""
import math

import numpy as np

from . import Check, case, quiet

# CODATA 2018 (exact in the SI since 2019), written out here so the photon check does not lean on the module
H_PLANCK, C_LIGHT, N_AVOGADRO = 6.62607015e-34, 299792458.0, 6.02214076e23


def _line(L):
    return {"template": "line", "params": {"L": L}}


@case("beam_slab", "Beam through a slab and through three layers", ["beam"],
      "Beer-Lambert law: I = (1 - R) I0 exp(-sum mu_i d_i); absorbed in a layer = I in - I out")
def beam_slab():
    L, mu, I0, R = 5e-3, 400.0, 2.0e4, 0.08
    Ie = (1 - R) * I0
    spec = {"geometry": _line(L), "mesh": {"h": 1e-4}, "materials": {"domain": {"mu_a": mu}},
            "physics": [{"type": "beam", "I0": I0, "direction": 1, "reflectance": R}]}
    r = quiet(spec)
    x = 2e-3
    yield Check("optical depth at 2 mm", r.value("tau", x), mu * x, 1e-10)
    yield Check("irradiance at 2 mm (W/m2)", r.value("I", x), Ie * math.exp(-mu * x), 1e-10)
    yield Check("absorbed in the slab (W/m2)", r.integral("P_abs"), Ie * (1 - math.exp(-mu * L)), 1e-8)
    # in 1D a boundary value is read a hair inside the model, which costs about 2e-10
    yield Check("power entering on the left (W/m2)", r.inflow("tau", "left"), Ie, 1e-8)
    yield Check("power leaving on the right (W/m2)", -r.inflow("tau", "right"), Ie * math.exp(-mu * L), 1e-8)
    yield Check("light accounted for (gap)", r.balance()["tau"]["gap"], 0.0, 1e-8)
    spec["physics"][0]["direction"] = -3        # travelling the other way; the length of the direction is ignored
    r = quiet(spec)
    yield Check("reversed beam: irradiance at 2 mm (W/m2)", r.value("I", x), Ie * math.exp(-mu * (L - x)), 1e-10)
    yield Check("reversed beam: power entering on the right (W/m2)", r.inflow("tau", "right"), Ie, 1e-8)
    # three layers, the middle one strongly absorbing and meshed to resolve its absorption depth
    d, mus = (2e-3, 0.4e-3, 1e-3), (500.0, 2.0e4, 50.0)
    r = quiet({"geometry": {"template": "layered_wall", "params": {"L1": d[0], "L2": d[1], "L3": d[2]}},
               "mesh": {"h": 1e-4, "refine": {"layer2": 4e-6}}, "order": 3,
               "materials": {f"layer{i + 1}": {"mu_a": m} for i, m in enumerate(mus)},
               "physics": [{"type": "beam", "I0": I0, "direction": 1, "reflectance": R}]})
    tau = np.cumsum([0.0] + [m * t for m, t in zip(mus, d)])
    yield Check("layers: optical depth at the far side", r.value("tau", sum(d)), tau[3], 1e-10)
    yield Check("layers: irradiance inside the middle layer (W/m2)", r.value("I", d[0] + 1e-4),
                Ie * math.exp(-tau[1] - mus[1] * 1e-4), 1e-9)
    for i in range(3):
        yield Check(f"layers: absorbed in layer {i + 1} (W/m2)", r.integral("P_abs", f"layer{i + 1}"),
                    Ie * (math.exp(-tau[i]) - math.exp(-tau[i + 1])), 1e-7)


def _path_2d(x, y, W, H, s, c):
    """Distance travelled inside a rectangle by a ray heading (s, -c) that passes through (x, y)."""
    return min((H - y) / c, x / s)


@case("beam_oblique", "Beam crossing a block at an angle, in 2D and 3D", ["beam"],
      "tau = mu x (path length from the face where the ray entered). Absorbed power by numerical integration: "
      "in 2D of mu I0 exp(-tau) over the block, in 3D of I0 |e.n| (1 - exp(-mu chord)) over the lit faces")
def beam_oblique():
    from scipy import integrate
    W, H, mu, I0 = 0.02, 0.01, 150.0, 1000.0
    th = math.radians(30)
    s, c = math.sin(th), math.cos(th)
    r = quiet({"geometry": {"template": "rectangle", "params": {"W": W, "H": H}}, "mesh": {"h": 5e-4}, "order": 3,
               "materials": {"domain": {"mu_a": mu}},
               "physics": [{"type": "beam", "I0": I0, "direction": [7 * s, -7 * c]}]})
    # tau has a kink along the ray from the corner (0, H), where the rays from the top meet those from the
    # side. The elements cannot hold a kink and ripple for a few elements around it (up to 1e-2 in tau on this
    # mesh), so the points are taken at least 2 mm to either side of it.
    for x, y in ((0.004, 0.008), (0.012, 0.002), (0.018, 0.006), (0.001, 0.001), (0.002, 0.0005)):
        yield Check(f"2D: optical depth at ({x * 1e3:g}, {y * 1e3:g}) mm", r.value("tau", [x, y]),
                    mu * _path_2d(x, y, W, H, s, c), 1e-5)
    ref = integrate.dblquad(lambda y, x: mu * I0 * math.exp(-mu * _path_2d(x, y, W, H, s, c)), 0, W, 0, H,
                            epsabs=0, epsrel=1e-10)[0]
    yield Check("2D: absorbed power (W/m)", r.integral("P_abs"), ref, 1e-5)
    flows = r.balance()["tau"]["flows"]
    yield Check("2D: power entering through the top (W/m)", flows["top"], I0 * W * c, 2e-5)
    yield Check("2D: power entering through the side (W/m)", flows["left"], I0 * H * s, 2e-5)
    yield Check("2D: light accounted for (gap)", r.balance()["tau"]["gap"], 0.0, 1e-5)
    # 3D: a box lit through its top and two of its sides. The mesh is coarse (2.5 mm, order 2), and the ripple
    # around the three kink surfaces is then a few percent of tau within two elements of them: the points are
    # further away than that, and the totals do not feel it.
    Lx, Ly, Lz = 0.02, 0.015, 0.01
    e = np.array([2.0, 1.0, -2.0]) / 3
    r = quiet({"geometry": {"template": "box", "params": {"Lx": Lx, "Ly": Ly, "Lz": Lz}}, "mesh": {"h": 2.5e-3},
               "order": 2, "materials": {"domain": {"mu_a": mu}},
               "physics": [{"type": "beam", "I0": I0, "direction": [2, 1, -2]}]})

    def path(x, y, z):
        return min(x / e[0], y / e[1], (Lz - z) / -e[2])

    def chord(x, y, z):         # from a point on a lit face to where that ray leaves the box
        return min((Lx - x) / e[0], (Ly - y) / e[1], z / -e[2])
    for p, how, tol in (((0.015, 0.012, 0.008), "top", 2e-3), ((0.012, 0.009, 0.005), "top", 2e-3),
                        ((0.003, 0.012, 0.001), "side", 1e-2), ((0.016, 0.0015, 0.001), "front", 1e-2)):
        yield Check("3D: optical depth at ({:g}, {:g}, {:g}) mm, lit through the {}".format(*(1e3 * v for v in p), how),
                    r.value("tau", list(p)), mu * path(*p), tol)

    def lit(f, a, b):
        return integrate.dblquad(lambda v, u: 1 - math.exp(-mu * chord(*f(u, v))), 0, a, 0, b, epsabs=0, epsrel=1e-9)[0]
    ref = I0 * (-e[2] * lit(lambda x, y: (x, y, Lz), Lx, Ly) + e[0] * lit(lambda y, z: (0.0, y, z), Ly, Lz)
                + e[1] * lit(lambda x, z: (x, 0.0, z), Lx, Lz))
    yield Check("3D: absorbed power (W)", r.integral("P_abs"), ref, 1e-3)
    yield Check("3D: power entering through the top (W)", r.inflow("tau", "top"), I0 * Lx * Ly * -e[2], 5e-4)
    yield Check("3D: power entering through the side (W)", r.inflow("tau", "left"), I0 * Ly * Lz * e[0], 5e-4)
    yield Check("3D: light accounted for (gap)", r.balance()["tau"]["gap"], 0.0, 1e-3)


@case("beam_gaussian_axi", "Gaussian beam along the axis of a cylinder", ["beam"],
      "Power of a Gaussian inside radius R: I00 (pi w0^2 / 2)(1 - exp(-2 R^2/w0^2)); absorbed fraction "
      "1 - exp(-mu L); with mu varying in r and z, tau = integral of mu along the ray")
def beam_gaussian_axi():
    from scipy import integrate
    R, L, w0, I00, mu = 3e-3, 4e-3, 2e-3, 5.0e4, 600.0
    geo = {"template": "cylinder_axi", "params": {"R": R, "L": L}}
    prof = "I00*exp(-2*(r/w0)^2)"
    r = quiet({"geometry": geo, "mesh": {"h": 2.5e-4}, "order": 3, "parameters": {"I00": I00, "w0": w0},
               "materials": {"domain": {"mu_a": mu}},
               "physics": [{"type": "beam", "I0": prof, "direction": [0, 1]}]})
    P = I00 * math.pi * w0 ** 2 / 2 * (1 - math.exp(-2 * R * R / w0 ** 2))
    yield Check("power entering (W)", r.inflow("tau", "inlet"), P, 1e-7)
    yield Check("absorbed power (W)", r.integral("P_abs"), P * (1 - math.exp(-mu * L)), 1e-6)
    yield Check("power leaving at the far end (W)", -r.inflow("tau", "outlet"), P * math.exp(-mu * L), 1e-6)
    yield Check("irradiance at r = 1 mm, z = 2 mm (W/m2)", r.value("I", [1e-3, 2e-3]),
                I00 * math.exp(-2 * (1e-3 / w0) ** 2 - mu * 2e-3), 1e-8)
    yield Check("light accounted for (gap)", r.balance()["tau"]["gap"], 0.0, 1e-6)
    # absorption that grows along the beam and towards the wall
    b, g = 1.5, 0.8
    r = quiet({"geometry": geo, "mesh": {"h": 2.5e-4}, "order": 3,
               "parameters": {"I00": I00, "w0": w0, "mu0": mu, "b": b, "g": g, "R0": R, "L0": L},
               "physics": [{"type": "beam", "I0": prof, "direction": [0, 1],
                            "absorption": "mu0*(1+b*z/L0)*(1+g*r/R0)"}]})

    def tau(rr, z):
        return mu * (1 + g * rr / R) * (z + b * z * z / (2 * L))
    yield Check("varying absorption: optical depth at r = 2 mm, z = 3 mm", r.value("tau", [2e-3, 3e-3]),
                tau(2e-3, 3e-3), 1e-8)
    ref = integrate.quad(lambda rr: 2 * math.pi * rr * I00 * math.exp(-2 * (rr / w0) ** 2)
                         * (1 - math.exp(-tau(rr, L))), 0, R, epsabs=0, epsrel=1e-12)[0]
    yield Check("varying absorption: absorbed power (W)", r.integral("P_abs"), ref, 1e-6)


@case("beam_point_source", "Light spreading from a line source and from a point source", ["beam"],
      "Inverse-distance and inverse-square spreading with absorption: I = P exp(-mu (r - Ri))/(2 pi r) per "
      "length in 2D, I = P exp(-mu (rho - Ri))/(4 pi rho^2) in 3D; absorbed = P (1 - exp(-mu (Ro - Ri)))")
def beam_point_source():
    Ri, Ro, mu, P = 0.01, 0.03, 60.0, 40.0
    frac = 1 - math.exp(-mu * (Ro - Ri))
    r = quiet({"geometry": {"template": "annulus", "params": {"Ri": Ri, "Ro": Ro}}, "mesh": {"h": 1.5e-3}, "order": 3,
               "parameters": {"P": P}, "materials": {"domain": {"mu_a": mu}},
               "physics": [{"type": "beam", "I0": "P/(2*pi*sqrt(x^2+y^2))", "direction": ["x", "y"]}]})
    for rr, ang in ((0.015, 0.3), (0.025, 2.0)):
        p = [rr * math.cos(ang), rr * math.sin(ang)]
        yield Check(f"line source: irradiance at r = {rr * 1e3:g} mm (W/m2)", r.value("I", p),
                    P * math.exp(-mu * (rr - Ri)) / (2 * math.pi * rr), 2e-5)
    yield Check("line source: power entering at the inner radius (W/m)", r.inflow("tau", "inner"), P, 1e-6)
    yield Check("line source: absorbed power (W/m)", r.integral("P_abs"), P * frac, 2e-5)
    yield Check("line source: power leaving at the outer radius (W/m)", -r.inflow("tau", "outer"), P * (1 - frac), 5e-5)
    # a spherical shell, drawn as half a ring in the r-z plane
    r = quiet({"geometry": {"dim": 2, "axisymmetric": True, "params": {"Ri": Ri, "Ro": Ro}, "shapes": [
                   {"kind": "circle", "r": "Ro", "boundary": "outer"},
                   {"kind": "circle", "r": "Ri", "op": "cut", "boundary": "inner"},
                   {"kind": "rectangle", "x": "-Ro", "y": "-Ro", "w": "Ro", "h": "2*Ro", "op": "cut"}]},
               "mesh": {"h": 1.5e-3}, "order": 3, "parameters": {"P": P}, "materials": {"domain": {"mu_a": mu}},
               "physics": [{"type": "beam", "I0": "P/(4*pi*(r^2+z^2))", "direction": ["r", "z"]}]})
    rho, ang = 0.02, 0.7
    yield Check("point source: irradiance at 20 mm (W/m2)", r.value("I", [rho * math.sin(ang), rho * math.cos(ang)]),
                P * math.exp(-mu * (rho - Ri)) / (4 * math.pi * rho ** 2), 2e-5)
    yield Check("point source: power entering at the inner radius (W)", r.inflow("tau", "inner"), P, 1e-6)
    yield Check("point source: absorbed power (W)", r.integral("P_abs"), P * frac, 2e-5)
    yield Check("point source: light accounted for (gap)", r.balance()["tau"]["gap"], 0.0, 5e-5)


@case("beam_heating_steady", "Slab heated by the light it absorbs", ["beam", "heat"],
      "k T'' = -mu I exp(-mu x) integrated twice, with convection on the lit face and a fixed temperature "
      "on the other; the heat out of the two faces equals the light absorbed")
def beam_heating_steady():
    L, k, mu, I0, R, h, Te, TR = 8e-3, 0.25, 500.0, 3.0e4, 0.05, 40.0, 293.15, 310.0
    Ie = (1 - R) * I0
    # T = -(Ie/(k mu)) exp(-mu x) + A x + B;  k T'(0) = h (T(0) - Te);  T(L) = TR
    # B = TR + (Ie/(k mu)) exp(-mu L) - A L, put into the first condition:
    A = (h * (TR + Ie / (k * mu) * (math.exp(-mu * L) - 1) - Te) - Ie) / (k + h * L)
    B = TR + Ie / (k * mu) * math.exp(-mu * L) - A * L

    def T(x):
        return -Ie / (k * mu) * math.exp(-mu * x) + A * x + B
    r = quiet({"geometry": _line(L), "mesh": {"h": 1e-4}, "order": 3,
               "materials": {"domain": {"k": k, "mu_a": mu}},
               "physics": [{"type": "beam", "I0": I0, "direction": 1, "reflectance": R},
                           {"type": "heat", "Q": "Q_light", "boundaries": {
                               "left": {"type": "convection", "h": h, "T_ext": Te},
                               "right": {"type": "temperature", "T": TR}}}]})
    for x in (0.0, 1e-3, 4e-3):
        yield Check(f"temperature at {x * 1e3:g} mm (K)", r.value("T", x), T(x), 1e-9)
    absorbed = Ie * (1 - math.exp(-mu * L))
    out_left, out_right = h * (T(0) - Te), -k * (Ie / k * math.exp(-mu * L) + A)
    yield Check("heat flow out of the lit face (W/m2)", -r.inflow("T", "left"), out_left, 1e-7)
    yield Check("heat flow out of the far face (W/m2)", -r.inflow("T", "right"), out_right, 1e-7)
    yield Check("heat out of both faces / light absorbed", -(r.inflow("T", "left") + r.inflow("T", "right")) / absorbed,
                1.0, 1e-8)
    yield Check("energy balance gap", r.balance()["T"]["gap"], 0.0, 1e-9)


def _rise_exponential(z, t, I, mu, k, kappa):
    """Temperature rise in a half-space heated at the rate mu I exp(-mu z), surface insulated."""
    from scipy.special import erfc, erfcx
    s = math.sqrt(kappa * t)
    u = z / (2 * s)
    ierfc = math.exp(-u * u) / math.sqrt(math.pi) - u * erfc(u)

    def term(sign):         # exp(mu^2 kappa t + sign mu z) erfc(mu s + sign u), without overflow
        b = mu * s + sign * u
        return math.exp(-u * u) * erfcx(b) if b > 0 else math.exp(mu * mu * kappa * t + sign * mu * z) * erfc(b)
    return I / k * (2 * s * ierfc - math.exp(-mu * z) / mu + (term(-1) + term(1)) / (2 * mu))


@case("beam_heating_transient", "Thick solid heated by a beam absorbed over a depth", ["beam", "heat"],
      "Half-space with an insulated surface heated at the rate mu I exp(-mu z): Carslaw and Jaeger, "
      "Conduction of Heat in Solids, 2nd ed. (1959), p. 80, eq. (13) (page and equation from K. D. Cole's "
      "index of the book; the book itself was not seen). T = (I/k)[2 s ierfc(u) - exp(-mu z)/mu + (exp(mu^2 "
      "s^2 - mu z) erfc(mu s - u) + exp(mu^2 s^2 + mu z) erfc(mu s + u))/(2 mu)], s = sqrt(kappa t), u = "
      "z/(2 s). Confirmed against the Green's function integral and against eqs. (34) and (35) of "
      "arXiv:2610.27274. Strong absorption tends to the surface-flux result 2 I sqrt(kappa t/pi)/k")
def beam_heating_transient():
    I0, mu, k, rho, cp = 2.0e5, 2000.0, 0.2, 1200.0, 1500.0
    kappa = k / (rho * cp)
    mat = {"k": k, "rho": rho, "cp": cp}
    r = quiet({"geometry": _line(0.02), "mesh": {"h": 5e-5}, "order": 3, "T_ref": 300,
               "materials": {"domain": {**mat, "mu_a": mu}},
               "physics": [{"type": "beam", "I0": I0, "direction": 1}, {"type": "heat", "Q": "Q_light"}],
               "study": {"type": "transient", "times": [0.5, 2, 8], "tol": 1e-6}})
    for i, t in ((1, 0.5), (2, 2.0), (3, 8.0)):
        r.at(i)
        for z in (0.0, 0.5e-3, 2e-3):
            yield Check(f"rise at {z * 1e3:g} mm, t = {t:g} s (K)", r.value("T", z) - 300,
                        _rise_exponential(z, t, I0, mu, k, kappa), 1e-4)
    yield Check("heat stored / light absorbed at 8 s", r.integral("mat.rho*mat.cp*(T-300)") / (I0 * 8.0), 1.0, 1e-6)
    # absorption depth of 0.5 um, far below the heated depth: a thin, finely meshed first layer resolves it
    mu = 2.0e6
    r = quiet({"geometry": {"template": "layered_wall", "params": {"L1": 2e-5, "L2": 4e-4, "L3": 0.0096}},
               "mesh": {"h": 1e-4, "refine": {"layer1": 1e-7, "layer2": 4e-6}}, "order": 3, "T_ref": 300,
               "materials": {"all": {**mat, "mu_a": mu}},
               "physics": [{"type": "beam", "I0": I0, "direction": 1}, {"type": "heat", "Q": "Q_light"}],
               "study": {"type": "transient", "times": [2], "tol": 1e-6}})
    r.at(1)
    got = r.value("T", 0.0) - 300
    yield Check("strong absorption: surface rise at 2 s (K)", got, _rise_exponential(0.0, 2.0, I0, mu, k, kappa), 1e-4)
    yield Check("strong absorption: surface rise against the surface-flux limit (K)", got,
                2 * I0 * math.sqrt(kappa * 2.0 / math.pi) / k, 1.5e-3)


def _lax_centre_rise(P, a, k, mu):
    """Steady rise at the centre of a Gaussian spot exp(-r^2/a^2) of power P on a half-space."""
    from scipy import integrate
    W = mu * a
    N = W * integrate.quad(lambda lam: math.exp(-lam * lam / 4) / (W + lam), 0, np.inf, epsabs=0, epsrel=1e-12)[0]
    return P / (2 * math.pi * k * a) * N


def _quarter_disc(Ro, a):
    return {"dim": 2, "axisymmetric": True, "params": {"Ro": Ro, "Rs": 4 * a}, "shapes": [
        {"kind": "circle", "r": "Ro", "boundary": "far", "domain": "bulk"},
        {"kind": "circle", "r": "Rs", "op": "embed", "domain": "spot"},
        {"kind": "rectangle", "x": "-Ro", "y": "-Ro", "w": "Ro", "h": "2*Ro", "op": "cut"},
        {"kind": "rectangle", "x": 0, "y": 0, "w": "Ro", "h": "Ro", "op": "cut"}]}


@case("beam_gaussian_spot", "Steady hot spot under a Gaussian beam on a thick solid", ["beam", "heat"],
      "Lax, J. Appl. Phys. 48, 3919 (1977), eqs. (1.3) and (3.10), checked against the paper's Table I: centre rise = P/(2 pi k a) N, N = W int_0^inf "
      "exp(-s^2/4)/(W + s) ds, W = mu a, for irradiance P/(pi a^2) exp(-r^2/a^2), a being the radius where "
      "the irradiance is 1/e of its peak. N tends to sqrt(pi) for surface absorption, giving P/(2 sqrt(pi) "
      "k a). Re-derived by Hankel transform and confirmed against the Green's function integral")
def beam_gaussian_spot():
    P, a, k, Ro = 0.5, 1.0e-3, 0.2, 0.02
    # A quarter disc in the r-z plane stands for the half-space. Far from the spot the temperature falls as
    # 1/distance, which the outer surface reproduces with a heat transfer coefficient k/Ro. With that the
    # cut-off at 20 spot radii costs less than 1e-4 (a radius of 10 or 40 gives the same numbers), where a
    # fixed temperature on the outer surface would cost 3 to 5 percent.
    geo = _quarter_disc(Ro, a)
    for mu in (1000.0, 5000.0):
        r = quiet({"geometry": geo, "mesh": {"h": 4e-3, "refine": {"spot": 2.5e-4}, "grading": 0.2}, "order": 3,
                   "parameters": {"P": P, "a": a, "kk": k}, "T_ref": 300,
                   "materials": {"all": {"k": k, "mu_a": mu}},
                   "physics": [{"type": "beam", "I0": "P/(pi*a^2)*exp(-(r/a)^2)", "direction": [0, -1]},
                               {"type": "heat", "Q": "Q_light", "boundaries": {
                                   "far": {"type": "convection", "h": "kk/Ro", "T_ext": 300}}}]})
        yield Check(f"centre rise, absorption depth {1e3 / mu:g} mm (K)", r.value("T", [0.0, 0.0]) - 300,
                    _lax_centre_rise(P, a, k, mu), 5e-4)
        yield Check(f"light absorbed / beam power, absorption depth {1e3 / mu:g} mm", r.integral("P_abs") / P,
                    1.0, 1e-6)


@case("beam_self_heating", "Absorption that rises with temperature, heating that follows the absorption",
      ["beam", "heat"],
      "Two-way coupling tau' = mu(T), k T'' = -mu(T) I0 exp(-tau), solved independently by shooting with "
      "scipy.integrate.solve_ivp from the lit face")
def beam_self_heating():
    from scipy.integrate import solve_ivp
    from scipy.optimize import brentq
    L, k, I0, mu0, beta, T0 = 6e-3, 0.3, 1.0e4, 300.0, 0.01, 300.0

    def shoot(Ts):          # y = (T, T', tau) from the insulated lit face, where T = Ts
        return solve_ivp(lambda x, y: [y[1], -mu0 * (1 + beta * (y[0] - T0)) * I0 * math.exp(-y[2]) / k,
                                       mu0 * (1 + beta * (y[0] - T0))],
                         (0, L), [Ts, 0.0, 0.0], rtol=1e-12, atol=1e-12, dense_output=True)
    Ts = brentq(lambda T: shoot(T).y[0, -1] - T0, T0, T0 + 400, xtol=1e-10)
    ref = shoot(Ts)
    r = quiet({"geometry": _line(L), "mesh": {"h": 5e-5}, "order": 3, "T_ref": T0,
               "parameters": {"mu0": mu0, "beta": beta, "T0": T0}, "materials": {"domain": {"k": k}},
               "physics": [{"type": "beam", "I0": I0, "direction": 1, "absorption": "mu0*(1+beta*(T-T0))"},
                           {"type": "heat", "Q": "Q_light",
                            "boundaries": {"right": {"type": "temperature", "T": T0}}}]})
    tauL = float(ref.y[2, -1])
    yield Check("temperature of the lit, insulated face (K)", r.value("T", 0.0), Ts, 1e-9)
    yield Check("temperature at 2 mm (K)", r.value("T", 2e-3), float(ref.sol(2e-3)[0]), 1e-9)
    yield Check("optical depth of the slab (1.8 if it stayed cold)", r.value("tau", L), tauL, 1e-9)
    yield Check("heat flow out of the far face (W/m2)", -r.inflow("T", "right"), I0 * (1 - math.exp(-tauL)), 1e-8)


@case("beam_options", "Beam settings: scattering, heat fraction, filters, shadows, photons, two beams",
      ["beam", "heat"],
      "Beer-Lambert law with each setting in turn; photon rate = absorbed power x wavelength/(h c N_A); "
      "two beams add (linear conduction)")
def beam_options():
    L, I0, ma, ms, hf, lam = 4e-3, 1.0e4, 300.0, 200.0, 0.6, 365e-9
    r = quiet({"geometry": _line(L), "mesh": {"h": 5e-5}, "order": 3, "materials": {"domain": {"mu_a": ma}},
               "physics": [{"type": "beam", "I0": I0, "direction": 1, "scattering": ms, "heat_fraction": hf,
                            "wavelength": lam}]})
    x = 1.5e-3
    lost = I0 * (1 - math.exp(-(ma + ms) * L))
    yield Check("scattering: irradiance at 1.5 mm (W/m2)", r.value("I", x), I0 * math.exp(-(ma + ms) * x), 1e-10)
    yield Check("scattering: absorbed power (W/m2)", r.integral("P_abs"), lost * ma / (ma + ms), 1e-8)
    yield Check("heat fraction: heat released (W/m2)", r.integral("Q_light"), hf * lost * ma / (ma + ms), 1e-8)
    yield Check("heat fraction: heat source at 1.5 mm (W/m3)", r.value("Q_light", x),
                hf * ma * I0 * math.exp(-(ma + ms) * x), 1e-10)
    yield Check("photons absorbed at 1.5 mm (mol/(m3 s))", r.value("photons", x),
                ma * I0 * math.exp(-(ma + ms) * x) * lam / (H_PLANCK * C_LIGHT * N_AVOGADRO), 1e-9)
    yield Check("scattering: light accounted for (gap)", r.balance()["tau"]["gap"], 0.0, 1e-8)
    yield Check("photon flux at 1.5 mm (mol/(m2 s))", r.value("photon_flux", x),
                I0 * math.exp(-(ma + ms) * x) * lam / (H_PLANCK * C_LIGHT * N_AVOGADRO), 1e-9)
    # the mesh is uniform, 80 elements of 50 um, so the optical depth across one element is (ma + ms) h
    yield Check("optical depth across one element", r.value("tau_cell", x), (ma + ms) * 5e-5, 1e-9)
    # a filter of 30 % transmittance in front
    r = quiet({"geometry": _line(L), "mesh": {"h": 5e-5}, "materials": {"domain": {"mu_a": ma}},
               "physics": [{"type": "beam", "I0": I0, "direction": 1,
                            "boundaries": {"left": {"type": "attenuated", "tau": "-log(0.3)"}}}]})
    yield Check("filter: irradiance at 1.5 mm (W/m2)", r.value("I", x), 0.3 * I0 * math.exp(-ma * x), 1e-9)
    yield Check("filter: power entering (W/m2)", r.inflow("tau", "left"), 0.3 * I0, 1e-9)
    # a beam at 45 degrees into a block whose side is masked: only light from the top gets in
    W, H, mu = 0.02, 0.01, 100.0
    s = c = math.sqrt(0.5)
    r = quiet({"geometry": {"template": "rectangle", "params": {"W": W, "H": H}}, "mesh": {"h": 5e-4}, "order": 2,
               "materials": {"domain": {"mu_a": mu}},
               "physics": [{"type": "beam", "I0": I0, "direction": [1, -1],
                            "boundaries": {"left": {"type": "blocked"}}}]})
    yield Check("shadow: irradiance behind the mask / I0", r.value("I", [0.002, 0.002]) / I0, 0.0, 1e-12)
    yield Check("shadow: irradiance in the lit part (W/m2)", r.value("I", [0.015, 0.006]),
                I0 * math.exp(-mu * (H - 0.006) / c), 1e-6)
    # the mask is imposed weakly, so a little light leaks in at the corner where it meets the lit top
    yield Check("shadow: power entering through the mask / power it would pass", r.inflow("tau", "left") / (I0 * H * s),
                0.0, 1e-4)
    # two beams from opposite sides, each with its own absorption, heating one slab held at 300 K on both faces
    k, Ia, Ib, mua, mub = 0.5, 2.0e4, 1.2e4, 250.0, 900.0

    def rise(xx, I, m):         # k T'' = -m I exp(-m x), T(0) = T(L) = 0
        f = lambda z: -I / (k * m) * math.exp(-m * z)
        return f(xx) - f(0) - (f(L) - f(0)) * xx / L
    r = quiet({"geometry": _line(L), "mesh": {"h": 5e-5}, "order": 3, "materials": {"domain": {"k": k}}, "T_ref": 300,
               "physics": [{"type": "beam", "beam": "a", "I0": Ia, "direction": 1, "absorption": mua},
                           {"type": "beam", "beam": "b", "I0": Ib, "direction": -1, "absorption": mub},
                           {"type": "heat", "Q": "Q_light_a + Q_light_b", "boundaries": {
                               b: {"type": "temperature", "T": 300} for b in ("left", "right")}}]})
    yield Check("two beams: irradiance of the first at 1.5 mm (W/m2)", r.value("I_a", x), Ia * math.exp(-mua * x),
                1e-10)
    yield Check("two beams: optical depth of the second at 1.5 mm", r.value("tau_b", x), mub * (L - x), 1e-10)
    yield Check("two beams: temperature rise at 1.5 mm (K)", r.value("T", x) - 300,
                rise(x, Ia, mua) + rise(L - x, Ib, mub), 1e-8)
    yield Check("two beams: balance of heat out against light absorbed",
                -(r.inflow("T", "left") + r.inflow("T", "right")) / (r.integral("P_abs_a") + r.integral("P_abs_b")),
                1.0, 1e-8)
    # settings changed in one layer only
    d = (1e-3, 1e-3, 1e-3)
    r = quiet({"geometry": {"template": "layered_wall", "params": {"L1": d[0], "L2": d[1], "L3": d[2]}},
               "mesh": {"h": 2e-5}, "order": 3, "materials": {"all": {"mu_a": 200.0}},
               "physics": [{"type": "beam", "I0": I0, "direction": 1,
                            "per_domain": {"layer2": {"absorption": 800.0, "heat_fraction": 0.25}}}]})
    I1, I2 = I0 * math.exp(-0.2), I0 * math.exp(-1.0)
    yield Check("one layer changed: irradiance after it (W/m2)", r.value("I", 2.5e-3), I2 * math.exp(-0.1), 1e-10)
    yield Check("one layer changed: heat released in it (W/m2)", r.integral("Q_light", "layer2"), 0.25 * (I1 - I2),
                1e-8)
    yield Check("one layer changed: heat released after it (W/m2)", r.integral("Q_light", "layer3"),
                I2 * (1 - math.exp(-0.2)), 1e-8)
    # scattering in the middle layer only: it thickens that layer optically, heats nothing, and counts as lost
    wall = {"template": "layered_wall", "params": {"L1": d[0], "L2": d[1], "L3": d[2]}}
    r = quiet({"geometry": wall, "mesh": {"h": 2e-5}, "order": 3, "materials": {"all": {"mu_a": 200.0}},
               "physics": [{"type": "beam", "I0": I0, "direction": 1,
                            "per_domain": {"layer2": {"scattering": 500.0}}}]})
    I1, I2, I3 = I0 * math.exp(-0.2), I0 * math.exp(-0.9), I0 * math.exp(-1.1)
    yield Check("one layer scatters: irradiance after it (W/m2)", r.value("I", 2.5e-3), I2 * math.exp(-0.1), 1e-10)
    yield Check("one layer scatters: absorbed in it (W/m2)", r.integral("P_abs", "layer2"), (I1 - I2) * 2 / 7, 1e-8)
    b = r.balance()["tau"]
    yield Check("one layer scatters: light lost on the way, absorbed and scattered (W/m2)", -b["source"], I0 - I3, 1e-8)
    yield Check("one layer scatters: light accounted for (gap)", b["gap"], 0.0, 1e-8)
    # the beam's strength and its entry loss changed in the middle layer only (as for a second lamp there)
    r = quiet({"geometry": wall, "mesh": {"h": 2e-5}, "order": 3, "materials": {"all": {"mu_a": 200.0}},
               "physics": [{"type": "beam", "I0": I0, "direction": 1, "reflectance": 0.1,
                            "per_domain": {"layer2": {"I0": 0.5 * I0, "reflectance": 0.3}}}]})
    yield Check("one layer with its own strength: irradiance before it (W/m2)", r.value("I", 0.5e-3),
                0.9 * I0 * math.exp(-0.1), 1e-10)
    yield Check("one layer with its own strength: irradiance in it (W/m2)", r.value("I", 1.5e-3),
                0.7 * 0.5 * I0 * math.exp(-0.3), 1e-10)
    yield Check("one layer with its own strength: absorbed in it (W/m2)", r.integral("P_abs", "layer2"),
                0.7 * 0.5 * I0 * (math.exp(-0.2) - math.exp(-0.4)), 1e-8)
    yield Check("one layer with its own strength: irradiance after it (W/m2)", r.value("I", 2.5e-3),
                0.9 * I0 * math.exp(-0.5), 1e-10)
    # an absorption expression that turns negative is held at zero: here mu = mu0 (1 - x/x0) beyond x0
    mu0, x0 = 1500.0, 2e-3
    r = quiet({"geometry": _line(L), "mesh": {"h": 5e-5}, "order": 3, "parameters": {"mu0": mu0, "x0": x0},
               "physics": [{"type": "beam", "I0": I0, "direction": 1, "absorption": "mu0*(1 - x/x0)"}]})
    flat = mu0 * x0 / 2
    yield Check("absorption held at zero: optical depth before the sign change", r.value("tau", 1e-3),
                mu0 * (1e-3 - 1e-6 / (2 * x0)), 1e-9)
    yield Check("absorption held at zero: optical depth at the far side", r.value("tau", L), flat, 1e-9)
    yield Check("absorption held at zero: irradiance past the sign change (W/m2)", r.value("I", 3e-3),
                I0 * math.exp(-flat), 1e-9)
    yield Check("absorption held at zero: absorbed (W/m2)", r.integral("P_abs"), I0 * (1 - math.exp(-flat)), 1e-8)


def _disc_shapes(W, H, Rh, cut):
    disc = {"kind": "circle", "x": 0, "y": H / 2, "r": Rh, "boundary": "hole"}
    disc.update({"op": "cut"} if cut else {"domain": "disc"})
    return {"dim": 2, "shapes": [{"kind": "rectangle", "x": -W / 2, "y": 0, "w": W, "h": H, "domain": "plate"}, disc]}


@case("beam_shadow", "Shadow of an opaque disc, and a strongly absorbing disc, in a lit plate", ["beam"],
      "Straight rays: behind an opaque disc there is no light, beside it I = I0 exp(-mu depth). Absorbed power "
      "by numerical integration over the rays (scipy quad) of I0 (1 - exp(-mu path)) along each ray's path in "
      "the plate and in the disc")
def beam_shadow():
    from scipy import integrate
    W, H, Rh, mu, I0 = 0.02, 0.02, 0.003, 60.0, 1000.0
    half = lambda x: math.sqrt(max(Rh * Rh - x * x, 0.0))          # half chord of the disc on the ray at x
    above = lambda x: H / 2 - half(x)                              # plate above (and below) the disc on that ray
    over = lambda f: 2 * integrate.quad(f, 0, Rh, epsabs=0, epsrel=1e-12)[0]
    beside = I0 * (1 - math.exp(-mu * H)) * (W - 2 * Rh)           # rays that miss the disc
    ref = beside + over(lambda x: I0 * (1 - math.exp(-mu * above(x))))
    hits = over(lambda x: I0 * math.exp(-mu * above(x)))           # light arriving on the disc
    beam = {"type": "beam", "domains": ["plate"], "I0": I0, "direction": [0, -1]}
    # (a) the disc is a domain the beam is not given, which makes it opaque with nothing said;
    # (b) the disc is cut out of the model and its edge is blocked by hand
    for tag, spec in (("opaque domain", {"geometry": _disc_shapes(W, H, Rh, False), "physics": [beam],
                                         "materials": {"plate": {"mu_a": mu}, "disc": {"mu_a": 0.0}}}),
                      ("blocked hole", {"geometry": _disc_shapes(W, H, Rh, True), "materials": {"plate": {"mu_a": mu}},
                                        "physics": [{**beam, "boundaries": {"hole": {"type": "blocked"}}}]})):
        r = quiet({**spec, "mesh": {"h": 5e-4}, "order": 2})
        # The shadow's edge is a jump that the elements cannot follow: over two to four elements beside it the
        # irradiance ripples, and what that does to the total falls only slowly with the mesh (1.1e-3 here,
        # 6e-4 at half the element size). The tolerance is set by that, not by rounding.
        yield Check(f"{tag}: absorbed in the plate (W/m)", r.integral("P_abs", "plate"), ref, 3e-3)
        yield Check(f"{tag}: irradiance deep in the shadow / I0", r.value("I", [0.0, 0.004]) / I0, 0.0, 1e-12)
        yield Check(f"{tag}: shadow field deep in the shadow", r.value("shade", [0.0, 0.004]), 1.0, 1e-3)
        yield Check(f"{tag}: shadow field well beside it", r.value("shade", [0.006, 0.004]), 0.0, 1e-3)
        yield Check(f"{tag}: irradiance well beside the shadow (W/m2)", r.value("I", [0.006, 0.004]),
                    I0 * math.exp(-mu * 0.016), 1e-4)
        yield Check(f"{tag}: irradiance above the disc (W/m2)", r.value("I", [0.0, 0.016]),
                    I0 * math.exp(-mu * 0.004), 1e-9)
        # where rays graze the disc the shadow field ripples upstream over an element or two and dims the
        # light on the disc's flanks: 5.6e-3 here, 3.1e-3 at half the element size
        yield Check(f"{tag}: light arriving on the disc (W/m)", -r.inflow("tau", "hole"), hits, 1e-2)
        yield Check(f"{tag}: largest irradiance anywhere / I0", r.maximum("I") / I0, 1.0, 1e-6)
    # (c) the disc absorbs strongly and belongs to the beam; the mesh on and in it resolves its absorption depth
    mud = 4000.0
    r = quiet({"geometry": _disc_shapes(W, H, Rh, False), "mesh": {"h": 5e-4, "refine": {"disc": 2.5e-4, "hole": 2.5e-4}},
               "order": 3, "materials": {"plate": {"mu_a": mu}, "disc": {"mu_a": mud}},
               "physics": [{"type": "beam", "I0": I0, "direction": [0, -1]}]})
    in_disc = over(lambda x: I0 * math.exp(-mu * above(x)) * (1 - math.exp(-mud * 2 * half(x))))
    in_plate = beside + over(lambda x: I0 * (1 - math.exp(-mu * above(x))) * (
        1 + math.exp(-mu * above(x) - mud * 2 * half(x))))
    yield Check("absorbing disc: absorbed in the plate (W/m)", r.integral("P_abs", "plate"), in_plate, 5e-4)
    # rays that graze the disc meet a kink in tau that the elements smooth over two to four of them
    yield Check("absorbing disc: absorbed in the disc (W/m)", r.integral("P_abs", "disc"), in_disc, 3e-3)
    yield Check("absorbing disc: optical depth behind its centre", r.value("tau", [0.0, 0.004]),
                mu * (0.016 - 2 * Rh) + mud * 2 * Rh, 1e-4)
    # (d) the same disc, five times as absorbing, on a mesh far too coarse for it (optical depth 10 per element):
    # tau undershoots beside it, and the limit in the irradiance must hold I below 1.11 times what enters
    r = quiet({"geometry": _disc_shapes(W, H, Rh, False), "mesh": {"h": 5e-4}, "order": 2,
               "materials": {"plate": {"mu_a": mu}, "disc": {"mu_a": 2.0e4}},
               "physics": [{"type": "beam", "I0": I0, "direction": [0, -1]}]})
    yield Check("mesh too coarse for the disc: irradiance above 1.11 I0, as a fraction of I0",
                max(r.maximum("I") / I0 - 1.11, 0.0), 0.0, 1e-12)


@case("beam_direct_heating", "Beam that heats the model directly, on meshes far too coarse for its depth",
      ["beam", "heat"],
      "Energy: heat out of the model = light entering minus light leaving, whatever the mesh. Temperatures: "
      "k T'' = -mu I exp(-mu x) integrated twice; for a rod moving at speed u, k T'' - rho cp u T' = -mu I "
      "exp(-mu x) with its closed form; surface absorption limits 2 I sqrt(kappa t/pi)/k and P/(2 sqrt(pi) k a)")
def beam_direct_heating():
    L, k, I0, h, Te, TR = 8e-3, 0.25, 3.0e4, 40.0, 293.15, 310.0

    def steady(mu, hm, order=2):
        r = quiet({"geometry": _line(L), "mesh": {"h": hm}, "order": order,
                   "materials": {"domain": {"k": k, "mu_a": mu}},
                   "physics": [{"type": "beam", "I0": I0, "direction": 1, "reflectance": 0.05, "heats": True},
                               {"type": "heat", "boundaries": {
                                   "left": {"type": "convection", "h": h, "T_ext": Te},
                                   "right": {"type": "temperature", "T": TR}}}]})
        Ie, e = 0.95 * I0, math.exp(-mu * L)
        A = (h * (TR + Ie / (k * mu) * (e - 1) - Te) - Ie) / (k + h * L)
        return r, -Ie / (k * mu) + TR + Ie / (k * mu) * e - A * L, Ie * (1 - e)
    # the optical depth across one element is 0.05, 5, 50 and 1000: with Q_light in the heat source the last
    # three would lose 0.01, 73 and 100 percent of the heat
    for mu, hm, tol in ((500.0, 1e-4, 1e-9), (5e3, 1e-3, 1e-4), (5e4, 1e-3, 5e-3), (1e6, 1e-3, 1e-3)):
        r, T0, heat = steady(mu, hm)
        yield Check(f"optical depth {mu * hm:g} per element: heat out / light absorbed",
                    -(r.inflow("T", "left") + r.inflow("T", "right")) / heat, 1.0, 1e-8)
        yield Check(f"optical depth {mu * hm:g} per element: rise of the lit face (K)", r.value("T", 0.0) - Te, T0 - Te,
                    tol)
    yield Check("energy balance gap at optical depth 1000 per element", r.balance()["T"]["gap"], 0.0, 1e-8)
    # a strongly absorbing middle layer that also scatters: only part of what is lost there is heat, so the
    # parts integrated by parts must be matched at both of its faces
    d, mus, ms, hf = 1e-3, (200.0, 800.0, 100.0), (0.0, 1200.0, 0.0), 0.8
    wall = {"template": "layered_wall", "params": {"L1": d, "L2": d, "L3": d}}
    r = quiet({"geometry": wall, "mesh": {"h": 5e-5}, "order": 3, "T_ref": 300,
               "materials": {f"layer{i + 1}": {"k": 0.4, "mu_a": mus[i], "mu_s": ms[i]} for i in range(3)},
               "physics": [{"type": "beam", "I0": I0, "direction": 1, "scattering": "mat.mu_s", "heat_fraction": hf,
                            "heats": True},
                           {"type": "heat", "boundaries": {b: {"type": "temperature", "T": 300}
                                                           for b in ("left", "right")}}]})
    I, total, right = I0, 0.0, 0.0
    for i in range(3):          # with uniform k the far face takes the share x/L of the heat released at x
        m, a = mus[i] + ms[i], i * d
        total += hf * mus[i] / m * I * (1 - math.exp(-m * d))
        right += hf * mus[i] * I * (a * (1 - math.exp(-m * d)) / m + (1 - (1 + m * d) * math.exp(-m * d)) / m ** 2)
        I *= math.exp(-m * d)
    yield Check("a layer that scatters: heat released (W/m2)", -(r.inflow("T", "left") + r.inflow("T", "right")), total, 1e-8)
    yield Check("a layer that scatters: heat out of the far face (W/m2)", -r.inflow("T", "right"), right / (3 * d), 1e-7)
    # behind a filter that passes 30 %, absorbed within the first element
    r = quiet({"geometry": _line(L), "mesh": {"h": 1e-3}, "T_ref": 300, "materials": {"domain": {"k": k, "mu_a": 1e6}},
               "physics": [{"type": "beam", "I0": I0, "direction": 1, "heats": True,
                            "boundaries": {"left": {"type": "attenuated", "tau": "-log(0.3)"}}},
                           {"type": "heat", "boundaries": {"right": {"type": "temperature", "T": 300}}}]})
    yield Check("filter in front: rise of the lit face (K)", r.value("T", 0.0) - 300, 0.3 * I0 * L / k, 1e-3)
    # a rod moving along the beam
    rho, cp, u, mu, k = 1000.0, 2000.0, 2e-4, 2000.0, 0.3
    b = rho * cp * u / k
    P = -I0 / (k * mu + rho * cp * u)           # particular solution P exp(-mu x); T(0) = 0, T'(L) = 0
    C = P * mu * math.exp(-mu * L) / (b * math.exp(b * L))
    for hm, tol in ((5e-5, 1e-7), (4e-4, 1e-3)):
        r = quiet({"geometry": _line(L), "mesh": {"h": hm}, "order": 3 if hm < 1e-4 else 2, "T_ref": 300,
                   "materials": {"domain": {"k": k, "rho": rho, "cp": cp, "mu_a": mu}},
                   "physics": [{"type": "beam", "I0": I0, "direction": 1, "heats": True},
                               {"type": "heat", "velocity": [u], "boundaries": {
                                   "left": {"type": "temperature", "T": 300}, "right": {"type": "insulated"}}}]})
        for x in (1e-3, 6e-3):
            ref = P * math.exp(-mu * x) + C * math.exp(b * x) - P - C
            yield Check(f"moving rod, elements of {hm * 1e6:g} um: rise at {x * 1e3:g} mm (K)", r.value("T", x) - 300,
                        ref, tol)
    # heating in time, absorbed within a micrometre on elements of 50 um
    I0, mu, k, rho, cp = 2.0e5, 1.0e6, 0.2, 1200.0, 1500.0
    r = quiet({"geometry": _line(0.02), "mesh": {"h": 5e-5}, "T_ref": 300,
               "materials": {"domain": {"k": k, "rho": rho, "cp": cp, "mu_a": mu}},
               "physics": [{"type": "beam", "I0": I0, "direction": 1, "heats": True}, {"type": "heat"}],
               "study": {"type": "transient", "times": [8], "tol": 1e-6}})
    yield Check("in time: heat stored / light absorbed at 8 s", r.integral("mat.rho*mat.cp*(T-300)") / (I0 * 8.0), 1.0, 1e-6)
    yield Check("in time: surface rise at 8 s against the surface-flux limit (K)", r.value("T", 0.0) - 300,
                2 * I0 * math.sqrt(k / (rho * cp) * 8.0 / math.pi) / k, 2e-3)
    # a slanted beam on a block, and a Gaussian spot, both absorbed far within the first element
    W, H, th = 0.02, 0.01, math.radians(30)
    r = quiet({"geometry": {"template": "rectangle", "params": {"W": W, "H": H}}, "mesh": {"h": 1e-3}, "T_ref": 300,
               "materials": {"domain": {"k": 1.0, "mu_a": 1e8}},
               "physics": [{"type": "beam", "I0": 1000.0, "direction": [math.sin(th), -math.cos(th)], "heats": True},
                           {"type": "heat", "boundaries": {b: {"type": "convection", "h": 20, "T_ext": 300}
                                                           for b in ("left", "right", "top", "bottom")}}]})
    out = -sum(r.inflow("T", b) for b in ("left", "right", "top", "bottom"))
    yield Check("slanted beam on a black block: heat out (W/m)", out, 1000.0 * (W * math.cos(th) + H * math.sin(th)), 1e-6)
    P, a, k, Ro = 0.5, 1.0e-3, 0.2, 0.02
    r = quiet({"geometry": _quarter_disc(Ro, a), "mesh": {"h": 4e-3, "refine": {"spot": 2.5e-4}, "grading": 0.2},
               "order": 3, "parameters": {"P": P, "a": a, "kk": k}, "T_ref": 300,
               "materials": {"all": {"k": k, "mu_a": 1e7}},
               "physics": [{"type": "beam", "I0": "P/(pi*a^2)*exp(-(r/a)^2)", "direction": [0, -1], "heats": True},
                           {"type": "heat", "boundaries": {
                               "far": {"type": "convection", "h": "kk/Ro", "T_ext": 300}}}]})
    yield Check("Gaussian spot absorbed at the surface: centre rise (K)", r.value("T", [0.0, 0.0]) - 300,
                P / (2 * math.sqrt(math.pi) * k * a), 1e-3)
    yield Check("Gaussian spot absorbed at the surface: heat out / beam power", -r.inflow("T", "far") / P, 1.0, 1e-6)


@case("beam_opaque_surface", "Clear layer on an opaque one: light that arrives becomes heat at the interface",
      ["beam", "heat"],
      "k1 T'' = -mu I exp(-mu x) in the clear layer, T linear in the opaque one, and at the interface the "
      "conducted heat jumps by the absorbed fraction of I exp(-mu L1); solved by hand. Energy of a lit plate with "
      "an opaque disc in it from straight rays")
def beam_opaque_surface():
    L1, L2, k1, k2, I0 = 2e-3, 3e-3, 0.2, 0.35, 2.0e4
    for mu, a in ((150.0, 1.0), (150.0, 0.7), (0.0, 1.0)):
        r = quiet({"geometry": {"template": "layered_wall", "params": {"L1": L1, "L2": L2 / 2, "L3": L2 / 2}},
                   "mesh": {"h": 1e-4}, "order": 3, "T_ref": 300,
                   "materials": {"layer1": {"k": k1, "mu_a": mu}, "layer2": {"k": k2}, "layer3": {"k": k2}},
                   "physics": [{"type": "beam", "domains": ["layer1"], "I0": I0, "direction": 1, "heats": True,
                                "boundaries": {"interface1": {"type": "opaque", "absorptivity": a}}},
                               {"type": "heat", "boundaries": {b: {"type": "temperature", "T": 300}
                                                               for b in ("left", "right")}}]})
        e = math.exp(-mu * L1)
        g = I0 * (1 - e) / (k1 * mu) if mu else 0.0
        # T1 = (I/(k1 mu))(1 - exp(-mu x)) + A x and T2 = Ti (L1 + L2 - x)/L2
        slope = I0 * e if mu else 0.0
        A = (a * I0 * e - slope - k2 * g / L2) / (k1 + k2 * L1 / L2)
        Ti = g + A * L1
        tag = f"absorption {mu:g} 1/m, absorptivity {a:g}"
        yield Check(f"{tag}: rise of the interface (K)", r.value("T", L1) - 300, Ti, 1e-8)
        yield Check(f"{tag}: heat out of both faces (W/m2)", -(r.inflow("T", "left") + r.inflow("T", "right")),
                    I0 * (1 - e) + a * I0 * e, 1e-8)
        yield Check(f"{tag}: energy balance gap", r.balance()["T"]["gap"], 0.0, 1e-8)
    W, H, Rh, mu, I0 = 0.02, 0.02, 0.003, 60.0, 1000.0
    r = quiet({"geometry": _disc_shapes(W, H, Rh, False), "mesh": {"h": 2.5e-4}, "T_ref": 300,
               "materials": {"plate": {"k": 0.5, "mu_a": mu}, "disc": {"k": 5.0}},
               "physics": [{"type": "beam", "domains": ["plate"], "I0": I0, "direction": [0, -1], "heats": True,
                            "boundaries": {"hole": {"type": "opaque"}}},
                           {"type": "heat", "boundaries": {b: {"type": "temperature", "T": 300}
                                                           for b in ("left", "right", "top", "bottom")}}]})
    # the balance counts the heat of a corner once; one query per boundary would count it on both sides of the corner
    yield Check("opaque disc in a plate: all the heat (W/m)", -sum(r.balance()["T"]["flows"].values()), I0 * W - I0 * (W - 2 * Rh) * math.exp(-mu * H), 1e-3)
    # a clear block, slanted light from the top only: the side facing the light is opaque and shades the inside,
    # the other two faces take up all that arrives
    W, H, th = 0.02, 0.01, math.radians(30)
    r = quiet({"geometry": {"template": "rectangle", "params": {"W": W, "H": H}}, "mesh": {"h": 5e-4}, "T_ref": 300,
               "materials": {"domain": {"k": 1.0, "mu_a": 0.0}},
               "physics": [{"type": "beam", "I0": I0, "direction": [math.sin(th), -math.cos(th)], "heats": True,
                            "boundaries": {b: {"type": "opaque"} for b in ("left", "right", "bottom")}},
                           {"type": "heat", "boundaries": {b: {"type": "temperature", "T": 300} for b in (
                               "left", "right", "top", "bottom")}}]})
    yield Check("clear block with opaque sides: all the heat (W/m)", -sum(r.balance()["T"]["flows"].values()),
                I0 * W * math.cos(th), 1e-8)
    # that total holds with or without the shadow, so look at where the light lands too
    yield Check("clear block: irradiance behind the side that faces the light (W/m2)", r.value("I", (1e-3, 1e-3)), 0.0, 1e-6)
    yield Check("clear block: light reaching the bottom (W/m)", math.cos(th) * r.integral("I", "bottom"),
                I0 * (W * math.cos(th) - H * math.sin(th)), 2e-2)


@case("beam_dose", "Dose and depth of cure under a lamp that ramps up", ["beam", "state"],
      "Exposure of a resin that does not bleach: dose = exp(-mu z) times the integral of I0 over time, and the "
      "depth where it passes the critical dose Ec is ln(E0/Ec)/mu (the working curve; Jacobs, Proc. "
      "Solid Freeform Fabrication Symp. 1992, 196-211, eq. (22)). Entry loss from the refractive index by "
      "Fresnel's formula at normal incidence, ((n-1)/(n+1))^2")
def beam_dose():
    L, mu, I1, t1, Ec, n = 1e-3, 6000.0, 300.0, 2.0, 100.0, 1.5
    r = quiet({"geometry": _line(L), "mesh": {"h": 1e-5}, "order": 3, "materials": {"domain": {"mu_a": mu}},
               "parameters": {"I1": I1, "t1": t1, "Ec": Ec, "n": n},
               "physics": [{"type": "beam", "I0": "I1*min(t/t1, 1)", "direction": 1, "reflectance": "((n-1)/(n+1))^2"},
                           {"type": "state", "field": "dose", "rate": "I"}],
               "study": {"type": "transient", "times": [2, 5], "tol": 1e-7},
               "outputs": {"depth": {"kind": "integral", "expr": "step(dose - Ec)"},
                           "depth_log": {"kind": "point", "expr": "log(dose/Ec)/mat.mu_a", "at": [0]}}})
    for i, t in ((1, 2.0), (2, 5.0)):
        r.at(i)
        E0 = 0.96 * I1 * (t - t1 / 2)
        yield Check(f"dose at the surface after {t:g} s (J/m2)", r.value("dose", 0.0), E0, 1e-5)
        yield Check(f"dose at 0.2 mm after {t:g} s (J/m2)", r.value("dose", 2e-4), E0 * math.exp(-mu * 2e-4), 1e-5)
        out, Cd = r.outputs(), math.log(E0 / Ec) / mu
        yield Check(f"cure depth after {t:g} s from the surface dose (m)", out["depth_log"], Cd, 1e-5)
        yield Check(f"cure depth after {t:g} s by adding up what is cured (m)", out["depth"], Cd, 2e-2)
