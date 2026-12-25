import math

import numpy as np

from . import Check, case, quiet

WALLS = {"wall_top": {"type": "wall"}, "wall_bottom": {"type": "wall"}}


@case("poiseuille_plane", "Flow between parallel plates", ["flow"], "dp = 12 mu L U / H^2, u_max = 1.5 U")
def poiseuille_plane():
    r = quiet({"geometry": {"template": "channel", "params": {"L": 0.1, "H": 0.01}},
               "materials": {"fluid": {"rho": 1000, "mu": 1e-3}},
               "physics": [{"type": "flow", "boundaries": {"inlet": {"type": "inlet", "U_mean": 0.01},
                                                             "outlet": {"type": "pressure"}, **WALLS}}]})
    yield Check("pressure drop (Pa)", r.average("p", "inlet"), 12 * 1e-3 * 0.01 * 0.1 / 1e-4, 1e-6)
    yield Check("centre velocity (m/s)", r.value("u", [0.05, 0.005]), 0.015, 1e-6)
    yield Check("flow out (m2/s)", r.integral("u", "outlet"), 1e-4, 1e-6)


@case("poiseuille_pipe", "Flow in a round pipe, driven by pressure", ["flow"], "Hagen-Poiseuille: Q = pi R^4 dp / (8 mu L)")
def poiseuille_pipe():
    R, L, mu, dp = 0.002, 0.05, 1e-3, 10.0
    r = quiet({"geometry": {"template": "cylinder_axi", "params": {"R": R, "L": L}},
               "materials": {"domain": {"rho": 1000, "mu": mu}},
               "physics": [{"type": "flow", "boundaries": {"inlet": {"type": "pressure", "p": dp},
                                                             "outlet": {"type": "pressure"}, "wall": {"type": "wall"}}}]})
    yield Check("flow rate (m3/s)", r.integral("w", "outlet"), math.pi * R ** 4 * dp / (8 * mu * L), 1e-6)
    yield Check("axis velocity (m/s)", r.value("w", [0, L / 2]), dp * R * R / (4 * mu * L), 1e-6)
    yield Check("wall drag (N)", -r.inflow("w", "wall"), dp * math.pi * R * R, 1e-6)


@case("cylinder_benchmark", "Flow past a cylinder at Re = 20", ["flow"],
      "Schafer and Turek (1996) benchmark 2D-1; reference values from Nabh / FeatFlow: "
      "cd = 5.57953523384, cl = 0.010618948146, dp = 0.11752016697")
def cylinder_benchmark():
    r = quiet({"geometry": {"template": "channel_cylinder"}, "order": 3,
               "mesh": {"h": 0.06, "refine": {"cylinder": 0.006}},
               "materials": {"fluid": {"rho": 1.0, "mu": 1e-3}},
               "physics": [{"type": "flow", "boundaries": {
                   "inlet": {"type": "inlet", "U_mean": 0.2}, "wall": {"type": "wall"},
                   "cylinder": {"type": "wall"}, "outlet": {"type": "pressure", "normal_flow": False}}}]})
    c = 2 / (1.0 * 0.2 ** 2 * 0.1)
    yield Check("drag coefficient", -c * r.inflow("u", "cylinder"), 5.57953523384, 2e-3)
    yield Check("lift coefficient", -c * r.inflow("v", "cylinder"), 0.010618948146, 3e-2)
    yield Check("pressure difference front to back (Pa)", r.value("p", [0.15, 0.2]) - r.value("p", [0.25, 0.2]),
                0.11752016697, 2e-3)


@case("brinkman_channel", "Channel filled with a porous medium", ["flow"],
      "Brinkman: u = (K/mu)(dp/L)(1 - cosh((y - H/2)/sqrt(K)) / cosh(H/(2 sqrt(K))))")
def brinkman_channel():
    H, L, mu, K, dp = 0.01, 0.02, 1e-3, 1e-7, 5.0
    r = quiet({"geometry": {"template": "channel", "params": {"L": L, "H": H}}, "mesh": {"h": H / 20}, "order": 3,
               "materials": {"fluid": {"rho": 1000, "mu": mu}},
               "physics": [{"type": "flow", "permeability": K, "boundaries": {
                   "inlet": {"type": "pressure", "p": dp}, "outlet": {"type": "pressure"}, **WALLS}}]})
    m = 1 / math.sqrt(K)
    mean = K / mu * dp / L * (1 - math.tanh(m * H / 2) / (m * H / 2))
    yield Check("mean velocity (m/s)", r.integral("u", "outlet") / H, mean, 1e-4)
    y = 0.0005
    yield Check("velocity 0.5 mm from the wall (m/s)", r.value("u", [L / 2, y]),
                K / mu * dp / L * (1 - math.cosh(m * (y - H / 2)) / math.cosh(m * H / 2)), 1e-3)


@case("power_law_pipe", "Shear-thinning fluid in a pipe", ["flow"],
      "Power law: Q = pi n/(3n+1) (dp/(2 K L))^(1/n) R^((3n+1)/n)")
def power_law_pipe():
    R, L, K, n, dp = 0.005, 0.05, 50.0, 0.5, 4000.0
    r = quiet({"geometry": {"template": "cylinder_axi", "params": {"R": R, "L": L}}, "mesh": {"h": R / 8}, "order": 3,
               "parameters": {"Kc": K, "n": n}, "materials": {"domain": {"rho": 1000}},
               "physics": [{"type": "flow", "inertia": False, "mu": "Kc*max(shear_rate,1e-3)^(n-1)",
                            "initial": {"w": "0.01*(1-(r/R)^2)"},
                            "boundaries": {"inlet": {"type": "pressure", "p": dp}, "outlet": {"type": "pressure"},
                                           "wall": {"type": "wall"}}}]})
    Q = math.pi * n / (3 * n + 1) * (dp / (2 * K * L)) ** (1 / n) * R ** ((3 * n + 1) / n)
    yield Check("flow rate (m3/s)", r.integral("w", "outlet"), Q, 2e-3)
    yield Check("axis velocity (m/s)", r.value("w", [0, L / 2]), Q / (math.pi * R * R) * (3 * n + 1) / (n + 1), 2e-3)


