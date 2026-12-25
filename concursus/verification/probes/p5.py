import math, sys, traceback
import numpy as np
from ...solver import solve
from . import chk


def solved_flow_graetz_species():
    # as the suite's Graetz case, but the velocity is solved (flow module) and the scalar is a species absorbed at the wall
    R, L, U, D = 0.005, 0.5, 0.004, 0.6 / (1000.0 * 4180.0)
    r = solve({"geometry": {"template": "cylinder_axi", "params": {"R": R, "L": L}}, "mesh": {"h": R / 6},
               "materials": {"domain": {"rho": 1000.0, "mu": 1e-3}},
               "physics": [{"type": "flow", "boundaries": {"inlet": {"type": "inlet", "U_mean": U}, "outlet": {"type": "pressure"},
                                                             "wall": {"type": "wall"}}},
                           {"type": "species", "species": {"c": {"D": D}}, "initial": {"c": 1.0},
                            "boundaries": {"inlet": {"type": "concentration", "c": 1.0}, "wall": {"type": "concentration", "c": 0.0}}}]})
    def bulk(z):
        rr = np.linspace(0, R * (1 - 1e-6), 401)
        c = r.value("c", np.c_[rr, np.full_like(rr, z)])
        w = r.value("w", np.c_[rr, np.full_like(rr, z)]) * rr
        return np.trapezoid(c * w, rr) / np.trapezoid(w, rr)
    z1, z2 = 0.6 * L, 0.9 * L
    Sh = math.log(bulk(z1) / bulk(z2)) * U * math.pi * R * R / (math.pi * D * (z2 - z1))
    chk("flow+species", "Graetz with solved flow: Sherwood number 3.6568", Sh, 3.6568)
    b = r.balance()["c"]
    chk("flow+species", "Graetz with solved flow: species balance gap", b["gap"], 0.0)

def conjugate_pipe():
    R, tw, L, U, q = 0.005, 0.001, 0.5, 0.004, 400.0
    k, rho, cp, kw = 0.6, 1000.0, 4180.0, 15.0
    Ro = R + tw
    r = solve({"geometry": {"template": "pipe_with_wall", "params": {"R": R, "tw": tw, "L": L}}, "mesh": {"h": R / 6}, "T_ref": 300,
               "materials": {"fluid": {"rho": rho, "mu": 1e-3, "k": k, "cp": cp}, "wall": {"k": kw, "rho": 8000.0, "cp": 500.0}},
               "physics": [{"type": "flow", "domains": ["fluid"], "boundaries": {"inlet": {"type": "inlet", "U_mean": U}, "outlet": {"type": "pressure"},
                                                             "interface": {"type": "wall"}}},
                           {"type": "heat", "boundaries": {"inlet": {"type": "temperature", "T": 300}, "outside": {"type": "flux", "q": q}}}]})
    def bulk(z):
        rr = np.linspace(0, R * (1 - 1e-6), 401)
        T = r.value("T", np.c_[rr, np.full_like(rr, z)])
        w = r.value("w", np.c_[rr, np.full_like(rr, z)]) * rr
        return np.trapezoid(T * w, rr) / np.trapezoid(w, rr)
    z = 0.8 * L
    # axial conduction in the wall makes the local flux slightly non-uniform; compare the difference of bulk temperatures between two stations
    z1, z2 = 0.6 * L, 0.9 * L
    rise = q * 2 * math.pi * Ro * (z2 - z1) / (rho * cp * U * math.pi * R * R)
    chk("flow+heat", "pipe with a solid wall heated outside: bulk temperature rise 0.6L -> 0.9L (energy balance)", bulk(z2) - bulk(z1), rise)
    qi = q * Ro / R
    chk("flow+heat", "pipe with a solid wall: Nusselt number at the inner surface 48/11", qi * 2 * R / (k * (r.value("T", [R, z]) - bulk(z))), 48 / 11)
    chk("flow+heat", "pipe with a solid wall: temperature drop across the wall", r.value("T", [Ro, z]) - r.value("T", [R, z]), qi * R * math.log(Ro / R) / kw)
    chk("flow+heat", "pipe with a solid wall: energy balance gap", r.balance()["T"]["gap"], 0.0)

