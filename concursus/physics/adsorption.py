"""Packed beds that take a solute up: with one rate constant for the uptake (``packed_bed``), or with
porous particles resolved from their surface to their centre (``porous_bed``)."""

import numpy as np

from ..expr import ExprError, evaluate
from ..isotherms import FORMS, value
from .base import BC, FieldSpec, Param, Physics, add, advection_diffusion, dot, is_zero, mul
from .heat import resolve_velocity

ISOTHERM = [
    Param("isotherm", "Isotherm", "langmuir", "",
          "; ".join(f"{i.name}: {i.formula}" for i in FORMS.values()) + "; custom: q_star", kind="choice", choices=(*FORMS, "custom")),
    Param("KH", "Linear: K", "1", "m3/kg", "q* = K c", optional=True),
    Param("qm", "Capacity", "1", "mol/kg", "Langmuir, Sips, Toth, Redlich-Peterson and the first site of dual_langmuir",
          optional=True),
    Param("b", "Affinity", "1", "m3/mol", "goes with the capacity", optional=True),
    Param("m", "Spread exponent", "1", "", "Sips, Toth, Redlich-Peterson; 1 gives Langmuir back", optional=True),
    Param("qm2", "Second site: capacity", "0", "mol/kg", "dual_langmuir", optional=True),
    Param("b2", "Second site: affinity", "1", "m3/mol", "dual_langmuir", optional=True),
    Param("Kf", "Freundlich: K", "1", "mol/kg (m3/mol)^n", optional=True),
    Param("nf", "Freundlich: exponent n", "0.5", "", "q* = Kf c^n", optional=True),
    Param("q_star", "Custom: q*", "", "mol/kg", "any expression in the solutes and T", optional=True),
]


class PackedBed(Physics):
    type = "packed_bed"
    label = "Packed bed with adsorption"
    equation = "eps dc/dt + rho_b dq/dt + u.grad c = div(eps D_L grad c),  dq/dt = k (q*(c) - q)"
    params = [
        Param("solute", "Solute name", "c", kind="text"),
        Param("eps", "Bed void fraction", "0.4", ""),
        Param("rho_b", "Bulk (bed) density", "500", "kg/m3"),
        Param("D_L", "Dispersion coefficient", "1e-7", "m2/s", "axial and radial, on interstitial velocity"),
        Param("k", "Uptake rate constant", "1e-3", "1/s", "linear driving force"),
        *ISOTHERM,
        Param("dH", "Heat of adsorption", "0", "J/mol", "negative releases heat; available as Q_ads", optional=True),
        Param("velocity", "Superficial velocity", "auto", "m/s", "auto uses solved flow; or [u, v, w]", kind="vector"),
        Param("stabilise", "Stabilise convection", True, kind="flag"),
    ]
    bcs = [
        BC("concentration", "Concentration", [Param("c", "Concentration", "1", "mol/m3")]),
        BC("inflow", "Inflow (Danckwerts)", [Param("c_in", "Feed concentration", "1", "mol/m3")]),
        BC("no_flux", "Wall or outflow"),
    ]
    verified_by = ("linear_ldf_column", "langmuir_column", "bed_freundlich_and_dispersion", "bed_freundlich_feed", "adsorption_heat",
                   "isotherm_columns")

    def __init__(self, spec, model):
        super().__init__(spec, model)
        self.c = str(self.get("solute"))
        self.q = f"q_{self.c}"

    def fields(self):
        o = self.field_order()
        return [FieldSpec(self.c, self.domains, o, self.c, self, f"Concentration of {self.c}", "mol/m3"),
                FieldSpec(self.q, self.domains, o, self.q, self, f"Loading of {self.c}", "mol/kg")]

    def q_star(self, ctx, c=None):
        """Loading in equilibrium with ``c``, by default the concentration between the particles."""
        kind, c = self.get("isotherm", ctx), ctx.val(self.c) if c is None else c
        if kind == "custom":
            return self.ev(ctx, "q_star")
        if kind not in FORMS:
            raise ExprError(f"unknown isotherm '{kind}'")
        return value(kind, ctx.M, c, [self.ev(ctx, p) for p in FORMS[kind].params], 1e-6 * self.feed_scale(ctx))

    def feed_scale(self, ctx):
        for items in self.conditions.values():
            for bc in items:
                v = bc.get("c_in", bc.get("c"))
                if v not in (None, "", 0, "0"):
                    return ctx.ev(v)
        for v in self.starts():                         # a jar has no feed: what it starts with sets the scale
            if v not in (None, "", 0, "0") and self._constant(ctx, v):
                return ctx.ev(v)
        return 1.0

    def starts(self):
        """Concentrations at the start."""
        return [self.initial().get(self.c)]

    @staticmethod
    def _constant(ctx, v):
        """A plain positive number, so not a pattern in space that is zero somewhere."""
        try:
            return float(ctx.model.number(v)) > 0
        except (ExprError, TypeError, ValueError):
            return False

    def residual(self, ctx):
        c, q = self.c, self.q
        k = self.ev(ctx, "k")
        uptake = k * (self.q_star(ctx) - ctx.val(q))
        eps = self.ev(ctx, "eps")
        store = mul(eps, ctx.dt(c))
        time = not isinstance(ctx.dt(q), float)
        sink = mul(self.ev(ctx, "rho_b"), uptake) if time else 0.0
        out = advection_diffusion(ctx, c, 1.0, resolve_velocity(self, ctx), eps * self.ev(ctx, "D_L"),
                                  mul(-1.0, sink), reaction_dt=store, stabilise=self.get("stabilise"))
        return add(out, add(ctx.dt(q), mul(-1.0, uptake)) * ctx.test(q))

    def turnover(self, ctx):
        """Amount going from the liquid onto the particles, per volume and time."""
        return mul(self.ev(ctx, "rho_b"), ctx.dt(self.q))

    def dirichlet(self, bc, boundary):
        return {self.c: self.bc_get(bc, "c")} if bc["type"] == "concentration" else {}

    def boundary_residual(self, ctx, bc):
        if bc["type"] != "inflow":
            return 0.0
        vel = resolve_velocity(self, ctx)
        if vel is None:
            raise ExprError("an inflow condition needs a velocity")
        un = mul(-1.0, dot(vel, ctx.n))
        return mul(-1.0, un * (ctx.ev(self.bc_get(bc, "c_in")) - ctx.val(self.c)) * ctx.test(self.c))

    def derived(self):
        s = self.c
        return {
            f"qstar_{s}": (f"Equilibrium loading of {s} (mol/kg)", self.q_star),
            f"held_{s}": (f"Total {s} held (mol/m3)",
                          lambda ctx: self.ev(ctx, "eps") * ctx.val(s) + self.ev(ctx, "rho_b") * ctx.val(self.q)),
            "Q_ads": ("Heat released by adsorption (W/m3)",
                      lambda ctx: -1.0 * self.ev(ctx, "dH") * self.ev(ctx, "rho_b") * self.ev(ctx, "k")
                      * (self.q_star(ctx) - ctx.val(self.q))),
        }