@case("cavity", "Natural convection in a heated square cavity", ["flow", "heat"],
      "Hortmann, Peric and Scheuerer (1990), air (Pr 0.71): Nu = 2.245 at Ra 1e4 and 4.522 at Ra 1e5 "
      "(de Vahl Davis 1983 gave 2.243 and 4.519)")
def cavity():
    for Ra, Nu, h in ((1e4, 2.245, 0.06), (1e5, 4.522, 0.04)):
        r = quiet({"geometry": {"template": "rectangle"}, "mesh": {"h": h, "refine": {"left": h / 3, "right": h / 3}},
                   "order": 3, "T_ref": 0.5, "parameters": {"Ra": Ra, "Pr": 0.71},
                   "materials": {"domain": {"rho": 1.0, "mu": "Pr", "k": 1.0, "cp": 1.0}},
                   "physics": [{"type": "flow", "force": ["0", "Ra*Pr*(T-0.5)"],
                                "boundaries": {b: {"type": "wall"} for b in ("left", "right", "top", "bottom")}},
                               {"type": "heat", "boundaries": {"left": {"type": "temperature", "T": 1},
                                                                 "right": {"type": "temperature", "T": 0}}}]})
        yield Check(f"Ra = {Ra:g}: Nusselt number", r.inflow("T", "left"), Nu, 5e-4)
        # the hot wall is on the left, so the air beside it must rise (this catches a flipped buoyancy sign)
        yield Check(f"Ra = {Ra:g}: air rises along the hot wall", float(np.sign(r.value("v", [0.05, 0.5]))), 1.0, 1e-12)
        yield Check(f"Ra = {Ra:g}: energy balance gap", r.balance()["T"]["gap"], 0.0, 1e-3)


@case("cavity_strong", "Strong natural convection in a heated square cavity", ["flow", "heat"],
      "Hortmann, Peric and Scheuerer (1990), air (Pr 0.71): Nu = 8.825 at Ra 1e6")
def cavity_strong():
    # From rest Newton fails on this mesh, so inertia and buoyancy are raised in steps on the way.
    h = 0.12
    r = quiet({"geometry": {"template": "rectangle"}, "mesh": {"h": h, "refine": {"left": h / 4, "right": h / 4}},
               "order": 3, "T_ref": 0.5, "parameters": {"Ra": 1e6, "Pr": 0.71},
               "materials": {"domain": {"rho": 1.0, "mu": "Pr", "k": 1.0, "cp": 1.0}},
               "physics": [{"type": "flow", "force": ["0", "Ra*Pr*(T-0.5)"],
                            "boundaries": {b: {"type": "wall"} for b in ("left", "right", "top", "bottom")}},
                           {"type": "heat", "boundaries": {"left": {"type": "temperature", "T": 1},
                                                             "right": {"type": "temperature", "T": 0}}}]})
    yield Check("Nusselt number", r.inflow("T", "left"), 8.825, 5e-4)
    yield Check("energy balance gap", r.balance()["T"]["gap"], 0.0, 1e-3)


@case("duct_3d", "Flow in a square duct (3D)", ["flow"], "Series solution: Q = 0.0351443 a^4 dp / (mu L)")
def duct_3d():
    a, L, mu, dp = 0.01, 0.02, 1e-3, 1.0
    r = quiet({"geometry": {"template": "box", "params": {"Lx": L, "Ly": a, "Lz": a}}, "mesh": {"h": a / 5},
               "materials": {"domain": {"rho": 1000, "mu": mu}},
               "physics": [{"type": "flow", "inertia": False, "boundaries": {
                   "left": {"type": "pressure", "p": dp}, "right": {"type": "pressure"},
                   **{b: {"type": "wall"} for b in ("front", "back", "top", "bottom")}}}]})
    yield Check("flow rate (m3/s)", r.integral("u", "right"), 0.0351443 * a ** 4 * dp / (mu * L), 3e-3)


@case("darcy_radial", "Radial flow through a porous ring", ["darcy"], "Q = 2 pi kappa dp H / (mu ln(Ro/Ri))")
def darcy_radial():
    Ri, Ro, H, kap, mu, dp = 0.05, 0.5, 0.1, 1e-11, 1e-3, 1e5
    r = quiet({"geometry": {"template": "hollow_cylinder", "params": {"Ri": Ri, "Ro": Ro, "H": H}}, "order": 3,
               "mesh": {"h": 0.04, "refine": {"inner": 0.005}},
               "physics": [{"type": "darcy", "permeability": kap, "mu": mu, "boundaries": {
                   "outer": {"type": "pressure", "p": dp}, "inner": {"type": "pressure", "p": 0}}}]})
    Q = 2 * math.pi * kap * dp * H / (mu * math.log(Ro / Ri))
    yield Check("flow rate (m3/s)", r.inflow("pd", "outer"), Q, 1e-5)
    yield Check("pressure at r = 0.2 m (Pa)", r.value("pd", [0.2, H / 2]), dp * math.log(0.2 / Ri) / math.log(Ro / Ri), 1e-4)
