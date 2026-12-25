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
        _title = _name.replace("_", " ").capitalize()
        CASES[_name] = Case(_name, _title, tuple(_phys), "closed-form results, written by the independent audit",
                            _wrap(_fn), _name in SLOW)
