"""The audit's closed-form comparisons (``probes/``) as cases of the suite.

Allowed error: 0.2 % unless listed in TOL. The listed ones are limited by mesh or time step, not by
the reference, and each tolerance sits at roughly three times the error observed when it was added.
"""
import importlib
import inspect

from . import CASES, Case, Check
from . import probes

PHYSICS = {"species": ["species"], "heat": ["heat"], "flow": ["flow"], "darcy": ["darcy"], "solid": ["solid"],
           "es": ["electrostatics"], "currents": ["currents"], "magnetic": ["magnetic"], "bed": ["packed_bed"],
           "pde": ["pde"], "solved": ["flow", "species"], "conjugate": ["flow", "heat"], "nernst": ["species"],
           "time": ["heat"], "units": []}
OVERRIDE = {"heat_viscous_couette": ["flow", "heat"], "darcy_drives_species": ["darcy", "species"]}
SLOW = {"bed_freundlich_and_dispersion", "bed_freundlich_feed", "conjugate_pipe"}
TOL = {
    # width of a front: limited by the default time-step tolerance (0.21 % when added)
    "Freundlich, feed 0.25: 10 % to 90 % breakthrough time (constant pattern)": 6e-3,
    # the foot of a front: 5.6 % of a value of 0.027 is 0.15 % of the feed concentration
    "fast uptake with dispersion (retarded front, flux inlet): c/c0 at x = 0.25": 1e-1,
    "fast uptake with dispersion (retarded front, flux inlet): c/c0 at x = 0.2": 6e-3,
    "general PDE with storage and convection coefficients: f at x = 0.4": 5e-3,
    "general PDE with storage and convection coefficients: f at x = 0.5": 6e-3,
}
DEFAULT_TOL = 2e-3

