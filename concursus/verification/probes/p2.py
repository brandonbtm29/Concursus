import math, sys, traceback
import numpy as np
from ...solver import solve
from . import chk


# ---------------- flow
def flow_taylor_couette():
    Ri, Ro, om, mu, rho = 0.01, 0.03, 5.0, 0.05, 1000.0
    r = solve({"geometry": {"template": "annulus", "params": {"Ri": Ri, "Ro": Ro}}, "order": 3, "mesh": {"h": 0.002},
               "parameters": {"om": om}, "materials": {"domain": {"rho": rho, "mu": mu}},
               "physics": [{"type": "flow", "boundaries": {"inner": {"type": "velocity", "u": ["-om*y", "om*x"]},
                                                             "outer": {"type": "wall"}}}]})
    A, B = -om * Ri ** 2 / (Ro ** 2 - Ri ** 2), om * Ri ** 2 * Ro ** 2 / (Ro ** 2 - Ri ** 2)
    ut = lambda s: A * s + B / s
    chk("flow", "Taylor-Couette: speed at mid gap (curved wall, velocity BC)", r.value("v", [0.02, 0.0]), ut(0.02))
    from scipy.integrate import quad
    dp = quad(lambda s: rho * ut(s) ** 2 / s, 0.012, 0.028)[0]
    chk("flow", "Taylor-Couette: pressure rise 12 mm -> 28 mm from the centripetal term", r.value("p", [0.028, 0]) - r.value("p", [0.012, 0]), dp)

def flow_hydrostatic():
    rho, g, H = 1000.0, 9.80665, 0.3
    r = solve({"geometry": {"template": "rectangle", "params": {"W": 0.2, "H": H}}, "materials": {"domain": {"rho": rho, "mu": 1e-3}},
               "physics": [{"type": "flow", "force": ["0", "-mat.rho*g_const"],
                            "boundaries": {b: {"type": "wall"} for b in ("left", "right", "top", "bottom")}}]})
    chk("flow", "hydrostatic: p(bottom) - p(top) = rho g H (body force sign)", r.value("p", [0.1, 0.01]) - r.value("p", [0.1, H - 0.01]), rho * g * (H - 0.02))
    chk("flow", "hydrostatic: speed stays zero", abs(r.value("speed", [0.1, 0.15])), 0.0)

def flow_startup():
    # dp lowered from the audit's 2.0 (Re 500, where a pressure-driven inlet is unstable in time) to 0.6 (Re 150)
    H, L, mu, rho, dp = 0.002, 0.004, 1e-3, 1000.0, 0.6
    nu, G = mu / rho, dp / L
    tau = H * H / nu
    times = [0.02 * tau, 0.1 * tau, 0.3 * tau]
    r = solve({"geometry": {"template": "channel", "params": {"L": L, "H": H}}, "mesh": {"h": H / 10},
               "materials": {"fluid": {"rho": rho, "mu": mu}},
               "physics": [{"type": "flow", "initial": {"u": 0, "v": 0}, "boundaries": {"inlet": {"type": "pressure", "p": dp}, "outlet": {"type": "pressure"},
                                                             "wall_top": {"type": "wall"}, "wall_bottom": {"type": "wall"}}}],
               "study": {"type": "transient", "times": times}})
    for i, t in enumerate(times, 1):
        r.at(i)
        y = H / 2
        ref = G / (2 * mu) * y * (H - y) - sum(4 * G * H * H / (mu * (n * math.pi) ** 3) * math.sin(n * math.pi * y / H)
                                               * math.exp(-(n * math.pi) ** 2 * nu * t / H ** 2) for n in range(1, 200, 2))
        chk("flow", f"start-up of channel flow: centre velocity at t = {t / tau:g} H^2/nu (transient flow)", r.value("u", [L / 2, y]), ref)

def flow_radial_source():
    Ri, Ro, Hh, U, rho, mu = 0.02, 0.08, 0.01, 0.05, 1000.0, 1e-3
    r = solve({"geometry": {"template": "hollow_cylinder", "params": {"Ri": Ri, "Ro": Ro, "H": Hh}}, "order": 3, "mesh": {"h": 0.003},
               "materials": {"domain": {"rho": rho, "mu": mu}},
               "physics": [{"type": "flow", "boundaries": {"inner": {"type": "velocity", "u": [str(U), "0"]},
                                                             "outer": {"type": "pressure"},
                                                             "top": {"type": "slip"}, "bottom": {"type": "slip"}}}]})
    chk("flow", "axisymmetric radial outflow: u_r at mid radius = U Ri/r (continuity with u_r/r)", r.value("u", [0.05, Hh / 2]), U * Ri / 0.05)
    chk("flow", "axisymmetric radial outflow: volume leaving", r.integral("u", "outer"), 2 * math.pi * Ri * Hh * U)
    chk("flow", "axisymmetric radial outflow: Bernoulli pressure rise 30 mm -> 60 mm", r.value("p", [0.06, Hh / 2]) - r.value("p", [0.03, Hh / 2]),
        0.5 * rho * (U * Ri) ** 2 * (1 / 0.03 ** 2 - 1 / 0.06 ** 2))

