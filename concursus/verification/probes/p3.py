import math, sys, traceback
import numpy as np
from ...solver import solve
from . import chk


# ---------------- solid
def solid_self_weight():
    E, rho, g, W, H = 2e9, 1200.0, 9.80665, 0.1, 0.5
    r = solve({"geometry": {"template": "rectangle", "params": {"W": W, "H": H}}, "materials": {"domain": {"E": E, "nu": 0.0, "rho": rho}},
               "physics": [{"type": "solid", "plane": "stress", "force": ["0", "-mat.rho*g_const"],
                            "boundaries": {"bottom": {"type": "fixed"}}}]})
    chk("solid", "column under its own weight: top settles rho g H^2/(2E) (body force)", -r.value("uy", [W / 2, H]), rho * g * H * H / (2 * E))
    chk("solid", "column under its own weight: stress at the base", r.value("syy", [W / 2, 0.0]), -rho * g * H)

def solid_spring_and_displacement():
    E, s, kspr, W, H = 1e9, 2e5, 4e7, 0.2, 0.05
    r = solve({"geometry": {"template": "rectangle", "params": {"W": W, "H": H}}, "materials": {"domain": {"E": E, "nu": 0.0}},
               "physics": [{"type": "solid", "plane": "stress", "boundaries": {
                   "left": {"type": "spring", "k": kspr}, "bottom": {"type": "roller"},
                   "right": {"type": "traction", "f": [str(s), "0"]}}}]})
    chk("solid", "spring support: displacement = traction / stiffness", r.value("ux", [0.0, H / 2]), s / kspr)
    d = 1e-4
    r = solve({"geometry": {"template": "rectangle", "params": {"W": W, "H": H}}, "materials": {"domain": {"E": E, "nu": 0.3}},
               "physics": [{"type": "solid", "plane": "stress", "boundaries": {
                   "left": {"type": "roller"}, "bottom": {"type": "roller"},
                   "right": {"type": "displacement", "u": [str(d), ""]}}}]})
    chk("solid", "prescribed displacement, plane stress: sxx = E d/L", r.value("sxx", [W / 2, H / 2]), E * d / W)
    chk("solid", "prescribed displacement, plane stress: lateral strain = -nu d/L", r.value("uy", [W / 2, H]), -0.3 * d / W * H)
    r = solve({"geometry": {"template": "rectangle", "params": {"W": W, "H": H}}, "materials": {"domain": {"E": E, "nu": 0.3}},
               "physics": [{"type": "solid", "plane": "strain", "boundaries": {
                   "left": {"type": "roller"}, "bottom": {"type": "roller"},
                   "right": {"type": "displacement", "u": [str(d), ""]}}}]})
    chk("solid", "prescribed displacement, plane strain: sxx = E d/(L (1-nu^2))", r.value("sxx", [W / 2, H / 2]), E * d / W / (1 - 0.09))
    chk("solid", "plane strain: szz = nu sxx", r.value("szz", [W / 2, H / 2]), 0.3 * E * d / W / (1 - 0.09))
    chk("solid", "plane strain uniaxial: von Mises", r.value("mises", [W / 2, H / 2]), E * d / W / (1 - 0.09) * math.sqrt(1 - 0.3 + 0.09))

def solid_constrained_thermal_and_swelling():
    E, nu, al, dT = 70e9, 0.3, 23e-6, 50.0
    base = {"geometry": {"template": "rectangle", "params": {"W": 0.1, "H": 0.02}}, "T_ref": 293.15 + dT,
            "materials": {"domain": {"E": E, "nu": nu, "alpha": al}}}
    bc = {"left": {"type": "roller"}, "right": {"type": "roller"}, "bottom": {"type": "roller"}}
    r = solve({**base, "physics": [{"type": "solid", "plane": "stress", "alpha": "mat.alpha", "boundaries": bc}]})
    chk("solid", "heated bar held at both ends, plane stress: sxx = -E alpha dT", r.value("sxx", [0.05, 0.01]), -E * al * dT)
    r = solve({**base, "physics": [{"type": "solid", "plane": "strain", "alpha": "mat.alpha", "boundaries": bc}]})
    chk("solid", "heated bar held at both ends, plane strain: sxx = -E alpha dT/(1-nu)", r.value("sxx", [0.05, 0.01]), -E * al * dT / (1 - nu))
    chk("solid", "same, plane strain: szz = -E alpha dT/(1-nu)", r.value("szz", [0.05, 0.01]), -E * al * dT / (1 - nu))
    e0 = 0.002
    r = solve({**base, "physics": [{"type": "solid", "plane": "stress", "swelling": e0, "boundaries": bc}]})
    chk("solid", "swelling strain, held bar, plane stress: sxx = -E e0", r.value("sxx", [0.05, 0.01]), -E * e0)
    r = solve({**base, "physics": [{"type": "solid", "plane": "stress", "swelling": e0, "boundaries": {"left": {"type": "roller"}, "bottom": {"type": "roller"}}}]})
    chk("solid", "free swelling: elongation = e0 L", r.value("ux", [0.1, 0.01]), e0 * 0.1)