def radial_rule(n):
    """Points and matrices for a sphere of radius 1 with ``n`` interior points and one on the surface.

    The profile is a polynomial in r^2 through the points, which are those of the Gauss-Radau rule for a
    sphere (roots of a Jacobi polynomial, and r = 1). Returns the radii, the weights W of the rule
    (they add up to 1/3) and the stiffness K_ij = int l_i' l_j' r^2 dr, which the rule integrates exactly.
    The rows of K add up to zero, so what crosses the surface is exactly what is stored."""
    from scipy.special import roots_jacobi
    x, _ = roots_jacobi(n, 1.0, 0.5)                    # weight (1 - u) u^(1/2) on 0 < u = r^2 < 1
    u = np.append((x + 1) / 2, 1.0)
    powers = np.arange(n + 1)
    W = np.linalg.solve(u[None, :] ** powers[:, None], 1.0 / (2 * powers + 3))
    r, D = np.sqrt(u), np.zeros((n + 1, n + 1))         # D[k, i] = l_i'(r_k)
    bary = np.array([1 / np.prod(u[i] - np.delete(u, i)) for i in range(n + 1)])
    for k in range(n + 1):
        for i in range(n + 1):
            if i != k:
                D[k, i] = bary[i] / bary[k] / (u[k] - u[i])
        D[k, k] = -D[k].sum()
        D[k] *= 2 * r[k]
    return r, W, (D * (W)[:, None]).T @ D


