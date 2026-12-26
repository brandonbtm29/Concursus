from ..expr import ExprError
from .base import BC, FieldSpec, Param, Physics, add, ddot, dot, is_zero, mul


class Solid(Physics):
    type = "solid"
    label = "Solid mechanics"
    equation = "div(sigma) + F = 0,  sigma = C : (strain - alpha (T - T0) I)"
    params = [
        Param("E", "Young's modulus", "mat.E", "Pa"),
        Param("nu", "Poisson's ratio", "mat.nu", ""),
        Param("rho", "Density (vibration only)", "mat.rho", "kg/m3"),
        Param("alpha", "Thermal expansion", "0", "1/K", "use mat.alpha to switch thermal strain on"),
        Param("T_strain_ref", "Stress-free temperature", "293.15", "K"),
        Param("swelling", "Extra isotropic strain", "0", "", "e.g. swelling or cure shrinkage"),
        Param("force", "Body force", ["0", "0", "0"], "N/m3", kind="vector"),
        Param("plane", "2D assumption", "strain", kind="choice", choices=("strain", "stress")),
        Param("large", "Large displacements", False, kind="flag",
              help="total Lagrangian, St. Venant-Kirchhoff material"),
    ]
    bcs = [
        BC("fixed", "Fixed"),
        BC("displacement", "Prescribed displacement",
           [Param("u", "Components (blank is free)", ["0", "", ""], "m", kind="vector")]),
        BC("roller", "Roller or symmetry", help="no displacement along the normal"),
        BC("pressure", "Pressure", [Param("p", "Pressure pushing on the surface", "0", "Pa")]),
        BC("traction", "Force per area", [Param("f", "Components", ["0", "0", "0"], "Pa", kind="vector")]),
        BC("spring", "Elastic foundation", [Param("k", "Stiffness per area", "1e6", "N/m3")]),
        BC("free", "Free"),
    ]
    verified_by = ("lame_cylinder", "kirsch", "cantilever", "bimetal", "thermal_cylinder", "large_cantilever",
                   "cantilever_modes", "bar_3d", "flag_bending", "nafems_solids")

    def __init__(self, spec, model):
        super().__init__(spec, model)
        self.names = self.vector_names(("ux", "uy", "uz"), ("ur", "uz"))
        if self.get("large") and self.get("plane") == "stress" and model.dim == 2 and not model.axisymmetric:
            raise ExprError("large displacements in 2D are available for plane strain only")

    @property
    def plane_stress(self):
        return self.model.dim == 1 or (self.model.dim == 2 and not self.model.axisymmetric
                                       and self.get("plane") == "stress")

    def fields(self):
        labels = dict(zip([n for n in self.names if n], self.model.axes))
        return [FieldSpec(n, self.domains, self.field_order(), "displacement", self, f"Displacement, {labels[n]}", "m")
                for n in self.names if n]

    def _free_strain(self, ctx):
        a = self.ev(ctx, "alpha")
        th = 0.0 if is_zero(a) else a * (ctx.ev("T") - self.ev(ctx, "T_strain_ref"))
        return add(th, self.ev(ctx, "swelling"))

    def _stress(self, ctx):
        """Cauchy stress (small strain) or second Piola-Kirchhoff stress (large)."""
        E, nu = self.ev(ctx, "E"), self.ev(ctx, "nu")
        G = ctx.grad_vec(self.names)
        e = ctx.sym(G)
        if self.get("large"):
            e = [[add(e[i][j], mul(0.5, add(*(mul(G[k][i], G[k][j]) for k in range(3))))) for j in range(3)]
                 for i in range(3)]
        e0 = self._free_strain(ctx)
        e = [[add(e[i][j], mul(-1.0, e0)) if i == j else e[i][j] for j in range(3)] for i in range(3)]
        mu = E / (2.0 * (1.0 + nu))
        if self.model.dim == 1:                         # uniaxial stress
            s = [[0.0] * 3 for _ in range(3)]
            s[0][0] = E * e[0][0]
            return s
        lam = E * nu / ((1.0 + nu) * (1.0 - 2.0 * nu))
        if self.plane_stress:                           # sigma_zz = 0 fixes the elastic strain e_zz
            e[2][2] = -1.0 * nu / (1.0 - nu) * (e[0][0] + e[1][1])
        tr = add(e[0][0], e[1][1], e[2][2])
        s = [[add(mul(lam, tr) if i == j else 0.0, mul(2.0 * mu, e[i][j])) for j in range(3)] for i in range(3)]
        if self.plane_stress:
            s[2][2] = 0.0
        return s

    def residual(self, ctx):
        s, Gv = self._stress(ctx), ctx.grad_vec(self.names, test=True)
        if self.get("large"):
            G = ctx.grad_vec(self.names)
            F = [[add(G[i][j], 1.0 if i == j else 0.0) for j in range(3)] for i in range(3)]
            s = [[add(*(mul(F[i][k], s[k][j]) for k in range(3))) for j in range(3)] for i in range(3)]
        v = [ctx.test(n) if n else 0.0 for n in self.names]
        out = add(ddot(s, Gv), mul(-1.0, dot(ctx.ev_vec(self.get("force", ctx)), v)))
        acc = [ctx.dtt(n) if n else 0.0 for n in self.names]
        if any(not is_zero(a) for a in acc):
            out = add(out, self.ev(ctx, "rho") * dot(acc, v))
        return out

    def dirichlet(self, bc, boundary):
        real, kind = [n for n in self.names if n], bc["type"]
        if kind == "fixed":
            return {n: 0.0 for n in real}
        if kind == "displacement":
            u = self.bc_get(bc, "u")
            u = list(u) if isinstance(u, (list, tuple)) else [u]
            return {n: u[i] for i, n in enumerate(real) if i < len(u) and u[i] not in (None, "")}
        if kind == "roller":
            i = self.model.flat_axis(boundary)
            if i is None:
                raise ExprError(f"a roller needs a flat boundary along an axis; '{boundary}' is not")
            return {real[i]: 0.0}
        return {}

    def boundary_residual(self, ctx, bc):
        v, kind = [ctx.test(n) if n else 0.0 for n in self.names], bc["type"]
        if kind == "pressure":
            return ctx.ev(self.bc_get(bc, "p")) * dot(ctx.n, v)
        if kind == "traction":
            return mul(-1.0, dot(ctx.ev_vec(self.bc_get(bc, "f")), v))
        if kind == "spring":
            return ctx.ev(self.bc_get(bc, "k")) * dot(ctx.vec(self.names), v)
        return 0.0

    def auto_conditions(self):
        return [("axis", self.names[0], 0.0)] if self.model.axisymmetric else []

    def check(self):
        held = {"fixed", "displacement", "roller", "spring"}
        if not any(b["type"] in held for items in self.conditions.values() for b in items):
            return ["Solid mechanics: nothing holds the part, so it can move freely and the solve will fail."]
        return []

    def derived(self):
        out = {}
        ax = ("r", "z", "t") if self.model.axisymmetric else ("x", "y", "z")
        for i in range(3):
            for j in range(i, 3):
                if self.model.dim < 3 and i != j and j == 2:
                    continue
                out[f"s{ax[i]}{ax[j]}"] = (f"Stress {ax[i]}{ax[j]} (Pa)", lambda ctx, i=i, j=j: self._stress(ctx)[i][j])
                out[f"e{ax[i]}{ax[j]}"] = (f"Strain {ax[i]}{ax[j]}",
                                           lambda ctx, i=i, j=j: ctx.sym(ctx.grad_vec(self.names))[i][j])

        def mises(ctx):
            s = self._stress(ctx)
            a, b, c = add(s[0][0], mul(-1., s[1][1])), add(s[1][1], mul(-1., s[2][2])), add(s[2][2], mul(-1., s[0][0]))
            sh = add(*(mul(s[i][j], s[i][j]) for i, j in ((0, 1), (1, 2), (0, 2))))
            return ctx.M.call("sqrt", add(mul(0.5, add(mul(a, a), mul(b, b), mul(c, c))), mul(3.0, sh)) + 1e-30)

        def size(ctx):
            u = ctx.vec(self.names)
            return ctx.M.call("sqrt", dot(u, u) + 1e-60)

        out["mises"] = ("Von Mises stress (Pa)", mises)
        out["disp"] = ("Displacement magnitude (m)", size)
        return out