def flow_inlet_axi_and_3d():
    R, L, U = 0.002, 0.02, 0.01
    r = solve({"geometry": {"template": "cylinder_axi", "params": {"R": R, "L": L}}, "materials": {"domain": {"rho": 1000, "mu": 1e-3}},
               "physics": [{"type": "flow", "boundaries": {"inlet": {"type": "inlet", "U_mean": U}, "outlet": {"type": "pressure"},
                                                             "wall": {"type": "wall"}}}]})
    chk("flow", "axisymmetric developed inlet: volume flow", r.integral("w", "outlet"), U * math.pi * R * R)
    chk("flow", "axisymmetric developed inlet: pressure drop (Hagen-Poiseuille)", r.average("p", "inlet"), 8 * 1e-3 * L * U / R ** 2)
    r = solve({"geometry": {"template": "cylinder", "params": {"R": R, "L": L}}, "mesh": {"h": R / 2.5}, "materials": {"domain": {"rho": 1000, "mu": 1e-3}},
               "physics": [{"type": "flow", "inertia": False, "boundaries": {"inlet": {"type": "inlet", "U_mean": U}, "outlet": {"type": "pressure"},
                                                             "wall": {"type": "wall"}}}]})
    chk("flow", "3D round pipe, developed inlet: volume flow", r.integral("u", "outlet"), U * math.pi * R * R)
    chk("flow", "3D round pipe: pressure drop (Hagen-Poiseuille)", r.average("p", "inlet"), 8 * 1e-3 * L * U / R ** 2)

# ---------------- darcy
def darcy_gravity_and_sources():
    rho, g, H, kap, mu = 1000.0, 9.80665, 2.0, 1e-11, 1e-3
    r = solve({"geometry": {"template": "rectangle", "params": {"W": 1.0, "H": H}},
               "physics": [{"type": "darcy", "permeability": kap, "mu": mu, "rho_g": ["0", f"-{rho}*g_const"],
                            "boundaries": {"top": {"type": "pressure", "p": 0}}}]})
    chk("darcy", "hydrostatic column: pressure at the bottom = rho g H", r.value("pd", [0.5, 0.0]), rho * g * H)
    L, U = 0.5, 1e-4
    r = solve({"geometry": {"template": "line", "params": {"L": L}},
               "physics": [{"type": "darcy", "permeability": kap, "mu": mu,
                            "boundaries": {"left": {"type": "inflow", "U": U}, "right": {"type": "pressure", "p": 0}}}]})
    chk("darcy", "inflow BC: inlet pressure = U mu L/kappa", r.value("pd", 0.0), U * mu * L / kap)
    Qm = 1e-3
    r = solve({"geometry": {"template": "line", "params": {"L": L}},
               "physics": [{"type": "darcy", "permeability": kap, "mu": mu, "Qm": Qm,
                            "boundaries": {"left": {"type": "pressure", "p": 0}, "right": {"type": "pressure", "p": 0}}}]})
    chk("darcy", "volume source: mid pressure = Qm mu L^2/(8 kappa)", r.value("pd", L / 2), Qm * mu * L * L / (8 * kap))

def darcy_drives_species():
    # 1D Darcy flow carrying a reacting species: velocity 'auto' from Darcy; plug-flow-with-dispersion as before
    L, kap, mu, dp = 1.0, 1e-10, 1e-3, 1e5
    v = kap / mu * dp / L
    D, k = 0.002, 0.02
    Pe, Da = v * L / D, k * L / v
    a = math.sqrt(1 + 4 * Da / Pe)
    ref = 4 * a * math.exp(Pe / 2) / ((1 + a) ** 2 * math.exp(a * Pe / 2) - (1 - a) ** 2 * math.exp(-a * Pe / 2))
    r = solve({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 400},
               "physics": [{"type": "darcy", "permeability": kap, "mu": mu,
                            "boundaries": {"left": {"type": "pressure", "p": dp}, "right": {"type": "pressure", "p": 0}}},
                           {"type": "species", "species": {"c": {"D": D, "R": f"-{k}*c"}},
                            "boundaries": {"left": {"type": "inflow", "c_in": 1.0}}}]})
    chk("darcy+species", "Darcy velocity carries a reacting species: outlet c/c0", r.value("c", L), ref)

