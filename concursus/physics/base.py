"""What a physics module is, and the solver-neutral context its equations are written in.

A module states its equations once, as a weak residual built from *scalar* pieces: field values,
partial derivatives, test functions and coefficients. A solver backend only has to supply those
scalars. Vectors and tensors are plain Python lists, always three components long, so the same
residual serves 1D, 2D, axisymmetric and 3D models and every backend.

Sign convention: the residual R(v) is zero at the solution, and R(1 on a boundary) is what flows
*into* the domain there (heat, amount, or force on the body).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..expr import CONSTANTS, ExprError, evaluate

ZERO3 = (0.0, 0.0, 0.0)


PARAM_KINDS = {
    "expr": "a number or an expression, units in brackets allowed (the default)",
    "vector": "a list of expressions, one per axis or item",
    "choice": "one of the values in choices",
    "flag": "true or false",
    "text": "one line of free text, such as a name the user makes up",
    "int": "a whole number",
    "name": "one domain, boundary or field name of the model",
    "names": "a list of such names",
    "species": "the species of a module, each with D, R and z",
    "long": "text over several lines",
    "table": "names with a value each, one row per name, such as the element size per region",
}


@dataclass
class Param:
    """One input of a module, a boundary condition or any other section of the model file. The desktop
    window builds its forms from these, and ``concursus describe`` prints them.

    ``default`` is what applies when the setting is left out (empty when nothing does), ``unit`` the SI
    unit of the value, ``help`` one line on what it means. ``kind`` says how the value is written and
    which editor it gets; the allowed values are the keys of ``PARAM_KINDS``: expr, vector, choice, flag,
    text, int, name, names, species, long and table. ``choices`` lists the values of a choice.
    ``optional`` marks a setting that may stay blank. ``measure`` is 'any' for a setting whose unit follows from what
    the user solves for, which cannot be checked, and 'difference' for a difference between two temperatures."""
    name: str
    label: str
    default: object = "0"
    unit: str = ""
    help: str = ""
    kind: str = "expr"
    choices: tuple = ()
    optional: bool = False
    measure: str = ""


@dataclass
class BC:
    name: str
    label: str
    params: list = field(default_factory=list)
    help: str = ""


def is_zero(a):
    return isinstance(a, (int, float)) and a == 0


def add(*terms):
    out = 0.0
    for t in terms:
        if is_zero(t):
            continue
        out = t if is_zero(out) else out + t
    return out


def mul(a, b):
    if is_zero(a) or is_zero(b):
        return 0.0
    if isinstance(a, float) and a == 1.0:
        return b
    if isinstance(b, float) and b == 1.0:
        return a
    return a * b


def dot(a, b):
    return add(*(mul(x, y) for x, y in zip(a, b)))


def ddot(a, b):
    return add(*(mul(a[i][j], b[i][j]) for i in range(3) for j in range(3)))


def scale(s, a):
    return [mul(s, x) for x in a]


class Context:
    """Everything a residual may use, for one domain or boundary. ``P`` is the backend's provider."""

    def __init__(self, model, P, domain=None, boundary=None):
        self.model, self.P = model, P
        self.domain, self.boundary = domain, boundary
        self.dim, self.axisymmetric = model.dim, model.axisymmetric
        self.M = P.M
        self._busy: list[str] = []
        self._cache: dict = {}

    # ---- geometry
    @property
    def axes(self):
        return ("r", "z") if self.axisymmetric else ("x", "y", "z")[: self.dim]

    def coord(self, i):
        return self.P.coord(i)

    @property
    def n(self):
        return [self.P.normal(i) if i < self.dim else 0.0 for i in range(3)]

    @property
    def h(self):
        return self.P.h()

    @property
    def ease(self):
        """A factor on the terms that make a flow hard to start: 1, except while a first guess is made."""
        return getattr(self.P, "ease", 1.0)

    @property
    def push(self):
        """A factor on a body force that follows another field: 1, except on the way up to a hard flow."""
        return getattr(self.P, "push", 1.0)

    def weight(self):
        """Turns the mesh measure into a physical one (2 pi r, thickness or cross-section area)."""
        if self.axisymmetric:
            return 6.283185307179586 * self.coord(0)
        if self.dim < 3 and self.model.thickness != 1.0:
            return self.model.thickness
        return 1.0

    # ---- fields
    def has(self, name):
        spec = self.model.fields.get(name)
        return spec is not None and (self.domain is None or self.domain in spec.domains)

    def val(self, name):
        return self.P.value(name)

    def grad(self, name):
        return [self.P.deriv(name, i) if i < self.dim else 0.0 for i in range(3)]

    def dt(self, name):
        return self.P.dt(name)

    def dtt(self, name):
        return self.P.dtt(name)

    def past(self, name):
        """What the value of a field that ``follows`` is made of: (a0, h, still, old). Its rate over the time
        step being solved is a0 * value + h, and with ``still`` = 1 (no step taken yet) it keeps the value ``old``."""
        return self.P.past(name)

    def test(self, name):
        return self.P.test(name)

    def tgrad(self, name):
        return [self.P.test_deriv(name, i) if i < self.dim else 0.0 for i in range(3)]

    def lap(self, name):
        """Laplacian of a scalar field inside elements (0 where a backend cannot supply it)."""
        out = self.P.laplacian(name)
        if self.axisymmetric and not is_zero(out):
            out = out + self.over_r(self.P.deriv(name, 0), 0.0)
        return out

    # ---- vector fields; names is a list with None for components that do not exist
    def vec(self, names):
        return [self.val(n) if n else 0.0 for n in names]

    def over_r(self, value, limit):
        """value / r, with its limit used on the axis."""
        if is_zero(value):
            return 0.0
        r, tiny = self.coord(0), 1e-9 * self.model.geometry.size
        M = self.M
        return M.call("where", M.compare(">", r, tiny), value / M.call("max", r, tiny), limit)

    def grad_vec(self, names, test=False):
        """3x3 gradient G[i][j] = d v_i / d x_j. Axisymmetric components are (r, z, theta), and the
        hoop term v_r/r sits at [2][2]."""
        g, v = (self.tgrad, self.test) if test else (self.grad, self.val)
        G = [g(n) if n else [0.0, 0.0, 0.0] for n in names]
        if self.axisymmetric and names[0]:
            G[2] = [0.0, 0.0, self.over_r(v(names[0]), 0.0 if test else G[0][0])]
        return G

    @staticmethod
    def trace(G):
        return add(G[0][0], G[1][1], G[2][2])

    @staticmethod
    def sym(G):
        return [[mul(0.5, add(G[i][j], G[j][i])) if i != j else G[i][i] for j in range(3)] for i in range(3)]

    # ---- expressions
    def ev(self, text):
        """Evaluate a user expression here. It may use coordinates, t, fields, parameters, derived
        quantities of any module, and this domain's material as ``mat.k``."""
        if isinstance(text, (int, float)):
            return float(text)
        return evaluate(text, self.resolve, self.M)

    def ev_vec(self, texts):
        texts = list(texts) if isinstance(texts, (list, tuple)) else [texts]
        out = [self.ev(t) if t not in (None, "") else 0.0 for t in texts][:3]
        return out + [0.0] * (3 - len(out))

    def resolve(self, name):
        if name in self._cache:
            return self._cache[name]
        if name in self._busy:
            raise ExprError(f"'{name}' is defined in terms of itself")
        self._busy.append(name)
        try:
            out = self._resolve(name)
        finally:
            self._busy.pop()
        self._cache[name] = out
        return out

    def _resolve(self, name):
        m = self.model
        if name in self.axes:
            return self.coord(self.axes.index(name))
        if name == "t":
            return self.P.time()
        if name in ("nx", "ny", "nz", "nr") and self.boundary:
            i = {"nx": 0, "nr": 0, "ny": 1, "nz": 1 if self.axisymmetric else 2}[name]
            return self.n[i]
        if name.startswith("d:"):
            _, f, x = name.split(":")
            if f not in m.fields or x not in self.axes:
                raise ExprError(f"d({f},{x}) needs a solved field and one of {', '.join(self.axes)}")
            return self.P.deriv(f, self.axes.index(x))
        if name.startswith("dt:"):
            f = name[3:]
            if f not in m.fields:
                raise ExprError(f"dt({f}) needs a solved field")
            return self.P.dt(f)
        if name in m.fields:
            if not self.has(name):
                raise ExprError(f"'{name}' is not solved in the domain '{self.domain}'")
            return self.val(name)
        if name.startswith("mat."):
            return self.material(name[4:])
        if name in m.parameters:
            return self.ev(m.parameters[name])
        if name in m.geometry.params:
            return m.geometry.params[name]
        for ph in m.physics:
            table = ph.derived()
            if name in table:
                if self.domain is not None and self.domain not in ph.domains:
                    if name in ph.on_surfaces:
                        raise ExprError(f"'{name}' belongs to a surface of {', '.join(ph.domains)}, not of '{self.domain}'")
                    return 0.0
                return table[name][1](self)
        if name == "T":
            return self.ev(m.T_ref)
        if name in CONSTANTS:
            return CONSTANTS[name]
        raise ExprError(f"unknown name '{name}'" + (f" in the domain '{self.domain}'" if self.domain else ""))

    def material(self, prop):
        props = self.model.materials.get(self.domain, {})
        if prop not in props:
            raise ExprError(f"the material of '{self.domain}' has no property '{prop}'")
        return self.ev(props[prop])

    def velocity(self):
        """Velocity from whichever module moves fluid here, or None."""
        for ph in self.model.physics:
            if self.domain in ph.domains:
                v = ph.velocity(self)
                if v is not None:
                    return v
        return None


