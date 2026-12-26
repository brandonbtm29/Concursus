from ..expr import ExprError
from .base import BC, FieldSpec, Param, Physics, add, advection_diffusion, dot, mul
from .heat import resolve_velocity


class Species(Physics):
    type = "species"
    label = "Species transport"
    equation = "dc/dt + u.grad c = div(D grad c + z D F/(R T) c grad V) + R"
    params = [
        Param("species", "Species", {"c": {"D": "1e-9", "R": "0", "z": "0"}}, "",
              "per species: D diffusivity (m2/s), R production rate (mol/(m3 s)), z charge number", kind="species"),
        Param("velocity", "Velocity", "auto", "m/s", "auto uses solved flow; none; or [u, v, w]", kind="vector"),
        Param("stabilise", "Stabilise convection", True, kind="flag"),
    ]
    _which = Param("species", "Applies to", "all", "", "one species, or all of them when left out", kind="name",
                   optional=True)
    bcs = [
        BC("concentration", "Concentration", [Param("c", "Concentration", "1", "mol/m3"), _which]),
        BC("flux", "Flux in", [Param("N", "Inward flux", "0", "mol/(m2 s)", "e.g. -k*c for a wall reaction"), _which]),
        BC("inflow", "Inflow (Danckwerts)", [Param("c_in", "Feed concentration", "1", "mol/m3"), _which],
           "total flux fixed at velocity times feed concentration"),
        BC("transfer", "Mass transfer to a bulk", [Param("k", "Transfer coefficient", "1e-5", "m/s"),
                                                    Param("c_ext", "Bulk concentration", "0", "mol/m3"), _which]),
        BC("no_flux", "No flux or outflow", help="no diffusive flux; flow may still carry species out"),
    ]
    verified_by = ("thiele_sphere", "ogata_banks", "taylor_aris", "prater", "double_layer", "species_danckwerts_reactor",
                   "species_flux_and_transfer", "solved_flow_graetz_species", "fisher_wave")

    def __init__(self, spec, model):
        super().__init__(spec, model)
        sp = self.get("species")
        if not isinstance(sp, dict) or not sp:
            raise ExprError("Species transport needs at least one species, e.g. {A: {D: 1e-9}}")
        self.species = {k: (v if isinstance(v, dict) else {"D": v}) for k, v in sp.items()}
        for k, v in self.species.items():
            if set(v) - {"D", "R", "z"}:
                raise ExprError(f"species '{k}': unknown setting {', '.join(set(v) - {'D', 'R', 'z'})}")

    def fields(self):
        return [FieldSpec(s, self.domains, self.field_order(), s, self, f"Concentration of {s}", "mol/m3")
                for s in self.species]

    def _prop(self, ctx, s, key, default):
        over = ((self.spec.get("per_domain") or {}).get(ctx.domain) or {}).get(s) or {}
        return over.get(key, self.species[s].get(key, default))

    def residual(self, ctx):
        vel, out = resolve_velocity(self, ctx), 0.0
        for s in self.species:
            D = ctx.ev(self._prop(ctx, s, "D", "1e-9"))
            out = add(out, advection_diffusion(ctx, s, 1.0, vel, D, ctx.ev(self._prop(ctx, s, "R", 0)),
                                               stabilise=self.get("stabilise")))
            z = ctx.ev(self._prop(ctx, s, "z", 0))
            if not (isinstance(z, float) and z == 0):
                if not ctx.has("V"):
                    raise ExprError(f"species '{s}' is charged, so the model needs an electric potential V here")
                mob = D * z * 96485.33212331001 / (8.31446261815324 * ctx.ev("T"))
                out = add(out, mob * ctx.val(s) * dot(ctx.grad("V"), ctx.tgrad(s)))
        return out

    def _targets(self, bc):
        s = bc.get("species")
        if s in (None, "", "all"):
            return list(self.species)
        if s not in self.species:
            raise ExprError(f"no species '{s}' (there is {', '.join(self.species)})")
        return [s]

    def dirichlet(self, bc, boundary):
        return {s: self.bc_get(bc, "c") for s in self._targets(bc)} if bc["type"] == "concentration" else {}

    def boundary_residual(self, ctx, bc):
        out, kind = 0.0, bc["type"]
        for s in self._targets(bc):
            v = ctx.test(s)
            if kind == "flux":
                out = add(out, mul(-1.0, mul(ctx.ev(self.bc_get(bc, "N")), v)))
            elif kind == "transfer":
                out = add(out, ctx.ev(self.bc_get(bc, "k")) * (ctx.val(s) - ctx.ev(self.bc_get(bc, "c_ext"))) * v)
            elif kind == "inflow":
                vel = resolve_velocity(self, ctx)
                if vel is None:
                    raise ExprError("an inflow condition needs a velocity")
                un = mul(-1.0, dot(vel, ctx.n))
                out = add(out, mul(-1.0, un * (ctx.ev(self.bc_get(bc, "c_in")) - ctx.val(s)) * v))
        return out

    def derived(self):
        out = {}
        for s in self.species:
            for i, a in enumerate(self.model.axes):
                out[f"N{a}_{s}"] = (f"Diffusive flux of {s}, {a} (mol/(m2 s))",
                                    lambda ctx, s=s, i=i: -1.0 * ctx.ev(self._prop(ctx, s, "D", "1e-9")) * ctx.grad(s)[i])
        return out
