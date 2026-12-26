from .base import BC, FieldSpec, Param, Physics, add, dot, mul


class _Potential(Physics):
    """-div(coef grad V) = source, shared by electric currents and electrostatics."""

    def fields(self):
        return [FieldSpec("V", self.domains, self.field_order(), "V", self, "Electric potential", "V")]

    def residual(self, ctx):
        return add(self._coef(ctx) * dot(ctx.grad("V"), ctx.tgrad("V")),
                   mul(-1.0, mul(self._source(ctx), ctx.test("V"))))

    def leads(self):
        return True

    def dirichlet(self, bc, boundary):
        return {"potential": lambda: {"V": self.bc_get(bc, "V")}, "ground": lambda: {"V": 0.0}}.get(
            bc["type"], dict)()

    def _common(self):
        return {f"E{a}": (f"Electric field, {a} (V/m)", lambda ctx, i=i: -1.0 * ctx.grad("V")[i])
                for i, a in enumerate(self.model.axes)}


class Currents(_Potential):
    type = "currents"
    label = "Electric currents"
    equation = "div(sigma grad V) = 0"
    params = [Param("sigma", "Electrical conductivity", "mat.sigma", "S/m", "may depend on T"),
              Param("Qi", "Current source", "0", "A/m3")]
    bcs = [BC("potential", "Voltage", [Param("V", "Potential", "1", "V")]), BC("ground", "Ground"),
           BC("current", "Current density in", [Param("J", "Inward current density", "0", "A/m2",
                                                       "may depend on V, e.g. an electrode reaction")]),
           BC("insulated", "Insulated")]
    verified_by = ("kohlrausch", "currents_bc_and_2d")

    def _coef(self, ctx):
        return self.ev(ctx, "sigma")

    def _source(self, ctx):
        return self.ev(ctx, "Qi")

    def boundary_residual(self, ctx, bc):
        return mul(-1.0, mul(ctx.ev(self.bc_get(bc, "J")), ctx.test("V"))) if bc["type"] == "current" else 0.0

    def derived(self):
        out = self._common()
        for i, a in enumerate(self.model.axes):
            out[f"J{a}"] = (f"Current density, {a} (A/m2)", lambda ctx, i=i: -1.0 * self._coef(ctx) * ctx.grad("V")[i])
        out["Q_joule"] = ("Joule heating (W/m3)", lambda ctx: self._coef(ctx) * dot(ctx.grad("V"), ctx.grad("V")))
        return out


class Electrostatics(_Potential):
    type = "electrostatics"
    label = "Electrostatics"
    equation = "-div(eps0 eps_r grad V) = rho_e"
    params = [Param("eps_r", "Relative permittivity", "mat.eps_r", ""),
              Param("rho_e", "Charge density", "0", "C/m3", "with ions: F_const*(z1*c1 + z2*c2)"),
              Param("frequency", "Frequency", "", "Hz", "set this when the voltage alternates, to get the heating "
                    "Q_dielectric of a lossy material (radio-frequency heating)", optional=True),
              Param("loss", "Loss factor eps''", "mat.eps_loss", "", "relative; eps_r times the loss tangent. May "
                    "depend on T. Used with a frequency"),
              Param("voltage", "Voltages are given as", "peak", "", "peak value or root mean square", kind="choice",
                    choices=("peak", "rms"))]
    bcs = [BC("potential", "Voltage", [Param("V", "Potential", "1", "V")]), BC("ground", "Ground"),
           BC("charge", "Surface charge", [Param("s", "Surface charge density", "0", "C/m2")]),
           BC("no_charge", "No charge")]
    verified_by = ("coax_capacitance", "double_layer", "es_layers_and_charge", "rf_heating", "square_coax")

    def _coef(self, ctx):
        return 8.8541878188e-12 * self.ev(ctx, "eps_r")

    def _source(self, ctx):
        return self.ev(ctx, "rho_e")

    def boundary_residual(self, ctx, bc):
        return mul(-1.0, mul(ctx.ev(self.bc_get(bc, "s")), ctx.test("V"))) if bc["type"] == "charge" else 0.0

    def derived(self):
        out = self._common()
        out["we"] = ("Electric energy density (J/m3)",
                     lambda ctx: 0.5 * self._coef(ctx) * dot(ctx.grad("V"), ctx.grad("V")))
        if self._alternating():
            out["Q_dielectric"] = ("Dielectric heating, averaged over a cycle (W/m3)", self._heating)
        return out

    def leads(self):
        return self._alternating()

    def _alternating(self):
        return self.spec.get("frequency") not in (None, "")

    def _heating(self, ctx):
        """omega eps0 eps'' E_rms^2. The field is solved from eps_r alone, so it is in phase everywhere."""
        half = 0.5 if self.get("voltage") == "peak" else 1.0
        return mul(half * 6.283185307179586 * 8.8541878188e-12,
                   self.ev(ctx, "frequency") * self.ev(ctx, "loss") * dot(ctx.grad("V"), ctx.grad("V")))

    def check(self):
        """Where the quasi-static, in-phase picture stops being good."""
        if not self._alternating():
            return []
        from ..expr import ExprError, numeric
        m, out = self.model, []

        def number(d, key):
            over = (self.spec.get("per_domain") or {}).get(d) or {}
            text = over[key] if key in over else self.get(key)
            if isinstance(text, str) and text.strip().startswith("mat."):
                text = m.materials.get(d, {}).get(text.strip()[4:])
            try:
                return float(numeric(text, m.table))
            except (ExprError, TypeError, ValueError, ZeroDivisionError, OverflowError):
                return None
        lossy = []
        for d in self.domains:
            f, er, ei = number(d, "frequency"), number(d, "eps_r"), number(d, "loss")
            if er and ei is not None and ei > 0.2 * er:
                lossy.append(d)
            if f and er and er > 0:
                wave = 299792458.0 / (f * er ** 0.5)
                if m.geometry.size > 0.1 * wave:
                    out.append(f"{self.label}: the model is {m.geometry.size:.3g} m across and the wavelength in '{d}' "
                               f"is {wave:.3g} m. Above about a tenth of it the voltage is no longer in step "
                               "everywhere, and this module does not know about waves. For flat layers use waves.")
                    break
        if lossy and len(self.domains) > 1:
            out.append(f"{self.label}: the loss factor in {', '.join(lossy)} is more than a fifth of eps_r. The voltage "
                       "is shared between materials by eps_r alone, which is off by about the square of that ratio.")
        return out