@dataclass
class FieldSpec:
    name: str
    domains: list
    order: int
    group: str                  # components of one vector share a group for convergence checks
    physics: object = None
    label: str = ""
    unit: str = ""
    algebraic: bool = False     # no time derivative: follows the other fields at once (light, not heat)
    local: bool = False         # its equation holds point by point, with no derivative in space: the solver
                                # eliminates it element by element, so it adds little to the linear system
    follows: bool = False       # a local field without an equation of its own: at the end of a time step its value
                                # is a formula in the other fields and its own past (Physics.follow), so it is no
                                # unknown at all. Residuals reach it through Context.past


class Physics:
    """Base class. Subclasses fill in the class attributes and override what they need."""
    type = ""
    label = ""
    equation = ""
    params: list = []
    bcs: list = []
    on_surfaces: tuple = ()     # quantities that exist on boundaries only, seen from its own domains
    verified_by: tuple = ()     # names of cases in the verification suite
    saddle = False              # True when one of its fields has no diagonal of its own, which iterative solvers dislike

    def __init__(self, spec: dict, model):
        self.spec, self.model = dict(spec), model
        self.name = spec.get("name") or self.type
        self.domains = list(spec.get("domains") or model.geometry.domains())
        self.conditions: dict = {}
        known = {b.name for b in self.bcs}
        for bnd, bc in (spec.get("boundaries") or {}).items():
            items = bc if isinstance(bc, list) else [bc]
            for it in items:
                if it.get("type") not in known:
                    raise ExprError(f"{self.label}: no boundary condition '{it.get('type')}' "
                                    f"(use {', '.join(sorted(known))})")
            self.conditions[bnd] = items
        allowed = {p.name for p in self.params} | {"type", "name", "domains", "boundaries", "per_domain", "initial",
                                                    "order"}
        extra = set(self.spec) - allowed
        if extra:
            raise ExprError(f"{self.label}: unknown setting {', '.join(sorted(extra))}")

    # ---- settings
    def get(self, key, ctx=None):
        """A setting, taking the per-domain override if there is one."""
        if ctx is not None and ctx.domain:
            over = (self.spec.get("per_domain") or {}).get(ctx.domain) or {}
            if key in over:
                return over[key]
        if self.spec.get(key) not in (None, ""):
            return self.spec[key]
        for p in self.params:
            if p.name == key:
                return p.default
        raise KeyError(key)

    def ev(self, ctx, key):
        return ctx.ev(self.get(key, ctx))

    @staticmethod
    def bc_get(bc, key, default=None):
        v = bc.get(key)
        if v in (None, ""):
            if default is None:
                raise ExprError(f"the boundary condition '{bc['type']}' needs a value for '{key}'")
            return default
        return v

    # ---- to override
    def fields(self) -> list[FieldSpec]:
        raise NotImplementedError

    def residual(self, ctx):
        """Integrand over ``ctx.domain``, or a list of integrands to add up. With many fields a list is
        much faster: the solver then differentiates each part only by the fields that are in it."""
        raise NotImplementedError

    def boundary_residual(self, ctx, bc):
        """Integrand over ``ctx.boundary`` for one boundary condition (0 if it is essential)."""
        return 0.0

    def dirichlet(self, bc, boundary) -> dict:
        """Essential values {field: expression or callable(ctx)}."""
        return {}

    def boundary_items(self) -> dict:
        """Boundary conditions to assemble, {boundary: [conditions]}: the ones in the model file, plus
        any that a module applies by itself to boundaries the file does not mention."""
        return self.conditions

    def follow(self, ctx) -> dict:
        """{field: value at the end of the time step} for the fields declared with ``follows``."""
        return {}

    def auto_conditions(self) -> list:
        """(boundary, field, value) applied unless the user set something there, e.g. symmetry on the axis."""
        return []

    def initial(self) -> dict:
        return self.spec.get("initial") or {}

    def averages(self) -> list:
        """Derived names that stand for this physics' local fields in pictures nobody asked for in detail."""
        return []

    def derived(self) -> dict:
        """name -> (description with unit, function(ctx))."""
        return {}

    def leads(self):
        """True for physics that heats or loads the others and is worth solving by itself first, as a start."""
        return False

    def drives(self) -> tuple:
        """Fields of other modules whose equations this one adds to (a beam that heats: T). What it adds
        is written in weak form by the two methods below, so that the total does not depend on the mesh."""
        return ()

    def drive(self, ctx, name):
        """Integrand over ``ctx.domain`` added to the residual of the field ``name``."""
        return 0.0

    def drive_boundary(self, ctx, bc, name):
        """Integrand over ``ctx.boundary`` added to the residual of the field ``name``."""
        return 0.0

    def drive_source(self, ctx, name):
        """The same addition as a source at a point, for the stabilisation of moving media."""
        return 0.0

    def velocity(self, ctx):
        return None

    def element_size(self, domain):
        """The element size (m) this physics needs in a domain, for meshes the user leaves to the program. 1D only."""
        return None

    def check(self) -> list[str]:
        """Warnings about the setup, in plain words."""
        return []

    def doubts(self, extreme) -> list[str]:
        """Warnings about a finished answer. ``extreme(expr, domains)`` gives the smallest value of a quantity in it."""
        return []

    # ---- helpers
    def vector_names(self, planar, axi):
        """Component names padded to three with None; axisymmetric order is (r, z, theta)."""
        names = list(axi) if self.model.axisymmetric else list(planar)[: self.model.dim]
        return names + [None] * (3 - len(names))

    def field_order(self):
        return int(self.spec.get("order") or self.model.order)


