import math

import numpy as np

from . import Check, case, quiet

STEEL = {"E": 200e9, "nu": 0.3, "rho": 7850.0, "alpha": 12e-6, "k": 45.0}


@case("lame_cylinder", "Thick-walled cylinder under internal pressure", ["solid"],
      "Lame: hoop stress at the bore = p (Ro^2 + Ri^2)/(Ro^2 - Ri^2); plane strain radial displacement")
def lame_cylinder():
    Ri, Ro, p, E, nu = 0.05, 0.1, 50e6, 200e9, 0.3
    r = quiet({"geometry": {"template": "hollow_cylinder", "params": {"Ri": Ri, "Ro": Ro, "H": 0.02}},
               "mesh": {"h": 0.005}, "order": 3, "materials": {"domain": STEEL},
               "physics": [{"type": "solid", "boundaries": {"inner": {"type": "pressure", "p": p},
                                                              "bottom": {"type": "roller"}, "top": {"type": "roller"}}}]})
    A = p * Ri ** 2 / (Ro ** 2 - Ri ** 2)
    yield Check("hoop stress at the bore (Pa)", r.value("stt", [Ri, 0.01]), A * (1 + Ro ** 2 / Ri ** 2), 1e-4)
    yield Check("radial stress at mid wall (Pa)", r.value("srr", [0.075, 0.01]), A * (1 - Ro ** 2 / 0.075 ** 2), 5e-4)
    u = (1 + nu) / E * A * ((1 - 2 * nu) * Ri + Ro ** 2 / Ri)
    yield Check("bore displacement (m)", r.value("ur", [Ri, 0.01]), u, 1e-5)


@case("kirsch", "Stress concentration at a hole in a wide plate", ["solid"],
      "Kirsch (1898): peak stress = 3 x applied in an infinite plate. The plate here is 100 hole radii wide.")
def kirsch():
    r = quiet({"geometry": {"template": "plate_hole", "params": {"W": 0.4, "H": 0.4, "R": 0.004}}, "order": 3,
               "mesh": {"h": 0.04, "refine": {"hole": 0.0005}}, "materials": {"domain": STEEL},
               "physics": [{"type": "solid", "plane": "stress", "boundaries": {
                   "sym_x": {"type": "roller"}, "sym_y": {"type": "roller"},
                   "right": {"type": "traction", "f": ["1e6", "0"]}}}]})
    yield Check("peak stress / applied", r.value("sxx", [0, 0.004]) / 1e6, 3.0, 1.5e-3)
    yield Check("stress at the side of the hole / applied", r.value("syy", [0.004, 0]) / 1e6, -1.0, 2e-2)


@case("cantilever", "End-loaded cantilever", ["solid"],
      "Timoshenko beam: tip deflection = P L^3/(3 E I) + P L/(kappa G A), kappa = 5/6")
def cantilever():
    L, h, E, nu, P = 0.2, 0.01, 70e9, 0.3, 100.0       # P per metre of depth
    r = quiet({"geometry": {"template": "rectangle", "params": {"W": L, "H": h}}, "mesh": {"h": h / 2}, "order": 3,
               "materials": {"domain": {"E": E, "nu": nu}},
               "physics": [{"type": "solid", "plane": "stress", "boundaries": {
                   "left": {"type": "fixed"}, "right": {"type": "traction", "f": ["0", f"{-P / h}"]}}}]})
    I, G = h ** 3 / 12, E / (2 * (1 + nu))
    yield Check("tip deflection (m)", -r.value("uy", [L, h / 2]), P * L ** 3 / (3 * E * I) + P * L / (5 / 6 * G * h), 2e-3)
    yield Check("bending stress at the root surface, x = L/4 (Pa)", r.value("sxx", [L / 4, h]), P * 0.75 * L * (h / 2) / I, 2e-3)
    yield Check("support force (N/m)", r.inflow("uy", "left"), P, 1e-8)


@case("bimetal", "Two-layer strip bending when heated", ["solid"],
      "Timoshenko (1925) bimetal curvature")
def bimetal():
    L, h1, h2, E1, E2, a1, a2, dT = 0.1, 0.001, 0.0015, 200e9, 70e9, 12e-6, 23e-6, 80.0
    r = quiet({"geometry": {"template": "bilayer_beam", "params": {"L": L, "h1": h1, "h2": h2}}, "order": 3,
               "T_ref": 293.15 + dT,
               "materials": {"bottom_layer": {"E": E1, "nu": 0.3, "alpha": a1}, "top_layer": {"E": E2, "nu": 0.3, "alpha": a2}},
               "physics": [{"type": "solid", "plane": "stress", "alpha": "mat.alpha",
                            "boundaries": {"left": {"type": "fixed"}}}]})
    m, n, h = h1 / h2, E1 / E2, h1 + h2
    kappa = 6 * (a2 - a1) * dT * (1 + m) ** 2 / (h * (3 * (1 + m) ** 2 + (1 + m * n) * (m * m + 1 / (m * n))))
    # measured away from the clamp, from the deflection of the interface line
    x = np.linspace(0.3 * L, 0.9 * L, 13)
    w = r.value("uy", np.c_[x, np.full_like(x, h1)])
    yield Check("curvature (1/m)", abs(2 * np.polyfit(x, w, 2)[0]), kappa, 3e-3)


