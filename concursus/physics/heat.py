from .base import BC, FieldSpec, Param, Physics, add, advection_diffusion, mul


class Heat(Physics):
    type = "heat"
    label = "Heat transfer"
    equation = "rho cp (dT/dt + u.grad T) = div(k grad T) + Q"
    params = [
        Param("k", "Thermal conductivity", "mat.k", "W/(m K)", "one value, or [k1, k2, k3] per axis"),
        Param("rho", "Density", "mat.rho", "kg/m3"),
        Param("cp", "Heat capacity", "mat.cp", "J/(kg K)"),
        Param("Q", "Heat source", "0", "W/m3", "e.g. Q_joule, Q_viscous, or -dH*rate"),
        Param("velocity", "Velocity", "auto", "m/s", "auto uses solved flow; none; or [u, v, w]", kind="vector"),
        Param("stabilise", "Stabilise convection", True, kind="flag"),
    ]
    bcs = [
        BC("temperature", "Temperature", [Param("T", "Temperature", "293.15", "K")]),
        BC("flux", "Heat flux in", [Param("q", "Inward heat flux", "0", "W/m2")]),
        BC("convection", "Convective cooling", [Param("h", "Heat transfer coefficient", "10", "W/(m2 K)"),
                                                 Param("T_ext", "External temperature", "293.15", "K")]),
        BC("radiation", "Radiation to surroundings", [Param("emissivity", "Emissivity", "0.9", ""),
                                                       Param("T_amb", "Ambient temperature", "293.15", "K")]),
        BC("insulated", "Insulated or outflow", help="no conducted heat; fluid may still carry heat out"),
    ]
    verified_by = ("wall_composite", "cylinder_conduction", "erfc_heating", "graetz_isothermal", "graetz_flux",
                   "kohlrausch", "cavity", "slab_radiation", "mms_heat", "nafems_heat")

    def fields(self):
        return [FieldSpec("T", self.domains, self.field_order(), "T", self, "Temperature", "K")]

    def _vel(self, ctx):
        return resolve_velocity(self, ctx)

    def _k(self, ctx):
        k = self.get("k", ctx)
        return ctx.ev_vec(k) if isinstance(k, (list, tuple)) else ctx.ev(k)

    def residual(self, ctx):
        vel = self._vel(ctx)
        moving = vel is not None or not isinstance(ctx.dt("T"), float)
        cap = self.ev(ctx, "rho") * self.ev(ctx, "cp") if moving else 0.0
        return advection_diffusion(ctx, "T", cap, vel, self._k(ctx), self.ev(ctx, "Q"),
                                   stabilise=self.get("stabilise"), weak_source=add(*(
                                       p.drive_source(ctx, "T") for p in self.model.physics
                                       if vel is not None and "T" in p.drives() and ctx.domain in p.domains)))

    def dirichlet(self, bc, boundary):
        return {"T": self.bc_get(bc, "T")} if bc["type"] == "temperature" else {}

    def boundary_residual(self, ctx, bc):
        v, kind = ctx.test("T"), bc["type"]
        if kind == "flux":
            return mul(-1.0, mul(ctx.ev(self.bc_get(bc, "q")), v))
        if kind == "convection":
            return ctx.ev(self.bc_get(bc, "h")) * (ctx.val("T") - ctx.ev(self.bc_get(bc, "T_ext"))) * v
        if kind == "radiation":
            e, Ta, T = ctx.ev(self.bc_get(bc, "emissivity")), ctx.ev(self.bc_get(bc, "T_amb")), ctx.val("T")
            return 5.670374419e-8 * e * (T * T * T * T - Ta * Ta * Ta * Ta) * v
        return 0.0

    def initial(self):
        return {"T": self.model.T_ref, **super().initial()}

    def derived(self):
        out = {}
        for i, a in enumerate(self.model.axes):
            def f(ctx, i=i):
                k = self._k(ctx)
                return -1.0 * (k[i] if isinstance(k, list) else k) * ctx.grad("T")[i]
            out[f"q{a}"] = (f"Conducted heat flux, {a} (W/m2)", f)
        return out


def resolve_velocity(ph, ctx):
    """The 'velocity' setting: auto, none, or a list of expressions."""
    v = ph.get("velocity", ctx)
    if isinstance(v, str):
        if v.strip().lower() == "none":
            return None
        if v.strip().lower() == "auto":
            return ctx.velocity()
        v = [v]
    return ctx.ev_vec(v)
