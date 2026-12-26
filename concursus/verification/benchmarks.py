"""Published test problems, and exact solutions for features no other case reaches.

The allowed errors were set before the final runs: 0.5 % for the driven cavity, the flag's bending and the NAFEMS
temperatures, 1 % for forces on the flag and NAFEMS stresses and frequencies, 0.3 % to 0.5 % for exact solutions.
"""
import math

import numpy as np

from . import Check, case, quiet

WALL = {"type": "wall"}
MU0 = 1.25663706127e-6


@case("lid_cavity", "Square cavity driven by its lid, Re = 100 and 1000", ["flow"],
      "Spectral solutions by Botella and Peyret (1998), as tabulated by Marchi, Suero and Araki (2009): extremes of the "
      "velocity on the two centre lines and the velocity at the centre, relative to the speed of the lid")
def lid_cavity():
    s = np.linspace(0, 1, 2001)[1:-1]
    for Re, h, ref in ((100, 0.08, (-0.2140424, -0.2538030, 0.1795728, -0.2091491, 0.0575366)),
                       (1000, 0.05, (-0.3885698, -0.5270771, 0.3769471, -0.0620561, 0.0257995))):
        sides = ("left", "right", "top", "bottom")
        r = quiet({"geometry": {"template": "rectangle"}, "mesh": {"h": h, "refine": {b: h / 4 for b in sides}}, "order": 3,
                   "materials": {"domain": {"rho": 1.0, "mu": 1 / Re}},
                   "physics": [{"type": "flow", "boundaries": {"top": {"type": "velocity", "u": ["1", "0"]},
                                                                 "left": WALL, "right": WALL, "bottom": WALL}}]})
        u, v = r.value("u", np.c_[0 * s + 0.5, s]), r.value("v", np.c_[s, 0 * s + 0.5])
        got = (u.min(), v.min(), v.max(), r.value("u", [0.5, 0.5]), r.value("v", [0.5, 0.5]))
        for what, g, want in zip(("smallest u on the vertical centre line", "smallest v on the horizontal one", "largest v on it",
                                  "u at the centre", "v at the centre"), got, ref):
            yield Check(f"Re = {Re}: {what}", float(g), want, 5e-3)


def _flag(hole):
    """A cylinder with an elastic bar behind it: either the hole both make in a channel, or the bar alone."""
    if hole:
        return {"dim": 2, "shapes": [{"kind": "rectangle", "w": 2.5, "h": 0.41},
                                     {"kind": "circle", "op": "cut", "x": 0.2, "y": 0.2, "r": 0.05, "boundary": "body"},
                                     {"kind": "rectangle", "op": "cut", "x": 0.2, "y": 0.19, "w": 0.4, "h": 0.02, "boundary": "body"}]}
    return {"dim": 2, "shapes": [{"kind": "rectangle", "x": 0.2, "y": 0.19, "w": 0.4, "h": 0.02},
                                 {"kind": "circle", "op": "cut", "x": 0.2, "y": 0.2, "r": 0.05, "boundary": "clamp"}]}


@case("flag_drag", "Flow around a cylinder with a stiff bar behind it, Re = 20 and 100", ["flow"],
      "Turek and Hron (2006), tests CFD1 and CFD2: drag 14.29 and 136.7 N/m, lift 1.119 and 10.53 N/m on cylinder and bar together")
def flag_drag():
    for name, U, drag, lift in (("CFD1", 0.2, 14.29, 1.119), ("CFD2", 1.0, 136.7, 10.53)):
        r = quiet({"geometry": _flag(True), "mesh": {"h": 0.035, "refine": {"body": 0.0044}}, "order": 3,
                   "materials": {"domain": {"rho": 1000, "mu": 1.0}},
                   "physics": [{"type": "flow", "boundaries": {
                       "left": {"type": "inlet", "U_mean": U}, "top": WALL, "bottom": WALL, "body": WALL,
                       "right": {"type": "pressure", "normal_flow": False}}}]})
        yield Check(f"{name}: drag (N/m)", -r.inflow("u", "body"), drag, 1e-2)
        yield Check(f"{name}: lift (N/m)", -r.inflow("v", "body"), lift, 1e-2)


@case("flag_bending", "Elastic bar behind a cylinder, bent by its own weight", ["solid"],
      "Turek and Hron (2006), tests CSM1 and CSM2, large displacements of a St. Venant-Kirchhoff material in plane strain: "
      "the tip moves (-7.187, -66.10) mm and (-0.4690, -16.97) mm")
def flag_bending():
    for name, G, ux, uy in (("CSM1", 0.5e6, -7.187e-3, -66.10e-3), ("CSM2", 2e6, -0.4690e-3, -16.97e-3)):
        r = quiet({"geometry": _flag(False), "mesh": {"h": 0.005}, "order": 3, "parameters": {"g": 2.0},
                   "materials": {"domain": {"E": 2.8 * G, "nu": 0.4}},
                   "physics": [{"type": "solid", "large": True, "force": ["0", "-1000*g"], "boundaries": {"clamp": {"type": "fixed"}}}],
                   "study": {"type": "stationary", "ramp": {"g": [0.2, 0.6, 1.2]}}})
        tip = [0.6 - 1e-9, 0.2]
        yield Check(f"{name}: tip moves back (m)", r.value("ux", tip), ux, 5e-3)
        yield Check(f"{name}: tip sinks (m)", r.value("uy", tip), uy, 5e-3)