@case("thermal_cylinder", "Thermal stress in a pipe wall with a temperature drop", ["heat", "solid"],
      "Timoshenko and Goodier: hoop stress at the bore = E alpha dT/(2 (1-nu) ln(b/a)) (1 - 2 b^2/(b^2-a^2) ln(b/a))")
def thermal_cylinder():
    a, b, dT = 0.05, 0.1, 100.0
    E, nu, al = STEEL["E"], STEEL["nu"], STEEL["alpha"]
    r = quiet({"geometry": {"template": "hollow_cylinder", "params": {"Ri": a, "Ro": b, "H": 0.02}},
               "mesh": {"h": 0.005}, "order": 3, "materials": {"domain": STEEL},
               "physics": [{"type": "heat", "boundaries": {"inner": {"type": "temperature", "T": 293.15 + dT},
                                                             "outer": {"type": "temperature", "T": 293.15}}},
                           {"type": "solid", "alpha": "mat.alpha",
                            "boundaries": {"bottom": {"type": "roller"}, "top": {"type": "roller"}}}]})
    c, lg = E * al * dT / (2 * (1 - nu) * math.log(b / a)), math.log(b / a)
    yield Check("hoop stress at the bore (Pa)", r.value("stt", [a, 0.01]), c * (1 - 2 * b * b / (b * b - a * a) * lg), 1e-3)
    yield Check("hoop stress at the outside (Pa)", r.value("stt", [b, 0.01]), c * (1 - 2 * a * a / (b * b - a * a) * lg), 1e-3)


@case("large_cantilever", "Cantilever bent far beyond small deflections", ["solid"],
      "Elastica (Mattiasson 1981): at P L^2/(E I) = 4 the tip moves 0.66996 L sideways and 0.32894 L back")
def large_cantilever():
    L, h, E = 1.0, 0.02, 1e9
    I = h ** 3 / 12
    P = 4 * E * I / L ** 2
    r = quiet({"geometry": {"template": "rectangle", "params": {"W": L, "H": h}}, "mesh": {"h": h}, "order": 3,
               "parameters": {"load": P / h}, "materials": {"domain": {"E": E, "nu": 0.0}},
               "physics": [{"type": "solid", "large": True, "boundaries": {
                   "left": {"type": "fixed"}, "right": {"type": "traction", "f": ["0", "load"]}}}],
               "study": {"type": "stationary", "ramp": {"load": [P / h * f for f in (0.1, 0.25, 0.5, 0.75)]}}})
    yield Check("tip deflection / L", r.value("uy", [L, h / 2]) / L, 0.66996, 3e-3)
    yield Check("tip shortening / L", -r.value("ux", [L, h / 2]) / L, 0.32894, 3e-3)


@case("cantilever_modes", "Vibration frequencies of a cantilever", ["solid"],
      "Euler-Bernoulli: f = (beta L)^2/(2 pi L^2) sqrt(E I/(rho A)), beta L = 1.8751, 4.6941, 7.8548")
def cantilever_modes():
    L, h, E, rho = 0.4, 0.005, 70e9, 2700.0
    r = quiet({"geometry": {"template": "rectangle", "params": {"W": L, "H": h}}, "mesh": {"h": h}, "order": 3,
               "materials": {"domain": {"E": E, "nu": 0.3, "rho": rho}},
               "physics": [{"type": "solid", "plane": "stress", "boundaries": {"left": {"type": "fixed"}}}],
               "study": {"type": "modes", "n": 4}})
    for i, bl in enumerate((1.8751041, 4.6940911, 7.8547574)):
        f = bl ** 2 / (2 * math.pi * L ** 2) * math.sqrt(E * h * h / (12 * rho))
        yield Check(f"mode {i + 1} (Hz)", r.frequencies[i], f, 3e-3)


@case("bar_3d", "Bar pulled in 3D", ["solid"], "Uniform stress: elongation = F L/(E A), sides contract by nu x strain")
def bar_3d():
    E, nu, s = 70e9, 0.33, 50e6
    r = quiet({"geometry": {"template": "box", "params": {"Lx": 0.1, "Ly": 0.02, "Lz": 0.01}}, "mesh": {"h": 0.01},
               "materials": {"domain": {"E": E, "nu": nu}},
               "physics": [{"type": "solid", "boundaries": {
                   "left": {"type": "roller"}, "front": {"type": "roller"}, "bottom": {"type": "roller"},
                   "right": {"type": "traction", "f": [str(s), "0", "0"]}}}]})
    yield Check("elongation (m)", r.value("ux", [0.1, 0.01, 0.005]), s / E * 0.1, 1e-8)
    yield Check("sideways contraction (m)", -r.value("uy", [0.05, 0.02, 0.005]), nu * s / E * 0.02, 1e-8)
    yield Check("von Mises stress (Pa)", r.value("mises", [0.05, 0.01, 0.005]), s, 1e-8)
