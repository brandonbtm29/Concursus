"""Light and microwaves as waves in flat layers."""
import cmath
import math

import numpy as np

from . import Check, case, quiet

C0, EPS0 = 299792458.0, 8.8541878188e-12
Z0 = 1.0 / (EPS0 * C0)


def stack(n, d, wave, left=None, right=None, **top):
    """Layers of refractive index ``n`` and thickness ``d``, lit from the left with 1000 W/m2."""
    dims = {f"L{i + 1}": d[i] if i < len(d) else 0 for i in range(max(3, len(d)))}
    return {"geometry": {"template": "layered_wall", "params": dims},
            "materials": {f"layer{i + 1}": {"n": complex(v).real, "kappa": complex(v).imag} for i, v in enumerate(n)},
            "physics": [{"type": "waves", "n": "mat.n", "kappa": "mat.kappa", **wave,
                         "boundaries": {"left": {"type": "incident", "I0": 1000, **(left or {})},
                                        "right": {"type": "open", **(right or {})}}}], **top}


def matrices(n0, n, d, n_out, lam, angle=0.0, pol="TE"):
    """Reflected share, transmitted share and the share absorbed in each layer, from the characteristic matrix of
    each layer (Born and Wolf, Principles of Optics, section 1.6). Nothing here comes from the solver."""
    k0, sx = 2 * math.pi / lam, n0 * math.sin(angle)

    def tilt(m):                    # cosine in the layer and the admittance of the field along the layers
        c = cmath.sqrt(1 - (sx / m) ** 2)
        c = -c if (m * c).imag < 0 else c
        return c, m * c if pol == "TE" else m / c
    y0, ys = tilt(complex(n0))[1], tilt(complex(n_out))[1]
    state = np.array([1.0, ys], complex)                    # (E, H) along the layers at the back
    power = [(state[0] * state[1].conjugate()).real]
    for m, t in zip(reversed(n), reversed(d)):
        c, y = tilt(complex(m))
        ph = k0 * m * t * c
        state = np.array([[cmath.cos(ph), -1j * cmath.sin(ph) / y], [-1j * y * cmath.sin(ph), cmath.cos(ph)]]) @ state
        power.append((state[0] * state[1].conjugate()).real)
    came = abs(state[0] + state[1] / y0) ** 2 / 4 * y0.real
    p = np.array(power[::-1]) / came
    return 1 - p[0], p[-1], p[:-1] - p[1:]


@case("wave_slab", "Interference and absorption in one layer", ["waves"],
      "Airy: r = (r12 + r23 e^(2ib))/(1 + r12 r23 e^(2ib)), b = 2 pi n d/lambda. Quarter-wave coating: "
      "R = ((n0 ns - n1^2)/(n0 ns + n1^2))^2. A slab many absorption depths thick: Q = (1 - R1) I0 mu e^(-mu x), mu = 4 pi kappa/lambda")