def nernst_planck_drift():
    F, Rg, T, V0, L, D = 96485.33212331001, 8.31446261815324, 298.15, 0.05, 1e-3, 1e-9
    r = solve({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 200}, "T_ref": T, "materials": {"domain": {"eps_r": 80.0}},
               "physics": [{"type": "species", "species": {"c": {"D": D, "z": 1}}, "velocity": "none",
                            "boundaries": {"left": {"type": "concentration", "c": 1.0}, "right": {"type": "concentration", "c": 0.0}}},
                           {"type": "electrostatics", "boundaries": {"left": {"type": "potential", "V": V0}, "right": {"type": "ground"}}}]})
    Pe = F * V0 / (Rg * T)
    x = 0.5 * L
    ref = 1 - (math.exp(Pe * 0.5) - 1) / (math.exp(Pe) - 1)
    chk("species+electrostatics", "ion drifting in a uniform field: c at mid-length", r.value("c", x), ref)
    # flux = v c0 e^Pe/(e^Pe - 1) with v = D Pe / L (for cL = 0)
    chk("species+electrostatics", "ion drifting in a uniform field: flux", r.inflow("c", "left"), D * Pe / L * math.exp(Pe) / (math.exp(Pe) - 1))

def time_dependent_bc_and_piecewise():
    from scipy.special import erfc
    k, rho, cp, b, t = 2.0, 2000.0, 1000.0, 0.5, 200.0
    al = k / (rho * cp)
    r = solve({"geometry": {"template": "line", "params": {"L": 0.2}}, "mesh": {"h": 0.002},
               "materials": {"domain": {"k": k, "rho": rho, "cp": cp}}, "T_ref": 300,
               "physics": [{"type": "heat", "boundaries": {"left": {"type": "temperature", "T": "300+0.5*t"}}}],
               "study": {"type": "transient", "times": [t]}})
    for x in (0.005, 0.02):
        e = x / (2 * math.sqrt(al * t))
        ref = b * t * ((1 + 2 * e * e) * erfc(e) - 2 * e / math.sqrt(math.pi) * math.exp(-e * e))
        chk("heat", f"surface temperature ramped in time (BC uses t), default tolerance: rise at x = {x}", r.value("T", x) - 300, ref)
    Q0, L = 1e4, 0.1
    for txt in ("if(x<0.05, 1e4, 0)", "1e4*step(0.05-x)", "pw(x, 0, 1e4, 0.05, 1e4, 0.05000001, 0, 0.1, 0)"):
        try:
            r = solve({"geometry": {"template": "line", "params": {"L": L}}, "materials": {"domain": {"k": k}},
                       "physics": [{"type": "heat", "Q": txt, "boundaries": {"left": {"type": "temperature", "T": 300}, "right": {"type": "temperature", "T": 300}}}]})
            chk("expressions", f"piecewise source written as {txt[:22]}: mid temperature rise", r.value("T", L / 2) - 300, Q0 * L * L / (16 * k))
        except Exception as e:
            raise

def units():
    from ...expr import numeric
    for txt, ref in (("25[degC]", 298.15), ("1[bar]", 1e5), ("2[mm^2]", 2e-6), ("1[L/min]", 1e-3 / 60), ("1[W/(m*K)]", 1.0), ("5[cP]", 5e-3),
                     ("1[mM]", 1.0), ("1[g/cm^3]", 1000.0), ("-40[degF]", 233.15), ("3[kJ/mol]", 3000.0), ("1[um]", 1e-6), ("2[1/min]", 2 / 60)):
        try:
            chk("units", txt, numeric(txt, {}), ref)
        except Exception as e:
            raise

