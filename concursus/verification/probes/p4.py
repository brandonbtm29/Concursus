import math, sys, traceback
import numpy as np
from ...solver import solve
from . import chk

EPS0, MU0 = 8.8541878188e-12, 1.25663706127e-6

def es_layers_and_charge():
    L1, L2, L3, e1, e2, e3, V = 0.1, 0.05, 0.02, 2.0, 5.0, 1.0, 10.0
    r = solve({"geometry": {"template": "layered_wall", "params": {"L1": L1, "L2": L2, "L3": L3}},
               "materials": {"layer1": {"eps_r": e1}, "layer2": {"eps_r": e2}, "layer3": {"eps_r": e3}},
               "physics": [{"type": "electrostatics", "boundaries": {"left": {"type": "potential", "V": V}, "right": {"type": "ground"}}}]})
    Dn = EPS0 * V / (L1 / e1 + L2 / e2 + L3 / e3)
    chk("electrostatics", "three dielectrics in series: charge on the plate", r.inflow("V", "left"), Dn)
    chk("electrostatics", "three dielectrics: potential at the first interface", r.value("V", L1), V - Dn * L1 / (EPS0 * e1))
    s = 1e-6
    r = solve({"geometry": {"template": "line", "params": {"L": 0.01}}, "materials": {"domain": {"eps_r": 3.0}},
               "physics": [{"type": "electrostatics", "boundaries": {"left": {"type": "charge", "s": s}, "right": {"type": "ground"}}}]})
    chk("electrostatics", "surface charge BC: V = s L/eps", r.value("V", 0.0), s * 0.01 / (3.0 * EPS0))

def currents_bc_and_2d():
    J, L, sg = 1e4, 0.1, 5e6
    r = solve({"geometry": {"template": "line", "params": {"L": L}}, "materials": {"domain": {"sigma": sg}},
               "physics": [{"type": "currents", "boundaries": {"left": {"type": "current", "J": J}, "right": {"type": "ground"}}}]})
    chk("currents", "current-density BC: V = J L/sigma", r.value("V", 0.0), J * L / sg)
    Ri, Ro = 0.01, 0.03
    r = solve({"geometry": {"template": "annulus", "params": {"Ri": Ri, "Ro": Ro}}, "order": 3, "materials": {"domain": {"sigma": sg, "k": 50.0}},
               "T_ref": 300,
               "physics": [{"type": "currents", "boundaries": {"inner": {"type": "potential", "V": 0.01}, "outer": {"type": "ground"}}},
                           {"type": "heat", "Q": "Q_joule", "boundaries": {"outer": {"type": "temperature", "T": 300}}}]})
    I = 2 * math.pi * sg * 0.01 / math.log(Ro / Ri)
    chk("currents", "2D annulus: current per length", r.inflow("V", "inner"), I)
    chk("currents+heat", "2D annulus: Joule heat leaving = V I", -r.inflow("T", "outer"), 0.01 * I)
    # temperature at inner wall: inner insulated; T(Ri) - T(Ro) = sigma V^2 /(2k) * [1 - ... ] closed form:
    # with V(r) = V0 ln(Ro/r)/ln(Ro/Ri): k T'' analog -> T - T0 = sigma/(2k) (V0 V - V^2) + C..., insulated inner => T(Ri)-T(Ro) = sigma V0^2/(2k)
    chk("currents+heat", "2D annulus: inner wall rise = sigma V^2/(2k)", r.value("T", [Ri, 0]) - 300, sg * 0.01 ** 2 / (2 * 50.0))

def magnetic_material_and_eddy():
    R, Rb, I, mur = 0.001, 0.03, 10.0, 200.0
    r = solve({"geometry": {"template": "wire_in_box", "params": {"R": R, "Rb": Rb}}, "order": 3,
               "mesh": {"h": 0.002, "refine": {"conductor": R / 4}}, "materials": {"conductor": {"mu_r": 1.0}, "medium": {"mu_r": mur}},
               "physics": [{"type": "magnetic", "per_domain": {"conductor": {"J": I / (math.pi * R * R)}},
                            "boundaries": {"outer": {"type": "insulation"}}}]})
    chk("magnetic", "wire in a magnetic medium (mu_r = 200): B outside = mu0 mu_r I/(2 pi r)", r.value("Bnorm", [0, 0.01]), MU0 * mur * I / (2 * math.pi * 0.01))
    chk("magnetic", "wire in a magnetic medium: B inside the wire unchanged", r.value("Bnorm", [R / 2, 0]), MU0 * I / (4 * math.pi * R))
    # magnetic diffusion into a conducting half-space: A(x,t) = A0 erfc(x / (2 sqrt(t/(mu sigma))))
    from scipy.special import erfc
    sg, W, t = 5e6, 0.2, 0.02
    Dm = 1 / (MU0 * sg)
    r = solve({"geometry": {"template": "rectangle", "params": {"W": W, "H": 0.02}}, "mesh": {"h": 0.004}, "order": 3,
               "materials": {"domain": {"mu_r": 1.0}},
               "physics": [{"type": "magnetic", "sigma": sg, "initial": {"A": 0}, "boundaries": {"left": {"type": "potential", "A": 1e-3}}}],
               "study": {"type": "transient", "times": [t]}})
    for x in (0.02, 0.05):
        chk("magnetic", f"eddy-current diffusion into a conductor (transient): A at x = {x}", r.value("A", [x, 0.01]), 1e-3 * erfc(x / (2 * math.sqrt(Dm * t))))
    Js = 1000.0
    r = solve({"geometry": {"template": "rectangle", "params": {"W": 0.1, "H": 0.02}}, "materials": {"domain": {"mu_r": 1.0}},
               "physics": [{"type": "magnetic", "boundaries": {"left": {"type": "surface_current", "Js": Js}, "right": {"type": "insulation"}}}]})
    chk("magnetic", "surface current sheet: B = mu0 Js", r.value("Bnorm", [0.05, 0.01]), MU0 * Js)