@case("nafems_heat", "Two NAFEMS heat problems: a swinging wall temperature, and a cooled plate", ["heat"],
      "NAFEMS test T3: 36.60 degC at 0.08 m after 32 s in a bar whose end follows 100 sin(pi t/40). Test T4: 18.3 degC at a point of "
      "a plate cooled by convection on two sides")
def nafems_heat():
    r = quiet({"geometry": {"template": "line", "params": {"L": 0.1}}, "mesh": {"h": 0.002}, "T_ref": 0,
               "materials": {"domain": {"k": 35, "cp": 440.5, "rho": 7200}},
               "physics": [{"type": "heat", "initial": {"T": 0}, "boundaries": {
                   "left": {"type": "temperature", "T": 0}, "right": {"type": "temperature", "T": "100*sin(pi*t/40)"}}}],
               "study": {"type": "transient", "times": [32], "tol": 1e-6}})
    yield Check("T3: temperature at 0.08 m after 32 s (degC)", r.value("T", 0.08), 36.60, 5e-3)
    cooled = {"type": "convection", "h": 750, "T_ext": 0}
    r = quiet({"geometry": {"template": "rectangle", "params": {"W": 0.6, "H": 1.0}}, "mesh": {"h": 0.05, "refine": {"bottom": 0.01}},
               "order": 3, "materials": {"domain": {"k": 52}},
               "physics": [{"type": "heat", "boundaries": {"bottom": {"type": "temperature", "T": 100}, "right": cooled, "top": cooled}}]})
    yield Check("T4: temperature on the cooled side, 0.2 m up (degC)", r.value("T", [0.6, 0.2]), 18.3, 5e-3)


@case("nafems_solids", "Two NAFEMS solid problems: stress in an elliptic plate, vibration of a tapered one", ["solid"],
      "NAFEMS test LE1: 92.7 MPa beside the hole of an elliptic plate pulled at its edge. Test FV32: 44.623, 130.03, 162.70, 246.05, "
      "379.90 and 391.44 Hz for a clamped tapered plate moving in its plane")
def nafems_solids():
    r = quiet({"geometry": {"dim": 2, "shapes": [
                   {"kind": "ellipse", "rx": 3.25, "ry": 2.75, "boundary": "outer"},
                   {"kind": "ellipse", "op": "cut", "rx": 2, "ry": 1, "boundary": "hole"},
                   {"kind": "rectangle", "op": "cut", "x": -4, "y": -4, "w": 4, "h": 8, "boundary": "middle_x"},
                   {"kind": "rectangle", "op": "cut", "x": -1, "y": -4, "w": 5, "h": 4, "boundary": "middle_y"}]},
               "mesh": {"h": 0.15, "refine": {"hole": 0.05}}, "order": 3, "materials": {"domain": {"E": 210e9, "nu": 0.3}},
               "physics": [{"type": "solid", "plane": "stress", "boundaries": {
                   "middle_x": {"type": "roller"}, "middle_y": {"type": "roller"}, "outer": {"type": "pressure", "p": -10e6}}}]})
    yield Check("LE1: stress along the hole at (2, 0) (Pa)", r.value("syy", [2, 0]), 92.7e6, 1e-2)
    r = quiet({"geometry": {"dim": 2, "shapes": [{"kind": "polygon", "points": [[0, -2.5], [10, -0.5], [10, 0.5], [0, 2.5]]}],
                            "select": {"root": "x < 1e-6"}}, "mesh": {"h": 1.0}, "order": 3,
               "materials": {"domain": {"E": 200e9, "nu": 0.3, "rho": 8000}},
               "physics": [{"type": "solid", "plane": "stress", "boundaries": {"root": {"type": "fixed"}}}],
               "study": {"type": "modes", "n": 6}})
    for i, (f, ref) in enumerate(zip(r.frequencies, (44.623, 130.03, 162.70, 246.05, 379.90, 391.44)), 1):
        yield Check(f"FV32: frequency {i} (Hz)", f, ref, 1e-2)


@case("power_law_couette", "Shear-thinning fluid between a turning and a still cylinder", ["flow"],
      "Power law, creeping flow: angular velocity = W (r^(-2/n) - Ro^(-2/n))/(Ri^(-2/n) - Ro^(-2/n)), torque per length = "
      "2 pi Ri^2 K (shear rate at Ri)^n. The viscosity varies and the streamlines are curved, so the full viscous stress is needed")
