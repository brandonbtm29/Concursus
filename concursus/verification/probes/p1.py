"""Auditor's own checks of features the suite does not cover. Each reference is a closed-form result."""
import math, sys, traceback
import numpy as np
from ...solver import solve
from . import chk

# ---------------- species
def species_danckwerts_reactor():
    v, D, k, L = 0.01, 0.002, 0.02, 1.0
    Pe, Da = v * L / D, k * L / v
    a = math.sqrt(1 + 4 * Da / Pe)
    ref = 4 * a * math.exp(Pe / 2) / ((1 + a) ** 2 * math.exp(a * Pe / 2) - (1 - a) ** 2 * math.exp(-a * Pe / 2))
    r = solve({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 400},
               "physics": [{"type": "species", "species": {"c": {"D": D, "R": f"-{k}*c"}}, "velocity": [v],
                            "boundaries": {"left": {"type": "inflow", "c_in": 1.0}}}]})
    chk("species", "Danckwerts reactor outlet c/c0 (inflow BC + reaction + dispersion)", r.value("c", L), ref)
    # inlet jump: c(0+) = c_in - (D/v) dc/dx  -> closed-form value at inlet
    m1, m2 = Pe / 2 * (1 + a), Pe / 2 * (1 - a)
    # c(x) = A exp(m1 x) + B exp(m2 x); BCs: c - (1/Pe)c' = 1 at 0, c' = 0 at 1
    A = np.linalg.solve([[1 - m1 / Pe, 1 - m2 / Pe], [m1 * math.exp(m1), m2 * math.exp(m2)]], [1.0, 0.0])
    chk("species", "Danckwerts reactor inlet c/c0", r.value("c", 0.0), A[0] + A[1])

def species_flux_and_transfer():
    D, L, N = 2e-9, 1e-3, 3e-6
    r = solve({"geometry": {"template": "line", "params": {"L": L}},
               "physics": [{"type": "species", "species": {"c": {"D": D}}, "velocity": "none",
                            "boundaries": {"left": {"type": "flux", "N": N}, "right": {"type": "concentration", "c": 0}}}]})
    chk("species", "flux BC: c at the fed wall", r.value("c", 0.0), N * L / D)
    kc, c0 = 4e-6, 5.0
    r = solve({"geometry": {"template": "line", "params": {"L": L}},
               "physics": [{"type": "species", "species": {"c": {"D": D}}, "velocity": "none",
                            "boundaries": {"left": {"type": "concentration", "c": c0},
                                           "right": {"type": "transfer", "k": kc, "c_ext": 0}}}]})
    chk("species", "transfer BC: flux through film in series", r.inflow("c", "left"), c0 / (L / D + 1 / kc))

def species_two_species_reaction():
    # A -> B, equal D, slab with A fixed at left, B fixed 0 at left, no flux right: A + B = A0 everywhere
    D, k, L, A0 = 1e-9, 0.01, 1e-3, 2.0
    r = solve({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 200},
               "physics": [{"type": "species", "species": {"A": {"D": D, "R": f"-{k}*A"}, "B": {"D": D, "R": f"{k}*A"}},
                            "velocity": "none",
                            "boundaries": {"left": [{"type": "concentration", "c": A0, "species": "A"},
                                                    {"type": "concentration", "c": 0, "species": "B"}]}}]})
    phi = L * math.sqrt(k / D)
    chk("species", "A at the closed end (slab Thiele)", r.value("A", L), A0 / math.cosh(phi))
    chk("species", "A + B at the closed end", r.value("A", L) + r.value("B", L), A0)

# ---------------- heat
def heat_transient_convection():
    k, rho, cp, L, h, Ti, Tf = 2.0, 2000.0, 1000.0, 0.05, 40.0, 400.0, 300.0
    Bi, al = h * L / k, k / (rho * cp)
    from scipy.optimize import brentq
    zs = [brentq(lambda z: z * math.tan(z) - Bi, n * math.pi + 1e-9, n * math.pi + math.pi / 2 - 1e-9) for n in range(40)]
    def theta(x, t):
        Fo = al * t / L ** 2
        return sum(4 * math.sin(z) / (2 * z + math.sin(2 * z)) * math.exp(-z * z * Fo) * math.cos(z * x / L) for z in zs)
    times = [500.0, 2000.0]
    r = solve({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 100},
               "materials": {"domain": {"k": k, "rho": rho, "cp": cp}}, "T_ref": Ti,
               "physics": [{"type": "heat", "boundaries": {"right": {"type": "convection", "h": h, "T_ext": Tf}}}],
               "study": {"type": "transient", "times": times}})
    for i, t in enumerate(times, 1):
        r.at(i)
        for x in (0.0, L):
            chk("heat", f"slab with convection (Bi=1), default time tolerance: T-Tf at x={x}, t={t}", r.value("T", x) - Tf, (Ti - Tf) * theta(x, t))