def wave_slab():
    lam, n, ns, d = 550e-9, 1.6 + 0.05j, 1.52, 1e-6
    r12, r23 = (1 - n) / (1 + n), (n - ns) / (n + ns)
    k = 2 * math.pi * n / lam
    e = cmath.exp(2j * k * d)
    R = abs((r12 + r23 * e) / (1 + r12 * r23 * e)) ** 2
    T = ns * abs((1 + r12) * (1 + r23) * cmath.exp(1j * k * d) / (1 + r12 * r23 * e)) ** 2
    res = quiet(stack([n], [d], {"wavelength": lam}, right={"n": ns}))
    yield Check("absorbing film on glass: reflected", res.average("wave_out", "left"), R, 1e-7)
    yield Check("absorbing film on glass: transmitted", res.average("wave_out", "right"), T, 1e-7)
    yield Check("absorbing film on glass: heat (W/m2)", res.integral("Q_wave"), 1000 * (1 - R - T), 1e-7)
    A = math.sqrt(2 * Z0 * 1000) * (1 + r12) / (1 + r12 * r23 * e)
    for x in (0.0, 0.37 * d):
        E = A * (cmath.exp(1j * k * x) + r23 * e * cmath.exp(-1j * k * x))
        yield Check(f"electric field at {x * 1e9:.0f} nm (V/m)", res.value("E_amp", x), abs(E), 1e-6)
        yield Check(f"heating at {x * 1e9:.0f} nm (W/m3)", res.value("Q_wave", x),
                    0.5 * 2 * math.pi * C0 / lam * EPS0 * (n * n).imag * abs(E) ** 2, 1e-6)
    res = quiet(stack([1.38], [lam / 4 / 1.38], {"frequency": C0 / lam}, right={"n": ns}))
    yield Check("quarter-wave coating on glass: reflected", res.average("wave_out", "left"),
                ((ns - 1.38 ** 2) / (ns + 1.38 ** 2)) ** 2, 1e-7)
    n, d = 1.5 + 0.02j, 40e-6
    mu, R1 = 4 * math.pi * n.imag / lam, abs((1 - n) / (1 + n)) ** 2
    res = quiet(stack([n], [d], {"wavelength": lam}))
    yield Check("thick slab: heat (W/m2)", res.integral("Q_wave"), 1000 * (1 - R1), 1e-5)
    x = 3 / mu
    yield Check("thick slab: heating at three absorption depths (W/m3)", res.value("Q_wave", x),
                1000 * (1 - R1) * mu * math.exp(-3), 5e-5)


@case("wave_stack_oblique", "Stacks of thin layers at an angle, both polarisations", ["waves"],
      "Characteristic matrices of the layers (Born and Wolf, section 1.6). Brewster's angle: a bare surface reflects no TM "
      "light. Light tunnelling through an air gap between two prisms: T = 1/(1 + a sinh^2(q d)) for TE")
def wave_stack_oblique():
    lam, n, d = 550e-9, [2.4, 0.06 + 3.6j, 1.5 + 0.01j, 2.0 + 0.3j], [60e-9, 15e-9, 500e-9, 80e-9]
    a = math.radians(50)
    for pol in ("TE", "TM"):
        R, T, layers = matrices(1.0, n, d, 1.52, lam, a, pol)
        res = quiet(stack(n, d, {"wavelength": lam, "angle": a, "polarisation": pol}, right={"n": 1.52}))
        yield Check(f"{pol}, 50 degrees, four layers with silver: reflected", res.average("wave_out", "left"), R, 1e-6)
        yield Check(f"{pol}, 50 degrees: transmitted", res.average("wave_out", "right"), T, 1e-6)
        for i in (1, 2, 3):
            yield Check(f"{pol}, 50 degrees: heat in layer {i + 1} (W/m2)", res.integral("Q_wave", f"layer{i + 1}"),
                        1000 * math.cos(a) * layers[i], 1e-6)
    R, T, layers = matrices(1.0, [1.7 + 0.1j], [300e-9], 0.2 + 3.4j, lam, a, "TM")
    res = quiet(stack([1.7 + 0.1j], [300e-9], {"wavelength": lam, "angle": a, "polarisation": "TM"},
                      right={"n": 0.2, "kappa": 3.4}))
    yield Check("TM on thick metal: reflected", res.average("wave_out", "left"), R, 1e-6)
    yield Check("TM on thick metal: passed on to the metal", res.average("wave_out", "right"), T, 1e-6)
    yield Check("TM on thick metal: heat in the film (W/m2)", res.integral("Q_wave"), 1000 * math.cos(a) * layers[0], 1e-6)
    res = quiet(stack([1.5], [700e-9], {"wavelength": lam, "angle": math.atan(1.5), "polarisation": "TM"}, right={"n": 1.5}))
    yield Check("TM at Brewster's angle: reflected", res.average("wave_out", "left"), 0.0, 1e-9)
    res = quiet(stack([1.7], [300e-9], {"wavelength": lam, "angle": math.radians(50), "polarisation": "TM"}, left={"n": 1.5}))
    yield Check("TM, total reflection at the back: reflected", res.average("wave_out", "left"), 1.0, 1e-6)
    yield Check("TM, total reflection at the back: transmitted", res.average("wave_out", "right"), 0.0, 1e-12)
    n, a, gap = 1.5, math.radians(60), 200e-9
    q, k = 2 * math.pi / lam * math.sqrt((n * math.sin(a)) ** 2 - 1), 2 * math.pi / lam * n * math.cos(a)
    res = quiet(stack([1.0], [gap], {"wavelength": lam, "angle": a}, left={"n": n}, right={"n": n}))
    yield Check("TE through an air gap beyond the critical angle: transmitted", res.average("wave_out", "right"),
                1 / (1 + ((k * k + q * q) / (2 * k * q) * math.sinh(q * gap)) ** 2), 1e-7)