def power_law_couette():
    Ri, Ro, W, K, n = 0.01, 0.02, 10.0, 2.0, 0.5
    s = 2 / n
    span = Ri ** -s - Ro ** -s
    r = quiet({"geometry": {"template": "annulus", "params": {"Ri": Ri, "Ro": Ro}}, "mesh": {"h": 0.0015}, "order": 3,
               "parameters": {"W": W, "Kc": K, "n": n}, "materials": {"domain": {"rho": 1000}},
               "physics": [{"type": "flow", "inertia": False, "mu": "Kc*max(shear_rate,1e-3)^(n-1)",
                            "initial": {"u": "-0.5*W*y", "v": "0.5*W*x"},
                            "boundaries": {"inner": {"type": "velocity", "u": ["-W*y", "W*x"]}, "outer": WALL}}]})
    for x in (0.013, 0.016):
        yield Check(f"speed at r = {x} m (m/s)", r.value("v", [x, 0]), W * (x ** -s - Ro ** -s) / span * x, 3e-3)
    yield Check("shear rate at mid gap (1/s)", r.value("shear_rate", [0.015, 0]), W * s * 0.015 ** -s / span, 3e-3)
    torque = 2 * math.pi * Ri ** 2 * K * (W * s * Ri ** -s / span) ** n
    yield Check("heat from friction = torque x speed (W/m)", r.integral("Q_viscous"), torque * W, 3e-3)


@case("saturating_wire", "Wire in iron that saturates", ["magnetic"],
      "Ampere: H = I/(2 pi r) whatever the material, and B follows from B = mu0 mu_r(B) H, solved by root finding for "
      "mu_r = 1 + 999/(1 + (B/0.8 T)^4)")
def saturating_wire():
    from scipy.optimize import brentq
    R, current = 0.001, 200.0
    r = quiet({"geometry": {"template": "wire_in_box", "params": {"R": R, "Rb": 0.03}}, "mesh": {"h": 0.002, "refine": {"conductor": R / 4}},
               "order": 3, "materials": {"conductor": {"mu_r": 1.0}, "medium": {"mu_r": "1+999/(1+(Bnorm/0.8)^4)"}},
               "physics": [{"type": "magnetic", "per_domain": {"conductor": {"J": current / (math.pi * R * R)}},
                            "boundaries": {"outer": {"type": "insulation"}}}]})
    for x in (0.002, 0.005, 0.02):
        H = current / (2 * math.pi * x)
        B = brentq(lambda b: b - MU0 * (1 + 999 / (1 + (b / 0.8) ** 4)) * H, 0, 10)
        yield Check(f"flux density {1e3 * x:g} mm from the axis (T)", r.value("Bnorm", [0, x]), B, 3e-3)


@case("square_coax", "Capacitance of a square conductor inside a square one", ["electrostatics"],
      "Capacitance per length over eps0, exact by conformal mapping, tabulated by Hakula, Rasila and Vuorinen (2011): 4.134487, 10.234093 and "
      "34.234915 for an inner side of 0.2, 0.5 and 0.8 of the outer one")
def square_coax():
    for a, ref in ((0.2, 4.134487024234), (0.5, 10.234092569368), (0.8, 34.234915198773)):
        r = quiet({"geometry": {"dim": 2, "shapes": [
                       {"kind": "rectangle", "x": -1, "y": -1, "w": 2, "h": 2, "boundary": "outer"},
                       {"kind": "rectangle", "op": "cut", "x": -a, "y": -a, "w": 2 * a, "h": 2 * a, "boundary": "inner"}]},
                   "mesh": {"h": 0.1, "refine": {"inner": 0.02}}, "order": 3, "materials": {"domain": {"eps_r": 1.0}},
                   "physics": [{"type": "electrostatics", "boundaries": {"inner": {"type": "potential", "V": 1.0},
                                                                           "outer": {"type": "ground"}}}]})
        yield Check(f"side ratio {a}: capacitance / eps0", r.inflow("V", "inner") / 8.8541878188e-12, ref, 3e-3)


@case("fisher_wave", "Front that grows and spreads at a constant speed", ["species"],
      "Ablowitz and Zeppetella (1979): dc/dt = c'' + c (1 - c) has the exact wave c = (1 + exp((x - 5 t/sqrt(6))/sqrt(6)))^(-2)")
def fisher_wave():
    r = quiet({"geometry": {"template": "line", "params": {"L": 60}}, "mesh": {"h": 0.2}, "order": 3,
               "physics": [{"type": "species", "species": {"c": {"D": 1.0, "R": "c*(1-c)"}}, "velocity": "none",
                            "initial": {"c": "(1+exp((x-15)/sqrt(6)))^(-2)"},
                            "boundaries": {"left": {"type": "concentration", "c": "(1+exp((x-15)/sqrt(6)-5*t/6))^(-2)"}}}],
               "study": {"type": "transient", "times": [10.0], "tol": 1e-7}})
    middle = 15 + 50 / math.sqrt(6)
    for dx in (-5.0, 0.0, 5.0):
        yield Check(f"concentration {dx:+g} from the middle of the front", r.value("c", middle + dx), (1 + math.exp(dx / math.sqrt(6))) ** -2, 5e-3)