# what each case solves, and the formula it is compared with (derived by the audit; the works are in references.py)
ABOUT = {
    "heat_anisotropic": ("Wall that conducts differently along and across", "Heat flow = k_x dT H/W along x and k_y dT W/H along y"),
    "heat_coated_sphere": ("Heat-generating sphere with a coating", "Centre rise = Q Rc^2/(6 kc) + Q Rc^3/(3 ks) (1/Rc - 1/Ro)"),
    "heat_convection_2d_axi": ("Heated rod that loses heat by convection or by radiation",
                               "Axis rise = Q R/(2 h) + Q R^2/(4 k). By radiation: eps sigma (Tw^4 - Ta^4) = Q R/2"),
    "heat_thickness_area": ("Depth of a 2D model and area of a 1D model", "Totals grow with the depth and the area: 2 pi k dT d/ln(Ro/Ri) and k A dT/L"),
    "heat_transient_convection": ("Slab cooling by convection", "Series over the roots of z tan z = h L/k: sum of 4 sin z/(2 z + sin 2z) "
                                  "exp(-z^2 Fo) cos(z x/L)"),
    "heat_viscous_couette": ("Heat from friction between sliding plates", "Middle speed = U/2, middle rise = mu U^2/(8 k)"),
    "species_danckwerts_reactor": ("Reaction along a tube with dispersion", "c_out/c0 = 4 a exp(Pe/2)/((1+a)^2 exp(a Pe/2) - (1-a)^2 "
                                   "exp(-a Pe/2)), a = sqrt(1 + 4 Da/Pe), for closed ends"),
    "species_flux_and_transfer": ("Diffusion with a given flux, and through a film", "c = N L/D at the fed wall. With a film in series: "
                                  "N = c0/(L/D + 1/k)"),
    "species_two_species_reaction": ("A turns into B while both diffuse", "A at the closed end = A0/cosh(L sqrt(k/D)), and A + B = A0 everywhere"),
    "darcy_drives_species": ("Reacting solute carried by flow through a porous body", "The same as species_danckwerts_reactor, with the "
                             "speed kappa dp/(mu L) from Darcy's law"),
    "darcy_gravity_and_sources": ("Porous flow under gravity, with inflow and with a source", "p = rho g H, U mu L/kappa and Qm mu L^2/(8 kappa)"),
    "flow_hydrostatic": ("Water at rest under gravity", "Pressure difference = rho g H, speed = 0"),
    "flow_inlet_axi_and_3d": ("Developed inlet of a round pipe, axisymmetric and 3D", "Hagen-Poiseuille: dp = 8 mu L U/R^2"),
    "flow_radial_source": ("Flow outward from a cylinder", "u = U Ri/r, and Bernoulli's pressure rise"),
    "flow_startup": ("Start of flow between plates", "Steady parabola minus the series 4 G H^2/(mu (n pi)^3) sin(n pi y/H) "
                     "exp(-(n pi)^2 nu t/H^2) over odd n"),
    "flow_taylor_couette": ("Flow between a turning and a still cylinder", "Speed = A r + B/r, pressure from dp/dr = rho u^2/r"),
    "solid_3d_bending": ("End-loaded cantilever in 3D", "Timoshenko beam: P L^3/(3 E I) + P L/(kappa G A), kappa = 5/6. Bending stress = M y/I"),
    "solid_axial_modes": ("Bar vibrating along its length", "f = sqrt(E/rho)/(4 L)"),
    "solid_constrained_thermal_and_swelling": ("Heated or swelling bar held at its ends", "-E alpha dT in plane stress, -E alpha dT/(1 - nu) "
                                               "in plane strain. Free swelling: e0 L"),
    "solid_large_with_poisson": ("Block stretched by 30 %", "St. Venant-Kirchhoff in plane strain: S = lambda tr(E) + 2 G E, with the sides free"),
    "solid_pure_shear": ("Square in pure shear", "Stress = G gamma, von Mises stress = sqrt(3) G gamma"),
    "solid_self_weight": ("Column under its own weight", "Settling = rho g H^2/(2 E), stress at the base = -rho g H"),
    "solid_spring_and_displacement": ("Block on springs, and block pulled to a given length", "Traction/stiffness. E d/L in plane stress, "
                                      "E d/(L (1 - nu^2)) in plane strain"),
    "bed_freundlich_and_dispersion": ("Columns: Freundlich isotherm, and fast uptake with dispersion", "Mass balance: mean breakthrough time = "
                                      "L (eps + rho q0/c0)/u. Fast uptake: front in a dispersing column with a flux inlet by van Genuchten and "
                                      "Alves"),
    "bed_freundlich_feed": ("Breakthrough of a column, Freundlich isotherm", "Constant-pattern front for linear driving force uptake: "
                            "dt = dphi/(k (phi^n - phi)), by quadrature"),
    "currents_bc_and_2d": ("Current through a bar and a ring, with its heat", "V = J L/sigma, I = 2 pi sigma V/ln(Ro/Ri), "
                           "rise of the insulated inner wall = sigma V^2/(2 k)"),
    "es_layers_and_charge": ("Insulating layers between plates, and a charged surface", "Charge = eps0 V/sum(L/eps_r), V = s L/eps"),
    "magnetic_material_and_eddy": ("Wire in a magnetic medium, eddy currents, current sheet", "Ampere: B = mu0 mu_r I/(2 pi r). Diffusion into a "
                                   "conductor: A = A0 erfc(x/(2 sqrt(t/(mu sigma)))). Sheet: B = mu0 Js"),
    "pde_transient_convection": ("General equation set up as a moving front", "The Ogata and Banks front with v = b/da and D/da"),
    "conjugate_pipe": ("Pipe with a solid wall heated from outside", "Nu = 48/11, drop across the wall = q R ln(Ro/R)/k, rise from the energy balance"),
    "nernst_planck_drift": ("Ion in a uniform electric field", "c = 1 - (exp(P x/L) - 1)/(exp(P) - 1), P = F V/(R T)"),
    "solved_flow_graetz_species": ("Solute taken up by the wall of a pipe, with solved flow", "Sh = 3.6568 far downstream"),
    "time_dependent_bc_and_piecewise": ("Surface heated steadily hotter, and heat in one half only", "Rise = b t ((1 + 2 e^2) erfc(e) - "
                                        "2 e exp(-e^2)/sqrt(pi)), e = x/(2 sqrt(alpha t)). Half-heated slab: Q L^2/(16 k)"),
    "units": ("Units", "Definitions of the units"),
}


def _wrap(fn):
    def run():
        probes.ROWS.clear()
        fn()
        rows = list(probes.ROWS)
        for group, label, got, ref in rows:
            yield Check(label, got, ref, TOL.get(label, DEFAULT_TOL if ref else 1e-6))
    return run


for _m in ("p1", "p2", "p3", "p4", "p5", "p6"):
    _mod = importlib.import_module(f".probes.{_m}", __package__)
    for _name, _fn in inspect.getmembers(_mod, inspect.isfunction):
        if _fn.__module__ != _mod.__name__ or _name.startswith("_"):
            continue
        _phys = OVERRIDE.get(_name, PHYSICS.get(_name.split("_")[0], []))
        CASES[_name] = Case(_name, ABOUT[_name][0], tuple(_phys), ABOUT[_name][1], _wrap(_fn), _name in SLOW)