def oven(d, eps, wave, bcs, T0=300.0, k=0.25, **top):
    """A slab in microwaves with both faces held at ``T0``."""
    return {"geometry": {"template": "line", "params": {"L": d}}, "T_ref": T0, "order": 3,
            "materials": {"domain": {"k": k, "eps_r": eps[0], "eps_loss": eps[1], "rho": 1150, "cp": 1700}},
            "physics": [{"type": "waves", "frequency": 2.45e9, **wave, "boundaries": bcs},
                        {"type": "heat", "Q": "Q_wave", "boundaries": {b: {"type": "temperature", "T": T0}
                                                                         for b in ("left", "right")}}], **top}


@case("wave_microwave_slab", "Microwave heating of a slab with a standing wave in it", ["waves", "heat"],
      "Slab against metal: E = A sin(k (d - x)), so Q goes with (cosh(2 b y) - cos(2 a y))/2 for k = a + ib, y = d - x, and "
      "the temperature follows by integrating twice. Lit alike from both sides: E = A cos(k (x - d/2))")
def wave_microwave_slab():
    f, d, eps, I0, kt = 2.45e9, 0.05, 3.5 - 0j + 0.2j, 5000.0, 0.25
    k0 = 2 * math.pi * f / C0
    k = k0 * cmath.sqrt(eps)
    a, b = k.real, k.imag
    E0 = math.sqrt(2 * Z0 * I0)
    A = 2j * k0 * E0 / (1j * k0 * cmath.sin(k * d) - k * cmath.cos(k * d))
    q0 = 0.5 * 2 * math.pi * f * EPS0 * eps.imag * abs(A) ** 2

    def shape(y):
        return (math.cosh(2 * b * y) - math.cos(2 * a * y)) / 2

    def twice(y):                   # its second integral
        return (math.cosh(2 * b * y) / (2 * b) ** 2 + math.cos(2 * a * y) / (2 * a) ** 2) / 2

    def rise(y):
        return q0 / kt * (twice(0) + (twice(d) - twice(0)) * y / d - twice(y))
    res = quiet(oven(d, (3.5, 0.2), {}, {"left": {"type": "incident", "I0": I0}, "right": {"type": "conductor"}}))
    total = q0 * (math.sinh(2 * b * d) / (2 * b) - math.sin(2 * a * d) / (2 * a)) / 2
    yield Check("against metal: absorbed (W/m2)", res.integral("Q_wave"), total, 1e-7)
    yield Check("against metal: reflected", res.average("wave_out", "left"), 1 - total / I0, 1e-7)
    for x in (0.2 * d, 0.7 * d):
        yield Check(f"against metal: heating at {x * 1e3:g} mm (W/m3)", res.value("Q_wave", x), q0 * shape(d - x), 1e-6)
        yield Check(f"against metal: temperature rise at {x * 1e3:g} mm (K)", res.value("T", x) - 300, rise(d - x), 1e-6)
    # from both sides: the whole slab, then its left half with a symmetry plane, in both polarisations at an angle
    th = math.radians(35)
    kx = k0 * math.sin(th)
    q = cmath.sqrt(k0 * k0 * eps - kx * kx)
    both = {b: {"type": "incident", "I0": I0} for b in ("left", "right")}
    for pol in ("TE", "TM"):
        p, p0 = (1.0, 1.0) if pol == "TE" else (1 / eps, 1.0)       # u = E or H/n, with p u' continuous
        c, s = cmath.cos(q * d / 2), cmath.sin(q * d / 2)
        ki = k0 * math.cos(th)
        # E along the layers is even, so H is odd (TM: u = A sin)
        lead = (2j * p0 * ki * E0 / (p0 * 1j * ki * c + p * q * s) if pol == "TE" else
                2j * p0 * ki * E0 / (p0 * 1j * ki * s - p * q * c))

        def heat(x):
            z = q * (x - d / 2)
            if pol == "TE":
                e2 = abs(lead * cmath.cos(z)) ** 2
            else:
                e2 = abs(lead) ** 2 * (abs(q * cmath.cos(z)) ** 2 + kx * kx * abs(cmath.sin(z)) ** 2) / abs(k0 * eps) ** 2
            return 0.5 * 2 * math.pi * f * EPS0 * eps.imag * e2
        wave = {"polarisation": pol, "angle": th}
        whole = quiet(oven(d, (3.5, 0.2), wave, both))
        half = quiet(oven(d / 2, (3.5, 0.2), wave, {"left": both["left"], "right": {"type": "symmetry"}}))
        for x in (0.1 * d, 0.45 * d):
            yield Check(f"{pol} from both sides: heating at {x * 1e3:g} mm (W/m3)", whole.value("Q_wave", x), heat(x), 1e-5)
            yield Check(f"{pol}, half with a symmetry plane: heating at {x * 1e3:g} mm (W/m3)", half.value("Q_wave", x),
                        heat(x), 1e-5)


