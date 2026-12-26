"""Verification suite: every physics module and coupling against a known solution.

Each case builds a model through the same public interface a user has, solves it, and compares
numbers with a closed-form result or a published benchmark value. ``concursus verify`` runs the
suite and prints the table; the tests in ``tests/`` fail if any check is outside its tolerance.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from . import references

CASES: dict = {}
IDENTITIES = ("balance", "support force", "flow out (m2", "wall drag", "heat leaving", "solute kept", "centre velocity (m/s)",
              "heat released / reactant")


@dataclass
class Check:
    label: str
    got: float
    ref: float
    tol: float                      # allowed relative error (absolute if ref is 0)

    @property
    def error(self):
        return abs(self.got - self.ref) / abs(self.ref) if self.ref else abs(self.got)

    @property
    def ok(self):
        return self.error <= self.tol

    @property
    def identity(self):
        """True for a conservation identity: it holds for any mesh, so it checks the bookkeeping and
        not the accuracy of the physics. These are counted apart."""
        return any(w in self.label for w in IDENTITIES)


@dataclass
class Case:
    name: str
    title: str
    physics: tuple
    reference: str
    fn: object
    slow: bool = False
    checks: list = field(default_factory=list)
    seconds: float = 0.0
    error: str = ""

    @property
    def kind(self):
        """What the case is compared with: exact, benchmark or program (see ``references.KINDS``)."""
        return references.kind(self.name)

    @property
    def sources(self):
        """The works to look in, written out."""
        return references.citations(self.name)

    @property
    def ok(self):
        return not self.error and bool(self.checks) and all(c.ok for c in self.checks)


def case(name, title, physics, reference, slow=False):
    def deco(fn):
        CASES[name] = Case(name, title, tuple(physics), reference, fn, slow)
        return fn
    return deco


def run_case(name, backend=None):
    c = CASES[name]
    t0 = time.time()
    c.checks, c.error = [], ""
    try:
        c.checks = list(c.fn(backend) if backend else c.fn())
    except Exception as exc:        # a crash is a failed case, reported with its reason
        c.error = f"{type(exc).__name__}: {exc}"
    c.seconds = time.time() - t0
    return c


def run_all(names=None, slow=True, echo=None):
    load()
    out = []
    for n, c in CASES.items():
        if (names and n not in names) or (c.slow and not slow):
            continue
        out.append(run_case(n))
        if echo:
            echo(out[-1])
    return out


def load():
    from . import (benchmarks, columns, diffuse, em, extended, flow, heat, light, photochem, radiation, solid, transport,
                   viscoelastic, waves)
    # importing registers the cases; the same order whichever of these was imported first
    order = [m.__name__ for m in (em, flow, heat, solid, transport, extended, light, photochem, diffuse, columns, radiation, waves,
                                  benchmarks, viscoelastic)]
    for name in sorted(CASES, key=lambda n: order.index(CASES[n].fn.__module__)):
        CASES[name] = CASES.pop(name)


def quiet(spec, **kw):
    from ..solver import solve
    return solve(spec, **kw)
