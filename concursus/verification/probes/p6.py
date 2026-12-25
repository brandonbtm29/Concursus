import math, traceback
import numpy as np
from ...solver import solve
from . import chk

def bed_freundlich_feed():
    L, u, eps, rho, Kf, n, k, c0 = 0.05, 1e-3, 0.4, 500.0, 0.03, 0.5, 0.05, 0.25
    q0 = Kf * c0 ** n
    ts = L / u * (eps + rho * q0 / c0)
    r = solve({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": L / 400},
               "physics": [{"type": "packed_bed", "velocity": [u], "eps": eps, "rho_b": rho, "D_L": 1e-9, "isotherm": "freundlich",
                            "Kf": Kf, "nf": n, "k": k, "initial": {"c": 0, "q_c": 0},
                            "boundaries": {"left": {"type": "inflow", "c_in": c0}}}],
               "outputs": {"c_out": {"kind": "point", "expr": "c", "at": [L]}},
               "study": {"type": "transient", "times": [2.5 * ts], "tol": 1e-4}})
    t, c = np.array(r.history["t"]), np.array(r.history["c_out"]) / c0
    chk("packed bed", "Freundlich n = 0.5, feed 0.25: area above breakthrough = stoichiometric time", np.trapezoid(1 - c, t), ts)
    chk("packed bed", "Freundlich, feed 0.25: amount held at the end", r.integral("held_c"), (eps * c0 + rho * q0) * L)
    # constant-pattern front for LDF + Freundlich: dphi/dtau = k (phi^n - phi) in reduced loading -> t(0.9) - t(0.1) from quadrature
    from scipy.integrate import quad
    width = quad(lambda p: 1 / (k * (p ** n - p)), 0.1, 0.9)[0]
    when = lambda phi: float(np.interp(phi, c, t))
    chk("packed bed", "Freundlich, feed 0.25: 10 % to 90 % breakthrough time (constant pattern)", when(0.9) - when(0.1), width)