@case("wave_heating_feedback", "Microwave heating with a loss factor that grows with temperature", ["waves", "heat"],
      "E'' + k0^2 eps(T) E = 0 with k T'' + Q = 0, eps'' = e0 exp((T - T0)/s), solved apart from this program as a boundary "
      "value problem by collocation (scipy solve_bvp, tolerance 1e-9)")
def wave_heating_feedback():
    from scipy.integrate import solve_bvp
    f, d, er, e0, s, kt, h, T0 = 2.45e9, 0.06, 3.2, 0.15, 60.0, 0.25, 25.0, 293.15
    k0, I0 = 2 * math.pi * f / C0, 1500.0
    E0 = math.sqrt(2 * Z0 * I0)
    heat = 0.5 * 2 * math.pi * f * EPS0

    def rhs(x, y):                  # E/E0 as re, im and their slopes over k0, temperature rise and its slope; x over d
        loss = e0 * np.exp(y[4] / s)
        return d * np.array([k0 * y[2], k0 * y[3], -k0 * (er * y[0] - loss * y[1]), -k0 * (er * y[1] + loss * y[0]),
                             y[5], -heat * loss * E0 ** 2 * (y[0] ** 2 + y[1] ** 2) / kt])

    def ends(l, r):                 # E' = i k0 (2 - E) at the front, E' = i k0 E at the back, air on both faces
        return np.array([l[2] - l[1], l[3] - 2 + l[0], r[2] + r[1], r[3] - r[0], kt * l[5] - h * l[4], kt * r[5] + h * r[4]])
    x = np.linspace(0, 1, 201)
    y = np.zeros((6, 201))
    y[0] = 0.5
    ref = solve_bvp(rhs, ends, x, y, tol=1e-9, max_nodes=100000)
    air = {b: {"type": "convection", "h": h, "T_ext": T0} for b in ("left", "right")}
    spec = oven(d, (er, f"{e0}*exp((T-{T0})/{s})"), {}, {"left": {"type": "incident", "I0": I0}}, T0=T0, k=kt)
    spec["physics"][1]["boundaries"] = air
    res = quiet(spec)
    for z in (0.25, 0.6, 0.95):
        y = ref.sol(z)
        yield Check(f"temperature rise at {z * d * 1e3:g} mm (K)", res.value("T", z * d) - T0, y[4], 1e-6)
        yield Check(f"electric field at {z * d * 1e3:g} mm (V/m)", res.value("E_amp", z * d), E0 * math.hypot(y[0], y[1]), 1e-6)
    yield Check("transmitted", res.average("wave_out", "right"), float(np.sum(ref.sol(1.0)[:2] ** 2)), 1e-6)
    left, right = (h * float(ref.sol(z)[4]) for z in (0.0, 1.0))
    yield Check("absorbed (W/m2)", res.integral("Q_wave"), left + right, 1e-6)
