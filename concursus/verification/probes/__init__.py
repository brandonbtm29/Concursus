"""Closed-form comparisons written by an independent audit of the first suite (December 2026).

They cover features the first 37 cases did not reach: flux, transfer and inflow conditions, body
forces, springs, swelling, surface charge and current, eddy currents, Freundlich uptake, solved
flow carrying heat and species, Darcy flow with gravity and sources, units. Each function calls
``chk(group, label, computed, reference)``; ``extended.py`` turns each function into a case.
"""
ROWS = []


def chk(group, label, got, ref, note=""):
    ROWS.append((group, label, float(got), float(ref)))
