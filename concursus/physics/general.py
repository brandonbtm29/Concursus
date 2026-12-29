from .base import BC, FieldSpec, Param, Physics, add, advection_diffusion, mul


class PDE(Physics):
    type = "pde"
    label = "General equation"
    equation = "da df/dt + b.grad f = div(D grad f) + S"
    params = [Param("field", "Field name", "f", kind="text"), Param("D", "Diffusion coefficient", "1", measure="any"),
              Param("da", "Storage coefficient", "1", measure="any"), Param("S", "Source", "0", measure="any"),
              Param("b", "Convection", "none", kind="vector", measure="any")]
    bcs = [BC("value", "Value", [Param("f", "Value", "0", measure="any")]), BC("flux", "Flux in", [Param("g", "Inward flux", "0", measure="any")]),
           BC("none", "No flux")]
    verified_by = ("frank_kamenetskii", "pde_transient_convection")

    def __init__(self, spec, model):
        super().__init__(spec, model)
        self.f = str(self.get("field"))

    def fields(self):
        return [FieldSpec(self.f, self.domains, self.field_order(), self.f, self, self.f, unit=None)]

    def residual(self, ctx):
        b = self.get("b", ctx)
        vel = None if isinstance(b, str) and b.strip().lower() == "none" else ctx.ev_vec(b)
        rate = mul(self.ev(ctx, "da"), ctx.dt(self.f))
        return advection_diffusion(ctx, self.f, 1.0, vel, self.ev(ctx, "D"), self.ev(ctx, "S"), reaction_dt=rate)

    def dirichlet(self, bc, boundary):
        return {self.f: self.bc_get(bc, "f")} if bc["type"] == "value" else {}

    def boundary_residual(self, ctx, bc):
        return mul(-1.0, mul(ctx.ev(self.bc_get(bc, "g")), ctx.test(self.f))) if bc["type"] == "flux" else 0.0


class State(Physics):
    type = "state"
    label = "Local rate equation"
    equation = "ds/dt = rate at every point (cure, conversion, damage)"
    params = [Param("field", "Variable name", "alpha_c", kind="text"),
              Param("rate", "Rate", "0", "1/s", "e.g. (k1 + k2*alpha_c^0.5)*(1-alpha_c)^1.5", measure="any")]
    bcs = []
    verified_by = ("adiabatic_cure",)

    def __init__(self, spec, model):
        super().__init__(spec, model)
        self.f = str(self.get("field"))

    def fields(self):
        return [FieldSpec(self.f, self.domains, self.field_order(), self.f, self, self.f, unit=None)]

    def residual(self, ctx):
        return add(ctx.dt(self.f), mul(-1.0, self.ev(ctx, "rate"))) * ctx.test(self.f)

    def derived(self):
        return {f"rate_{self.f}": (f"Rate of {self.f}, per second", lambda ctx: self.ev(ctx, "rate"))}
