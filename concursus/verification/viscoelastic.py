"""Polymers: nearly incompressible, viscoelastic, temperature shift, and true stress at large stretch.

The exact answers use the correspondence principle: in the Laplace domain a viscoelastic problem is the
elastic one with G(s) in place of G. With a sum of exponentials for G and a constant bulk modulus every
answer here is a ratio of two polynomials in s, so it is inverted exactly through its poles."""
import math

import numpy as np
from numpy.polynomial import Polynomial as Poly

from . import Check, case, quiet

E0, NU0 = 1e9, 0.35                                     # under a sudden load
G0, K = E0 / (2 * (1 + NU0)), E0 / (3 * (1 - 2 * NU0))
SHARES, TIMES = (0.3, 0.3, 0.3), (1.0, 20.0, 400.0)
SOLID = {"type": "solid", "relax_g": list(SHARES), "relax_tau": list(TIMES)}
RI, RO, P = 0.05, 0.1, 1e6                              # tube under internal pressure
LAME = P * RI ** 2 / (RO ** 2 - RI ** 2)


def _shear():
    """G(s) = N/D as polynomials in s."""
    D = Poly([1.0])
    for t in TIMES:
        D = D * Poly([1 / t, 1])
    N = (1 - sum(SHARES)) * D
    for i, g in enumerate(SHARES):
        part = Poly([0, g])
        for j, t in enumerate(TIMES):
            if j != i:
                part = part * Poly([1 / t, 1])
        N = N + part
    return G0 * N, D


def _step(num, den):
    """The answer in time to a load that is put on at once and stays, for the response num/den: a function of t."""
    poles = den.roots().real
    slope = den.deriv()
    rest = float(num(0.0) / den(0.0))
    c = [float(num(p) / (p * slope(p))) for p in poles]
    return lambda t: rest + sum(a * np.exp(p * np.asarray(t, float)) for a, p in zip(c, poles))


def _tube(mat, h, **more):
    study = more.pop("study", None)
    spec = {"geometry": {"template": "hollow_cylinder", "params": {"Ri": RI, "Ro": RO, "H": 0.02}}, "mesh": {"h": h}, "order": 3,
            "materials": {"domain": mat},
            "physics": [{"type": "solid", "boundaries": {"inner": {"type": "pressure", "p": P}, "bottom": {"type": "roller"},
                                                           "top": {"type": "roller"}}, **more}]}
    return quiet({**spec, "study": study} if study else spec)


@case("incompressible_tube", "Tube under pressure, Poisson's ratio 0.4999 and 0.5", ["solid"],
      "Lame: radial stress = A (1 - Ro^2/r^2), hoop stress = A (1 + Ro^2/r^2), whatever Poisson's ratio is")
def incompressible_tube():
    for nu in (0.4999, 0.5):
        r = _tube({"E": E0, "nu": nu}, 0.01, incompressible=True)
        rr = np.linspace(RI, RO, 21)
        at = np.c_[rr, np.full_like(rr, 0.007)]
        yield Check(f"largest error of the radial stress / pressure, nu = {nu}",
                    np.abs(r.value("srr", at) - LAME * (1 - RO ** 2 / rr ** 2)).max() / P, 0.0, 2e-3)
        yield Check(f"hoop stress at the bore, nu = {nu} (Pa)", r.value("stt", [RI, 0.01]), LAME * (1 + RO ** 2 / RI ** 2), 1e-3)
        yield Check(f"bore displacement, nu = {nu} (m)", r.value("ur", [RI, 0.01]),
                    (1 + nu) / E0 * LAME * ((1 - 2 * nu) * RI + RO ** 2 / RI), 2e-4)


@case("creeping_tube", "Polymer tube that creeps under a constant pressure", ["solid"],
      "Correspondence principle on the Lame solution (Lee, Radok and Woodward 1959), inverted through its poles")
def creeping_tube():
    N, D = _shear()
    # ur(bore) = A/2 (Ri/(K + G/3) + Ro^2/(G Ri))
    first, second = _step(D, K * D + N / 3), _step(D, N)
    exact = lambda t: LAME / 2 * (RI * first(t) + RO ** 2 / RI * second(t))
    times = [1.0, 20.0, 400.0, 10000.0]
    r = _tube({"E": E0, "nu": NU0}, 0.01, relax_g=SHARES, relax_tau=TIMES,
              study={"type": "transient", "times": times, "tol": 1e-4})
    yield Check("bore displacement at once (m)", r.at(0).value("ur", [RI, 0.01]), exact(0.0), 2e-4)
    for i, t in enumerate(times):
        yield Check(f"bore displacement at {t:g} s (m)", r.at(i + 1).value("ur", [RI, 0.01]), exact(t), 2e-4)
    yield Check("radial stress at mid wall in the end (Pa)", r.value("srr", [0.075, 0.01]), LAME * (1 - RO ** 2 / 0.075 ** 2), 1e-3)


@case("held_bar", "Polymer bar stretched at once and held", ["solid"],
      "Correspondence principle: E(s) = 9 K G(s)/(3 K + G(s)), inverted through its poles")
def held_bar():
    N, D = _shear()
    exact = _step(9 * K * N, 3 * K * D + N)
    times = [1.0, 20.0, 400.0, 10000.0]
    line = {"geometry": {"template": "line", "params": {"L": 1}}, "mesh": {"h": 0.25}}, ["0.01"], [0.5], [{"left": {"type": "fixed"}}]
    square = ({"geometry": {"template": "rectangle", "params": {"W": 1, "H": 1}}, "mesh": {"h": 0.5}}, ["0.01", ""], [0.5, 0.5],
              [{"left": {"type": "roller"}, "bottom": {"type": "roller"}}])
    for name, (shape, u, at, held), plane in (("1D", line, {}), ("plane stress", square, {"plane": "stress"})):
        r = quiet({**shape, "materials": {"domain": {"E": E0, "nu": NU0}},
                   "physics": [{**SOLID, **plane, "boundaries": {**held[0], "right": {"type": "displacement", "u": u}}}],
                   "study": {"type": "transient", "times": times, "tol": 1e-5}})
        for i, t in enumerate([0.0] + times):
            yield Check(f"stress at {t:g} s, {name} (Pa)", r.at(i).value("sxx", at), 0.01 * float(exact(t)), 3e-4)