def solid_pure_shear():
    E, nu, gam = 1e9, 0.25, 1e-3
    G = E / (2 * (1 + nu))
    S = {"type": "displacement", "u": ["gam*y", "0"]}
    r = solve({"geometry": {"template": "rectangle", "params": {"W": 1.0, "H": 1.0}}, "parameters": {"gam": gam},
               "materials": {"domain": {"E": E, "nu": nu}},
               "physics": [{"type": "solid", "boundaries": {b: S for b in ("left", "right", "top", "bottom")}}]})
    chk("solid", "pure shear: sxy = G gamma", r.value("sxy", [0.5, 0.5]), G * gam)
    chk("solid", "pure shear: von Mises = sqrt(3) G gamma", r.value("mises", [0.5, 0.5]), math.sqrt(3) * G * gam)

def solid_3d_bending():
    L, b, h, E, nu, P = 0.2, 0.01, 0.01, 70e9, 0.0, 10.0
    r = solve({"geometry": {"template": "box", "params": {"Lx": L, "Ly": b, "Lz": h}}, "mesh": {"h": 0.01}, "order": 3,
               "materials": {"domain": {"E": E, "nu": nu}},
               "physics": [{"type": "solid", "boundaries": {"left": {"type": "fixed"},
                                                              "right": {"type": "traction", "f": ["0", "0", str(-P / (b * h))]}}}]})
    I, G = b * h ** 3 / 12, E / (2 * (1 + nu))
    chk("solid", "3D cantilever: tip deflection (Timoshenko beam)", -r.value("uz", [L, b / 2, h / 2]), P * L ** 3 / (3 * E * I) + P * L / (5 / 6 * G * b * h))
    chk("solid", "3D cantilever: bending stress at x = L/4, top fibre", r.value("sxx", [L / 4, b / 2, h]), P * 0.75 * L * (h / 2) / I)

def solid_large_with_poisson():
    # uniform uniaxial stretch, St Venant-Kirchhoff, plane strain: analytic nominal stress for stretch lam with lateral free.
    E, nu, lam = 1e6, 0.3, 1.3
    mu_, la = E / (2 * (1 + nu)), E * nu / ((1 + nu) * (1 - 2 * nu))
    Exx = 0.5 * (lam ** 2 - 1)
    # plane strain Ezz=0; Syy = 0 -> la(Exx+Eyy) + 2 mu Eyy = 0
    Eyy = -la * Exx / (la + 2 * mu_)
    Sxx = la * (Exx + Eyy) + 2 * mu_ * Exx
    P11 = lam * Sxx                                # first Piola (force per reference area)
    lam_y = math.sqrt(1 + 2 * Eyy)
    W, H = 1.0, 0.2
    r = solve({"geometry": {"template": "rectangle", "params": {"W": W, "H": H}}, "parameters": {"d": (lam - 1) * W},
               "materials": {"domain": {"E": E, "nu": nu}},
               "physics": [{"type": "solid", "large": True, "boundaries": {
                   "left": {"type": "roller"}, "bottom": {"type": "roller"}, "right": {"type": "displacement", "u": ["d", ""]}}}],
               "study": {"type": "stationary", "ramp": {"d": [0.1 * (lam - 1) * W, 0.5 * (lam - 1) * W]}}})
    chk("solid", "large stretch 30 %, nu = 0.3: lateral contraction", r.value("uy", [W / 2, H]) / H, lam_y - 1)
    chk("solid", "large stretch 30 %, nu = 0.3: pulling force per reference area", r.inflow("ux", "right") / H, P11)

def solid_axial_modes():
    # free-free? use fixed-free bar longitudinal mode via plane stress nu = 0: f = c/(4L), c = sqrt(E/rho); lowest bending much lower, so compare by looking for it in the list
    L, h, E, rho = 0.2, 0.05, 70e9, 2700.0
    r = solve({"geometry": {"template": "rectangle", "params": {"W": L, "H": h}}, "mesh": {"h": h / 4}, "order": 3,
               "materials": {"domain": {"E": E, "nu": 0.0, "rho": rho}},
               "physics": [{"type": "solid", "plane": "stress", "boundaries": {"left": {"type": "fixed"}}}],
               "study": {"type": "modes", "n": 6}})
    f = math.sqrt(E / rho) / (4 * L)
    best = min(r.frequencies, key=lambda x: abs(x - f))
    chk("solid", "longitudinal mode of a fixed-free bar is among the modes (clamp stiffens slightly)", best, f)