def heat_anisotropic():
    r = solve({"geometry": {"template": "rectangle", "params": {"W": 2.0, "H": 1.0}}, "materials": {"domain": {"k": 1.0}},
               "physics": [{"type": "heat", "k": ["2", "5"], "boundaries": {"left": {"type": "temperature", "T": 310},
                                                                            "right": {"type": "temperature", "T": 300}}}]})
    chk("heat", "anisotropic k: flow along x uses kx", r.inflow("T", "left"), 2 * 10 / 2.0 * 1.0)
    r = solve({"geometry": {"template": "rectangle", "params": {"W": 2.0, "H": 1.0}}, "materials": {"domain": {"k": 1.0}},
               "physics": [{"type": "heat", "k": ["2", "5"], "boundaries": {"bottom": {"type": "temperature", "T": 310},
                                                                            "top": {"type": "temperature", "T": 300}}}]})
    chk("heat", "anisotropic k: flow along y uses ky", r.inflow("T", "bottom"), 5 * 10 / 1.0 * 2.0)

def heat_coated_sphere():
    Rc, tc, Q, kc, ks, Ts = 0.5e-3, 50e-6, 2e8, 0.5, 0.1, 300.0
    Ro = Rc + tc
    r = solve({"geometry": {"template": "coated_sphere", "params": {"R": Rc, "tc": tc}}, "order": 3,
               "materials": {"core": {"k": kc}, "coating": {"k": ks}},
               "physics": [{"type": "heat", "per_domain": {"core": {"Q": Q}},
                            "boundaries": {"surface": {"type": "temperature", "T": Ts}}}]})
    ref = Q * Rc ** 2 / (6 * kc) + Q * Rc ** 3 / (3 * ks) * (1 / Rc - 1 / Ro)
    chk("heat", "two-material sphere with source in the core: centre rise", r.value("T", [0, 0]) - Ts, ref)
    chk("heat", "two-material sphere: heat leaving", -r.inflow("T", "surface"), Q * 4 / 3 * math.pi * Rc ** 3)

def heat_thickness_area():
    k, Ri, Ro = 16.0, 0.01, 0.03
    ref = 2 * math.pi * k * 50 / math.log(Ro / Ri)
    r = solve({"geometry": {"template": "annulus", "params": {"Ri": Ri, "Ro": Ro}}, "materials": {"domain": {"k": k}},
               "order": 3, "thickness": 0.5,
               "physics": [{"type": "heat", "boundaries": {"inner": {"type": "temperature", "T": 350},
                                                             "outer": {"type": "temperature", "T": 300}}}]})
    chk("heat", "2D thickness 0.5 m scales the total", r.inflow("T", "inner"), 0.5 * ref, )
    r = solve({"geometry": {"template": "line", "params": {"L": 0.1, "area": 2.0}}, "materials": {"domain": {"k": 1.0}},
               "physics": [{"type": "heat", "boundaries": {"left": {"type": "temperature", "T": 310},
                                                             "right": {"type": "temperature", "T": 300}}}]})
    chk("heat", "1D area 2 m2 scales the total", r.inflow("T", "left"), 2.0 * 1.0 * 10 / 0.1)

def heat_convection_2d_axi():
    # solid cylinder with uniform generation, convection at the wall: T(0) = Tf + Q R/(2h) + Q R^2/(4k)
    R, L, Q, k, h, Tf = 0.01, 0.02, 1e6, 5.0, 200.0, 300.0
    r = solve({"geometry": {"template": "cylinder_axi", "params": {"R": R, "L": L}}, "materials": {"domain": {"k": k}},
               "physics": [{"type": "heat", "Q": Q, "boundaries": {"wall": {"type": "convection", "h": h, "T_ext": Tf}}}]})
    chk("heat", "axisymmetric rod with source and convection: axis temperature rise", r.value("T", [0, L / 2]) - Tf, Q * R / (2 * h) + Q * R * R / (4 * k))
    eps, Ta = 0.7, 300.0
    r = solve({"geometry": {"template": "cylinder_axi", "params": {"R": R, "L": L}}, "materials": {"domain": {"k": k}}, "T_ref": 600,
               "physics": [{"type": "heat", "Q": Q, "boundaries": {"wall": {"type": "radiation", "emissivity": eps, "T_amb": Ta}}}]})
    Tw = (Q * R / 2 / (eps * 5.670374419e-8) + Ta ** 4) ** 0.25
    chk("heat", "axisymmetric rod with source and radiation: wall temperature", r.value("T", [R, L / 2]), Tw)

def heat_viscous_couette():
    H, L, U, mu, k = 0.001, 0.004, 2.0, 0.5, 0.2
    r = solve({"geometry": {"template": "channel", "params": {"L": L, "H": H}}, "T_ref": 300,
               "materials": {"fluid": {"rho": 900.0, "mu": mu, "k": k, "cp": 2000.0}},
               "physics": [{"type": "flow", "boundaries": {"inlet": {"type": "pressure"}, "outlet": {"type": "pressure"},
                                                             "wall_bottom": {"type": "wall"},
                                                             "wall_top": {"type": "velocity", "u": [str(U), "0"]}}},
                           {"type": "heat", "Q": "Q_viscous", "boundaries": {"wall_bottom": {"type": "temperature", "T": 300},
                                                                              "wall_top": {"type": "temperature", "T": 300}}}]})
    chk("flow", "Couette: mid-gap velocity (velocity BC)", r.value("u", [L / 2, H / 2]), U / 2)
    chk("flow+heat", "Couette viscous heating: peak rise = mu U^2/(8k)", r.value("T", [L / 2, H / 2]) - 300, mu * U * U / (8 * k))