@case("polymer_dma", "Polymer bar stretched back and forth", ["solid"],
      "Ferry, Viscoelastic Properties of Polymers: E* = 9 K G*/(3 K + G*) with G* = G(s = i w). "
      "The heat made per second is w E'' e^2/2")
def polymer_dma():
    N, D = _shear()
    for w in (0.05, 1.0):
        s = 1j * w
        G = N(s) / D(s)
        Es = 9 * K * G / (3 * K + G)
        cycle = 2 * math.pi / w
        # what is left of the start after 8 cycles changes slowly, so it drops out of the averages over the ninth
        times = [cycle * (8 + k / 16) for k in range(17)]
        r = quiet({"geometry": {"template": "line", "params": {"L": 1}}, "mesh": {"h": 0.5}, "materials": {"domain": {"E": E0, "nu": NU0}},
                   "physics": [{**SOLID, "boundaries": {"left": {"type": "fixed"},
                                                        "right": {"type": "displacement", "u": [f"0.01*sin({w}*t)"]}}}],
                   "study": {"type": "transient", "times": times, "tol": 1e-4, "dt_max": cycle / 60}})
        t = np.array(times[:-1])
        sig = np.array([r.at(i + 1).value("sxx", [0.5]) for i in range(16)])
        heat = np.array([r.at(i + 1).value("Q_visc", [0.5]) for i in range(16)])
        yield Check(f"storage modulus at {w:g} rad/s (Pa)", 2 * np.mean(sig * np.sin(w * t)) / 0.01, Es.real, 2e-3)
        yield Check(f"loss modulus at {w:g} rad/s (Pa)", 2 * np.mean(sig * np.cos(w * t)) / 0.01, Es.imag, 2e-3)
        yield Check(f"heat made at {w:g} rad/s (W/m3)", heat.mean(), w * Es.imag * 0.01 ** 2 / 2, 3e-3)


@case("cooled_film", "Clamped polymer film that is cooled through its glass transition", ["solid"],
      "Reduced time with the Williams-Landel-Ferry shift (Morland and Lee 1960): stress = - integral of R(xi - xi') alpha dT, "
      "R(s) = 18 K G/(3 K + 4 G)")
def cooled_film():
    from scipy.integrate import quad
    C1, C2, Tr, hot, rate, alpha = 17.44, 51.6, 373.15, 393.15, 0.05, 7e-5
    N, D = _shear()
    R = _step(18 * K * N, 3 * K * D + 4 * N)
    aT = lambda T: 10 ** (-C1 * (T - Tr) / (C2 + T - Tr))
    times = [200.0, 300.0, 400.0, 500.0, 600.0]         # 110, 105, 100, 95 and 90 degC
    r = quiet({"geometry": {"template": "rectangle", "params": {"W": 1, "H": 1}}, "mesh": {"h": 0.5}, "T_ref": f"{hot} - {rate}*t",
               "materials": {"domain": {"E": E0, "nu": NU0}},
               "physics": [{**SOLID, "alpha": alpha, "T_strain_ref": hot, "shift": "wlf", "T_shift": Tr, "C1": C1, "C2": C2,
                            "boundaries": {s: {"type": "roller"} for s in ("left", "right", "bottom")}}],
               "study": {"type": "transient", "times": times, "tol": 1e-5}})
    clock = lambda a, b: quad(lambda t: 1 / aT(hot - rate * t), a, b, epsrel=1e-11, limit=400)[0]
    for i, t in enumerate(times):
        exact = quad(lambda s: float(R(clock(s, t))) * alpha * rate, 0, t, epsrel=1e-8, limit=400,
                     points=[t - 50, t - 5, t - 0.5])[0]
        yield Check(f"stress at {hot - rate * t - 273.15:g} degC (Pa)", r.at(i + 1).value("sxx", [0.5, 0.5]), exact, 1e-3)


@case("large_stretch", "True stress in a block stretched far", ["solid"],
      "St. Venant-Kirchhoff bar: S = E (L^2 - 1)/2, sideways stretch^2 = 1 - nu (L^2 - 1), true stress = S L/(sideways stretch^2)")
def large_stretch():
    E, nu = 1e6, 0.3
    for L in (0.8, 1.5):
        r = quiet({"geometry": {"template": "box", "params": {"Lx": 1, "Ly": 1, "Lz": 1}}, "mesh": {"h": 1.0},
                   "materials": {"domain": {"E": E, "nu": nu}}, "parameters": {"d": L - 1},
                   "physics": [{"type": "solid", "large": True, "boundaries": {
                       "left": {"type": "roller"}, "front": {"type": "roller"}, "bottom": {"type": "roller"},
                       "right": {"type": "displacement", "u": ["d", "", ""]}}}],
                   "study": {"type": "stationary", "ramp": {"d": [(L - 1) * f for f in (0.25, 0.5, 0.75)]}}})
        side = 1 - nu * (L * L - 1)
        yield Check(f"true stress at {L:g} times the length (Pa)", r.value("sxx", [0.5] * 3), E * (L * L - 1) / 2 * L / side, 1e-6)
        yield Check(f"volume over volume before at {L:g} times the length", r.value("volume_ratio", [0.5] * 3), L * side, 1e-6)