def advection_diffusion(ctx, name, capacity, vel, k, source, reaction_dt=None, stabilise=True,
                        weak_source=0.0):
    """Weak residual of  capacity*(dT/dt + vel . grad T) - div(k grad T) = source.

    ``k`` is a scalar or a list of three. With flow, a residual-based SUPG term is added: it
    vanishes for the exact solution and leaves the boundary totals untouched. ``weak_source`` is a source
    that another module adds to this equation in weak form; only the SUPG term needs to know it here."""
    v, gv, g = ctx.test(name), ctx.tgrad(name), ctx.grad(name)
    ks = list(k) if isinstance(k, (list, tuple)) else [k] * 3
    flux = [mul(ks[i], g[i]) for i in range(3)]
    out = dot(flux, gv)
    rate = mul(capacity, ctx.dt(name)) if reaction_dt is None else reaction_dt
    strong = add(rate, mul(-1.0, source))
    if vel is not None:
        strong = add(strong, mul(capacity, dot(vel, g)))
    if not is_zero(strong):
        out = add(out, strong * v)
    if vel is not None and stabilise:
        M = ctx.M
        speed2 = dot(vel, vel)
        if not is_zero(speed2):
            h = ctx.h / ctx.model.fields[name].order
            kk = add(*(ks[i] for i in range(ctx.dim))) / float(ctx.dim)
            a2 = capacity * capacity * speed2
            tau = 1.0 / M.call("sqrt", 4.0 * a2 / (h * h) + 144.0 * kk * kk / (h * h * h * h) + 1e-300)
            full = add(strong, mul(-1.0, weak_source), mul(-1.0, mul(kk, ctx.lap(name))))
            out = add(out, tau * full * mul(capacity, dot(vel, gv)))
    return out