class Magnetic(Physics):
    type = "magnetic"
    label = "Magnetic fields (2D)"
    equation = "curl(1/mu curl A) + sigma dA/dt = J,  A and J perpendicular to the plane"
    params = [Param("mu_r", "Relative permeability", "mat.mu_r", "", "may depend on Bnorm for saturation"),
              Param("J", "Current density", "0", "A/m2", "out of plane, or around the axis"),
              Param("sigma", "Conductivity for eddy currents", "0", "S/m", "used in time-dependent studies")]
    bcs = [BC("insulation", "Magnetic insulation (A = 0)"),
           BC("potential", "Vector potential", [Param("A", "Vector potential", "0", "Wb/m")]),
           BC("surface_current", "Surface current", [Param("Js", "Surface current density", "0", "A/m")]),
           BC("natural", "Field crosses at a right angle")]
    verified_by = ("wire_field", "solenoid_field", "magnetic_material_and_eddy", "saturating_wire")

    def __init__(self, spec, model):
        super().__init__(spec, model)
        if model.dim != 2:
            from ..expr import ExprError
            raise ExprError("Magnetic fields are available in 2D and axisymmetric models only")

    def fields(self):
        return [FieldSpec("A", self.domains, self.field_order(), "A", self, "Magnetic vector potential", "Wb/m")]

    def _curl(self, ctx, test=False):
        """(B1, B2) of A or of the test function."""
        g = ctx.tgrad("A") if test else ctx.grad("A")
        if self.model.axisymmetric:
            a = ctx.test("A") if test else ctx.val("A")
            return [mul(-1.0, g[1]), g[0] + ctx.over_r(a, 0.0 if test else g[0])]
        return [g[1], mul(-1.0, g[0])]

    def residual(self, ctx):
        nu = 1.0 / (1.25663706127e-6 * self.ev(ctx, "mu_r"))
        B, Bv = self._curl(ctx), self._curl(ctx, True)
        out = add(nu * (B[0] * Bv[0] + B[1] * Bv[1]), mul(-1.0, mul(self.ev(ctx, "J"), ctx.test("A"))))
        rate = ctx.dt("A")
        if not isinstance(rate, float):
            out = add(out, mul(self.ev(ctx, "sigma"), rate * ctx.test("A")))
        return out

    def dirichlet(self, bc, boundary):
        return {"insulation": {"A": 0.0}, "potential": {"A": bc.get("A", 0.0)}}.get(bc["type"], {})

    def boundary_residual(self, ctx, bc):
        return mul(-1.0, mul(ctx.ev(self.bc_get(bc, "Js")), ctx.test("A"))) if bc["type"] == "surface_current" else 0.0

    def auto_conditions(self):
        return [("axis", "A", 0.0)] if self.model.axisymmetric else []

    def derived(self):
        a, b = self.model.axes

        def norm(ctx):
            B = self._curl(ctx)
            return ctx.M.call("sqrt", B[0] * B[0] + B[1] * B[1] + 1e-30)

        def energy(ctx):
            B = self._curl(ctx)
            return 0.5 / (1.25663706127e-6 * self.ev(ctx, "mu_r")) * (B[0] * B[0] + B[1] * B[1])

        return {f"B{a}": (f"Flux density, {a} (T)", lambda ctx: self._curl(ctx)[0]),
                f"B{b}": (f"Flux density, {b} (T)", lambda ctx: self._curl(ctx)[1]),
                "Bnorm": ("Flux density magnitude (T)", norm),
                "wm": ("Magnetic energy density, linear material (J/m3)", energy)}