class PorousBed(PackedBed):
    type = "porous_bed"
    label = "Packed bed of porous particles"
    equation = ("eps dc/dt + u.grad c = div(eps D_L grad c) - (1-eps) (3/R_p) k_f (c - cp at the surface),  "
                "eps_p dcp/dt + rho_p dq/dt = 1/r^2 d/dr[r^2 (D_p dcp/dr + rho_p D_s dq/dr)],  q = q*(cp)")
    params = [
        Param("solute", "Solute name", "c", kind="text"),
        Param("eps", "Bed void fraction", "0.4", "", "space between the particles"),
        Param("D_L", "Dispersion coefficient", "1e-7", "m2/s", "axial and radial, on interstitial velocity"),
        Param("R_p", "Particle radius", "0.25[mm]", "m"),
        Param("rho_p", "Particle density", "800", "kg/m3",
              "dry adsorbent per volume of particle with its pores; bed density / (1 - eps)"),
        Param("eps_p", "Particle porosity", "0.5", "", "liquid-filled pores per volume of particle"),
        Param("D_p", "Pore diffusivity (effective)", "1e-10", "m2/s",
              "per area of particle: porosity times diffusivity over tortuosity"),
        Param("D_s", "Surface diffusivity", "0", "m2/s", "of the adsorbed solute along the pore walls"),
        Param("k_f", "Film coefficient", "1e-5", "m/s", "from the liquid to the outer surface of the particles"),
        *ISOTHERM,
        Param("cp_start", "Concentration in the pores at the start", "0", "mol/m3",
              "the loading starts in equilibrium with it"),
        Param("n_r", "Points along the radius", 5, "", "between centre and surface; more for a sharp front inside", kind="int"),
        Param("particles_in", "Domains with particles", "", "", "all when left out; elsewhere it is open liquid",
              kind="names", optional=True),
        Param("dH", "Heat of adsorption", "0", "J/mol", "negative releases heat; available as Q_ads", optional=True),
        Param("velocity", "Superficial velocity", "auto", "m/s", "auto uses solved flow; or [u, v, w]", kind="vector"),
        Param("stabilise", "Stabilise convection", True, kind="flag"),
    ]
    bcs = PackedBed.bcs
    verified_by = ("stirred_jar", "porous_column_linear", "porous_column_langmuir", "porous_column_two_solutes",
                   "porous_column_displacement",
                   "porous_column_freundlich", "trace_jar_freundlich",
                   "steep_jar_surface_diffusion")

    def __init__(self, spec, model):
        super().__init__(spec, model)
        inside = self.get("particles_in") or self.domains
        self.packed = [inside] if isinstance(inside, str) else list(inside)
        unknown = [d for d in self.packed if d not in self.domains]
        if unknown:
            raise ExprError(f"{self.label}: particles_in names {', '.join(unknown)}, which is not one of its domains")
        n = int(self.get("n_r"))
        if not 1 <= n <= 20:
            raise ExprError(f"{self.label}: n_r must be between 1 and 20")
        self.radii, self.W, self.K = radial_rule(n)
        tags = [*range(1, n + 1), "s"]                  # 1 is nearest the centre, s the surface
        self.cp, self.qp = [f"cp_{self.c}_{i}" for i in tags], [f"{self.q}_{i}" for i in tags]

    def fields(self):
        o, s = self.field_order(), self.c
        where = [f"at {r:.3f} of the particle radius" for r in self.radii[:-1]] + ["at the particle surface"]
        return [FieldSpec(s, self.domains, o, s, self, f"Concentration of {s}", "mol/m3"),
                *(FieldSpec(f, self.packed, o, f"cp_{s}", self, f"Pore concentration of {s} {w}", "mol/m3", local=True)
                  for f, w in zip(self.cp, where)),
                *(FieldSpec(f, self.packed, o, self.q, self, f"Loading of {s} {w}", "mol/kg", local=True)
                  for f, w in zip(self.qp, where))]

    def initial(self):
        start = self.get("cp_start")
        out = dict(super().initial())
        for f, q in zip(self.cp, self.qp):
            out.setdefault(f, start)
            out.setdefault(q, f"qstart_{self.c}")
        return out

    def starts(self):
        return [super(PorousBed, self).initial().get(self.c), self.get("cp_start")]

    # ---- the isotherm at one point along the radius
    def q_star(self, ctx, c=None, at=None):
        if self.get("isotherm", ctx) != "custom" or (c is None and at is None):
            return super().q_star(ctx, c)
        return evaluate(self.get("q_star", ctx), lambda name: self._inside(ctx, name, at), ctx.M)

    def _inside(self, ctx, name, at):
        """A name in a custom isotherm: every solute with particles here means its value in the pores, at the
        same point along the radius. ``at`` is that point, or None for the state at the start."""
        for ph in ctx.model.physics:
            if isinstance(ph, PorousBed) and ph.c == name and (ctx.domain is None or ctx.domain in ph.packed):
                if at is None:
                    return ph.ev(ctx, "cp_start")
                if len(ph.cp) != len(self.cp):
                    raise ExprError("solutes that share an isotherm need the same n_r")
                return ctx.val(ph.cp[at])
        if name in ctx.model.parameters:
            text = ctx.model.parameters[name]
            return evaluate(text, lambda n: self._inside(ctx, n, at), ctx.M) if isinstance(text, str) else float(text)
        return ctx.resolve(name)

    def _start(self, ctx):
        if self.get("isotherm", ctx) == "custom":
            return evaluate(self.get("q_star", ctx), lambda name: self._inside(ctx, name, None), ctx.M)
        c = self.ev(ctx, "cp_start")
        return 0.0 if is_zero(c) else self.q_star(ctx, c)

    # ---- equations
    def _has_particles(self, ctx):
        return ctx.domain is None or ctx.domain in self.packed

    def _film(self, ctx):
        """Amount entering the particles per volume of bed and time."""
        if not self._has_particles(ctx):
            return 0.0
        area = 3.0 * (1.0 - self.ev(ctx, "eps")) / self.ev(ctx, "R_p")
        return area * self.ev(ctx, "k_f") * (ctx.val(self.c) - ctx.val(self.cp[-1]))

    def residual(self, ctx):
        packed = self._has_particles(ctx)
        eps = self.ev(ctx, "eps") if packed else 1.0
        out = advection_diffusion(ctx, self.c, 1.0, resolve_velocity(self, ctx), eps * self.ev(ctx, "D_L"),
                                  mul(-1.0, self._film(ctx)), reaction_dt=mul(eps, ctx.dt(self.c)),
                                  stabilise=self.get("stabilise"))
        if not packed:
            return out
        R, ep, rho = self.ev(ctx, "R_p"), self.ev(ctx, "eps_p"), self.ev(ctx, "rho_p")
        Dp, Ds, kf = self.ev(ctx, "D_p"), self.ev(ctx, "D_s"), self.ev(ctx, "k_f")
        cp, q = [ctx.val(f) for f in self.cp], [ctx.val(f) for f in self.qp]
        rows = [out]
        moved = [add(mul(Dp, a), mul(rho * Ds, b)) for a, b in zip(cp, q)]
        for i, (f, g) in enumerate(zip(self.cp, self.qp)):
            row = add(mul(float(self.W[i]) * R * R, add(mul(ep, ctx.dt(f)), mul(rho, ctx.dt(g)))),
                      *(mul(float(k), v) for k, v in zip(self.K[i], moved)))
            if i == len(self.cp) - 1:
                row = add(row, mul(-1.0, R * kf * (ctx.val(self.c) - cp[-1])))
            rows += [row * ctx.test(f), (q[i] - self.q_star(ctx, cp[i], i)) * ctx.test(g)]
        return rows

    # ---- results
    def _mean(self, ctx, names, rate=False):
        """Average over the volume of a particle."""
        if not self._has_particles(ctx):
            return 0.0
        return add(*(mul(3.0 * float(w), (ctx.dt if rate else ctx.val)(f)) for w, f in zip(self.W, names)))

    def stored(self, ctx, rate=False):
        """Amount per volume of bed: between the particles, in their pores and adsorbed."""
        packed = self._has_particles(ctx)
        eps = self.ev(ctx, "eps") if packed else 1.0
        free = mul(eps, (ctx.dt if rate else ctx.val)(self.c))
        if not packed:
            return free
        inside = add(mul(self.ev(ctx, "eps_p"), self._mean(ctx, self.cp, rate)),
                     mul(self.ev(ctx, "rho_p"), self._mean(ctx, self.qp, rate)))
        return add(free, mul(1.0 - eps, inside))

    def derived(self):
        s = self.c
        return {
            self.q: (f"Loading of {s}, average over the particles (mol/kg)", lambda ctx: self._mean(ctx, self.qp)),
            f"cp_{s}": (f"Pore concentration of {s}, average over the particles (mol/m3)",
                        lambda ctx: self._mean(ctx, self.cp)),
            f"qstar_{s}": (f"Loading in equilibrium with the liquid around the particles (mol/kg)",
                           lambda ctx: self._around(ctx)),
            f"qstart_{s}": (f"Loading of {s} at the start (mol/kg)",
                            lambda ctx: self._start(ctx) if self._has_particles(ctx) else 0.0),
            f"held_{s}": (f"Total {s} held (mol/m3)", self.stored),
            "Q_ads": ("Heat released by adsorption (W/m3)",
                      lambda ctx: mul(-1.0, mul(self.ev(ctx, "dH"), mul((1.0 - self.ev(ctx, "eps")) * self.ev(ctx, "rho_p"),
                                                                        self._mean(ctx, self.qp, rate=True))))
                      if self._has_particles(ctx) else 0.0),
        }

    def averages(self):
        return [self.q, f"cp_{self.c}"]

    def turnover(self, ctx):
        return add(self.stored(ctx, rate=True), mul(-1.0 * self.ev(ctx, "eps"), ctx.dt(self.c))) \
            if self._has_particles(ctx) else 0.0

    def _around(self, ctx):
        if not self._has_particles(ctx):
            return 0.0
        return PackedBed.q_star(self, ctx)

    def check(self):
        if all(str(self.get(k)) in ("0", "0.0") for k in ("D_p", "D_s")):
            return ["the particles have neither pore nor surface diffusion, so only their surface can take anything up"]
        return []
