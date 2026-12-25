import math

import numpy as np

from . import Check, case, quiet


@case("wall_composite", "Three-layer wall with a convective side", ["heat"],
      "Series thermal resistances, q = dT / (sum L/k + 1/h)")
def wall_composite():
    r = quiet({"geometry": {"template": "layered_wall", "params": {"L1": 0.1, "L2": 0.05, "L3": 0.02}},
               "materials": {"layer1": {"k": 1.0}, "layer2": {"k": 0.05}, "layer3": {"k": 10.0}},
               "physics": [{"type": "heat", "boundaries": {
                   "left": {"type": "temperature", "T": "100[degC]"},
                   "right": {"type": "convection", "h": 20, "T_ext": "20[degC]"}}}]})
    q = 80 / (0.1 / 1 + 0.05 / 0.05 + 0.02 / 10 + 1 / 20)
    yield Check("heat flow (W/m2)", r.inflow("T", "left"), q, 1e-9)
    yield Check("temperature at the first interface (K)", r.value("T", 0.1), 373.15 - q * 0.1, 1e-9)
    yield Check("energy balance gap", r.balance()["T"]["gap"], 0.0, 1e-9)


@case("cylinder_conduction", "Conduction through a pipe wall, planar and axisymmetric", ["heat"],
      "Q per length = 2 pi k dT / ln(Ro/Ri)")
def cylinder_conduction():
    k, Ri, Ro = 16.0, 0.01, 0.03
    ref = 2 * math.pi * k * 50 / math.log(Ro / Ri)
    bc = {"inner": {"type": "temperature", "T": 350}, "outer": {"type": "temperature", "T": 300}}
    r = quiet({"geometry": {"template": "annulus", "params": {"Ri": Ri, "Ro": Ro}}, "materials": {"domain": {"k": k}},
               "order": 3, "physics": [{"type": "heat", "boundaries": bc}]})
    yield Check("planar: heat flow per length (W/m)", r.inflow("T", "inner"), ref, 1e-4)
    rm = math.sqrt(Ri * Ro)
    yield Check("planar: temperature at mid radius (K)", r.value("T", [rm, 0]), 325.0, 1e-5)
    r = quiet({"geometry": {"template": "hollow_cylinder", "params": {"Ri": Ri, "Ro": Ro, "H": 0.02}},
               "materials": {"domain": {"k": k}}, "physics": [{"type": "heat", "boundaries": bc}]})
    yield Check("axisymmetric: heat flow (W)", r.inflow("T", "inner"), ref * 0.02, 1e-5)
    yield Check("axisymmetric: point-wise flux integral (W)", r.integral("qr", "inner"), ref * 0.02, 3e-3)


@case("erfc_heating", "Sudden heating of a thick slab", ["heat"],
      "T = Ts + (Ti - Ts) erf(x / (2 sqrt(alpha t))) (Carslaw and Jaeger)")
def erfc_heating():
    k, rho, cp = 2.0, 2000.0, 1000.0
    alpha = k / (rho * cp)
    r = quiet({"geometry": {"template": "line", "params": {"L": 0.2}}, "mesh": {"h": 0.002},
               "materials": {"domain": {"k": k, "rho": rho, "cp": cp}}, "T_ref": 300,
               "physics": [{"type": "heat", "boundaries": {"left": {"type": "temperature", "T": 400}}}],
               "study": {"type": "transient", "times": [100, 400], "tol": 1e-5}})
    from scipy.special import erf
    for i, t in ((1, 100.0), (2, 400.0)):
        r.at(i)
        for x in (0.005, 0.02):
            ref = 400 - 100 * erf(x / (2 * math.sqrt(alpha * t)))
            yield Check(f"T at x = {x * 1e3:g} mm, t = {t:g} s (K)", r.value("T", x), ref, 3e-4)
    q_ref = k * 100 / math.sqrt(math.pi * alpha * 400)
    yield Check("surface heat flux at 400 s (W/m2)", r.inflow("T", "left"), q_ref, 5e-3)


def _graetz(wall):
    R, L, U, k, rho, cp = 0.005, 0.5, 0.004, 0.6, 1000.0, 4180.0
    r = quiet({"geometry": {"template": "cylinder_axi", "params": {"R": R, "L": L}},
               "mesh": {"h": R / 6}, "parameters": {"U": U, "R0": R},
               "materials": {"domain": {"k": k, "rho": rho, "cp": cp}}, "T_ref": 300,
               "physics": [{"type": "heat", "velocity": ["0", "2*U*(1-(r/R0)^2)"],
                            "boundaries": {"inlet": {"type": "temperature", "T": 300}, "wall": wall}}]})

    def bulk(z):
        rr = np.linspace(0, R, 401)
        T = r.value("T", np.c_[rr, np.full_like(rr, z)])
        w = 2 * U * (1 - (rr / R) ** 2) * rr
        return np.trapezoid(T * w, rr) / np.trapezoid(w, rr)
    return r, bulk, (R, L, U, k, rho, cp)