def bed_freundlich_and_dispersion():
    L, u, eps, rho, Kf, n, k = 0.05, 1e-3, 0.4, 500.0, 0.03, 0.5, 0.05
    q0 = Kf * 1.0 ** n
    ts = L / u * (eps + rho * q0)
    r = solve({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 400},
               "physics": [{"type": "packed_bed", "velocity": [u], "eps": eps, "rho_b": rho, "D_L": 1e-9, "isotherm": "freundlich",
                            "Kf": Kf, "nf": n, "k": k, "initial": {"c": 0, "q_c": 0},
                            "boundaries": {"left": {"type": "inflow", "c_in": 1.0}}}],
               "outputs": {"c_out": {"kind": "point", "expr": "c", "at": [L]}},
               "study": {"type": "transient", "times": [2.5 * ts], "tol": 1e-4}})
    t, c = np.array(r.history["t"]), np.array(r.history["c_out"])
    chk("packed bed", "Freundlich (n = 0.5): area above breakthrough = stoichiometric time", np.trapezoid(1 - c, t), ts)
    chk("packed bed", "Freundlich: amount held at the end", r.integral("held_c"), (eps + rho * q0) * L)
    # half-concentration loading check mid-way: q*(0.25) = Kf*0.5 -> via derived qstar at a point is self-referential; skip
    # equilibrium (fast uptake) linear isotherm with real dispersion: retarded advection-dispersion, flux-type inlet (van Genuchten & Alves 1982, case A1)
    from scipy.special import erfc
    K, DL, Lc = 0.002, 2e-6, 1.0
    Rf = 1 + rho * K / eps
    v = u / eps
    tt = 300.0
    r = solve({"geometry": {"template": "line", "params": {"L": Lc}}, "mesh": {"h": Lc / 500},
               "physics": [{"type": "packed_bed", "velocity": [u], "eps": eps, "rho_b": rho, "D_L": DL, "isotherm": "linear",
                            "KH": K, "k": 50.0, "initial": {"c": 0, "q_c": 0},
                            "boundaries": {"left": {"type": "inflow", "c_in": 1.0}}}],
               "study": {"type": "transient", "times": [tt], "tol": 1e-5}})
    def ref(x):
        a = (Rf * x - v * tt) / (2 * math.sqrt(DL * Rf * tt)); b = (Rf * x + v * tt) / (2 * math.sqrt(DL * Rf * tt))
        return (0.5 * erfc(a) + math.sqrt(v * v * tt / (math.pi * DL * Rf)) * math.exp(-a * a)
                - 0.5 * (1 + v * x / DL + v * v * tt / (DL * Rf)) * math.exp(v * x / DL) * erfc(b))
    for x in (0.15, 0.2, 0.25):
        chk("packed bed", f"fast uptake with dispersion (retarded front, flux inlet): c/c0 at x = {x}", r.value("c", x), ref(x))

def pde_transient_convection():
    from scipy.special import erfc
    da, b, D, L, t = 2.0, 2e-3, 2e-5, 1.0, 400.0
    v, De = b / da, D / da
    r = solve({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 400},
               "physics": [{"type": "pde", "field": "f", "da": da, "b": [str(b)], "D": D, "initial": {"f": 0},
                            "boundaries": {"left": {"type": "value", "f": 1.0}}}],
               "study": {"type": "transient", "times": [t], "tol": 1e-5}})
    for x in (0.3, 0.4, 0.5):
        ref = 0.5 * (erfc((x - v * t) / (2 * math.sqrt(De * t))) + math.exp(v * x / De) * erfc((x + v * t) / (2 * math.sqrt(De * t))))
        chk("pde", f"general PDE with storage and convection coefficients: f at x = {x}", r.value("f", x), ref)
    r = solve({"geometry": {"template": "line", "params": {"L": L}},
               "physics": [{"type": "pde", "field": "f", "D": 2.0, "boundaries": {"left": {"type": "flux", "g": 3.0}, "right": {"type": "value", "f": 0}}}]})
    chk("pde", "general PDE flux BC: f(0) = g L/D", r.value("f", 0.0), 3.0 * L / 2.0)