@case("graetz_isothermal", "Developed pipe flow, wall at fixed temperature", ["heat"],
      "Graetz problem: Nu = 3.6568 far downstream")
def graetz_isothermal():
    r, bulk, (R, L, U, k, rho, cp) = _graetz({"type": "temperature", "T": 350})
    z1, z2 = 0.6 * L, 0.9 * L
    mdot_cp = rho * cp * U * math.pi * R * R
    Nu = math.log((350 - bulk(z1)) / (350 - bulk(z2))) * mdot_cp / (math.pi * k * (z2 - z1))
    yield Check("Nusselt number", Nu, 3.6568, 3e-3)


@case("graetz_flux", "Developed pipe flow, wall with fixed heat flux", ["heat"],
      "Nu = 48/11 far downstream; energy balance on the fluid")
def graetz_flux():
    q = 500.0
    r, bulk, (R, L, U, k, rho, cp) = _graetz({"type": "flux", "q": q})
    z = 0.9 * L
    Nu = q * 2 * R / (k * (r.value("T", [R, z]) - bulk(z)))
    yield Check("Nusselt number", Nu, 48 / 11, 3e-3)
    rise = q * 2 * math.pi * R * z / (rho * cp * U * math.pi * R * R)
    yield Check("bulk temperature rise at 0.9 L (K)", bulk(z) - 300, rise, 2e-3)
    yield Check("energy balance gap", r.balance()["T"]["gap"], 0.0, 1e-6)
    yield Check("point-wise wall flux integral (W)", r.integral("-qr", "wall"), q * 2 * math.pi * R * L, 2e-2)


@case("slab_radiation", "Slab cooled by radiation", ["heat"],
      "k (T1 - Ts)/L = eps sigma (Ts^4 - Ta^4), solved by root finding")
def slab_radiation():
    from scipy.optimize import brentq
    k, L, e, T1, Ta = 1.5, 0.1, 0.8, 900.0, 300.0
    Ts = brentq(lambda T: k * (T1 - T) / L - e * 5.670374419e-8 * (T ** 4 - Ta ** 4), Ta, T1)
    r = quiet({"geometry": {"template": "line", "params": {"L": L}}, "materials": {"domain": {"k": k}},
               "physics": [{"type": "heat", "boundaries": {
                   "left": {"type": "temperature", "T": T1},
                   "right": {"type": "radiation", "emissivity": e, "T_amb": Ta}}}]})
    yield Check("surface temperature (K)", r.value("T", L), Ts, 1e-8)


@case("mms_heat", "Nonlinear conduction with a made-up exact solution", ["heat"],
      "Method of manufactured solutions; error must fall at the element's design rate")
def mms_heat():
    # T = 300 + 50 sin(pi x) sin(pi y), k = 1 + 0.01 (T - 300); the source is derived by hand
    S = "50*sin(pi*x)*sin(pi*y)"
    Sx, Sy = "50*pi*cos(pi*x)*sin(pi*y)", "50*pi*sin(pi*x)*cos(pi*y)"
    Q = f"(1+0.01*{S})*2*pi^2*{S} - 0.01*(({Sx})^2+({Sy})^2)"
    errs = []
    for h in (0.2, 0.1, 0.05):
        r = quiet({"geometry": {"template": "rectangle"}, "mesh": {"h": h}, "T_ref": 300,
                   "materials": {"domain": {"k": "1+0.01*(T-300)"}},
                   "physics": [{"type": "heat", "Q": Q, "boundaries": {
                       b: {"type": "temperature", "T": 300} for b in ("left", "right", "top", "bottom")}}]})
        errs.append(math.sqrt(r.integral(f"(T-300-{S})^2")))
    rate = math.log(errs[1] / errs[2]) / math.log(2)
    yield Check("error on the finest mesh (K, L2)", errs[2], 0.0, 2e-3)
    yield Check("convergence rate (design: 3)", rate, 3.0, 0.15)


@case("sphere_generation_3d", "Heat-generating sphere in 3D", ["heat"],
      "T(centre) - T(surface) = Q R^2 / (6 k)")
def sphere_generation_3d():
    R, Qv, k = 0.02, 5e5, 2.0
    r = quiet({"geometry": {"template": "sphere", "params": {"R": R}}, "mesh": {"h": R / 3}, "order": 3,
               "materials": {"domain": {"k": k}},
               "physics": [{"type": "heat", "Q": Qv, "boundaries": {"surface": {"type": "temperature", "T": 300}}}]})
    yield Check("centre temperature rise (K)", r.value("T", [0, 0, 0]) - 300, Qv * R * R / (6 * k), 1e-3)
    yield Check("heat leaving (W)", -r.inflow("T", "surface"), Qv * 4 / 3 * math.pi * R ** 3, 1e-3)
