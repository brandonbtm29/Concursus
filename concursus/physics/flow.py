from ..expr import ExprError, names_in
from .base import BC, FieldSpec, Param, Physics, add, ddot, dot, is_zero, mul


def add_vec(a, b, f):
    return [add(a[i], mul(f, b[i])) for i in range(3)]


class Flow(Physics):
    type = "flow"
    label = "Laminar flow"
    equation = "rho (du/dt + u.grad u) = -grad p + div(mu grad u) - (mu/kappa) u + F,  div u = 0"
    params = [
        Param("rho", "Density", "mat.rho", "kg/m3"),
        Param("mu", "Viscosity", "mat.mu", "Pa s", "may depend on T or shear_rate"),
        Param("inertia", "Include inertia", True, kind="flag", help="off gives Stokes (creeping) flow"),
        Param("permeability", "Permeability", "", "m2", "set in porous regions (Brinkman); blank is open fluid",
              optional=True),
        Param("force", "Body force", ["0", "0", "0"], "N/m3",
              "buoyancy, y up: [0, rho0*g_const*beta*(T-T0)]", kind="vector"),
        Param("stress", "Viscous stress form", "auto", kind="choice", choices=("auto", "laplace", "full"),
              help="full is needed when viscosity varies; auto picks it then"),
    ]
    bcs = [
        BC("wall", "Wall (no slip)"),
        BC("velocity", "Velocity", [Param("u", "Velocity components", ["0", "0", "0"], "m/s", kind="vector")]),
        BC("inlet", "Developed inlet", [Param("U_mean", "Mean velocity in", "0.01", "m/s")],
           "parabolic profile on a straight 2D, axisymmetric or round 3D inlet"),
        BC("pressure", "Pressure (inlet or outlet)",
           [Param("p", "Pressure", "0", "Pa"),
            Param("normal_flow", "Flow leaves at a right angle", True, kind="flag",
                  help="recommended; switch off for a free outflow behind an obstacle"),
                              Param("stabilise_inflow", "Stabilise where fluid enters", False, kind="flag",
                                    help="for time-dependent runs at high Reynolds number; sets the total pressure where fluid enters")]),
        BC("slip", "Slip or symmetry", help="no flow through, no shear"),
    ]
    verified_by = ("poiseuille_plane", "poiseuille_pipe", "cylinder_benchmark", "brinkman_channel", "cavity",
                   "power_law_pipe", "duct_3d", "flow_startup", "flow_taylor_couette", "flow_hydrostatic",
                   "solved_flow_graetz_species", "conjugate_pipe", "lid_cavity", "flag_drag", "power_law_couette")

    def __init__(self, spec, model):
        super().__init__(spec, model)
        self.names = self.vector_names(("u", "v", "w"), ("u", "w"))

    def fields(self):
        o = max(2, self.field_order())
        labels = dict(zip([n for n in self.names if n], self.model.axes))
        return [FieldSpec(n, self.domains, o, "velocity", self, f"Velocity, {labels[n]}", "m/s")
                for n in self.names if n] + [FieldSpec("p", self.domains, o - 1, "p", self, "Pressure", "Pa")]

    def full_stress(self):
        s = self.get("stress")
        if s != "auto":
            return s == "full"
        return self._follows("mu")

    @property
    def buoyant(self):
        """True when the body force follows a field, such as a temperature: then the force and the flow
        drive each other."""
        return self._follows("force")

    def _follows(self, key):
        """Does this property use a field of the model, directly or through a parameter or a material?"""
        values = []
        for v in [self.get(key)] + [d.get(key, 0) for d in (self.spec.get("per_domain") or {}).values()]:
            values += v if isinstance(v, (list, tuple)) else [v]
        for m in values:
            todo, seen = set(names_in(m)), set()
            while todo:
                n = todo.pop()
                if n in seen:
                    continue
                seen.add(n)
                if n in self.model.fields_declared or n == "shear_rate":
                    return True
                if n.startswith("mat."):
                    for d in self.domains:
                        todo |= names_in(self.model.materials.get(d, {}).get(n[4:], 0))
                elif n in self.model.parameters:
                    todo |= names_in(self.model.parameters[n])
        return False

    def residual(self, ctx):
        N = self.names
        u, G = ctx.vec(N), ctx.grad_vec(N)
        v, Gv = [ctx.test(n) if n else 0.0 for n in N], ctx.grad_vec(N, test=True)
        rho, mu, p = self.ev(ctx, "rho"), self.ev(ctx, "mu"), ctx.val("p")
        # One entry per equation and per kind of term: the backend integrates each on its own, which is
        # several times faster in 3D than one sum in which everything could couple to everything.
        S = [[2.0 * mu * s if not is_zero(s) else 0.0 for s in row] for row in ctx.sym(G)] if self.full_stress() \
            else [[mul(mu, g) for g in row] for row in G]
        # The 1 keeps the quadrature the gradient terms had inside the full sum, which a varying viscosity
        # needs. The hoop terms of an axisymmetric flow have it already.
        out = [(add(dot(S[i], Gv[i]), mul(-1.0, mul(p, Gv[i][i]))), int(i < self.model.dim)) for i in range(3)]
        out.append(-1.0 * ctx.trace(G) * ctx.test("p"))
        # A corner element whose velocities are all fixed leaves its corner pressure undetermined (the matrix
        # is then singular on some 3D meshes). This term, nine orders below the others, lets such a pressure
        # follow its neighbours and changes nothing else.
        # It acts on grad p minus the body force, so that a fluid at rest under gravity stays at rest.
        F = ctx.ev_vec(self.get("force", ctx))
        if self.buoyant:
            F = [mul(ctx.push, f) for f in F]
        out.append(1e-9 * ctx.h * ctx.h / mu * dot(add_vec(ctx.grad("p"), F, -1.0), ctx.tgrad("p")))
        kappa = self.get("permeability", ctx)
        drag = mu / ctx.ev(kappa) if kappa not in ("", None) else 0.0
        for i, n in enumerate(N):
            if not n:
                continue
            acc = ctx.dt(n)
            if self.get("inertia"):
                acc = add(acc, mul(ctx.ease, dot(u, G[i])))
            out.append(mul(add(mul(rho, acc), mul(drag, u[i]), mul(-1.0, F[i])), v[i]))
        return out

    def dirichlet(self, bc, boundary):
        kind = bc["type"]
        real = [n for n in self.names if n]
        if kind == "wall":
            return {n: 0.0 for n in real}
        if kind == "velocity":
            vals = self.bc_get(bc, "u")
            vals = vals if isinstance(vals, (list, tuple)) else [vals]
            vals = list(vals) + ["0"] * 3
            return {n: (vals[i] if vals[i] not in (None, "") else 0.0) for i, n in enumerate(real)}
        if kind == "inlet":
            Um = self.bc_get(bc, "U_mean")
            shape = self.model.inlet_profile(boundary)
            return {n: (lambda ctx, i=i: mul(-1.0, mul(ctx.ev(Um) * shape(ctx), ctx.n[i])))
                    for i, n in enumerate(real)}
        i = self.model.flat_axis(boundary)
        if kind == "slip":
            if i is None:
                return {}
            return {real[i]: 0.0}
        if kind == "pressure" and i is not None and bc.get("normal_flow", True):
            return {n: 0.0 for j, n in enumerate(real) if j != i}
        return {}

    def boundary_residual(self, ctx, bc):
        v = [ctx.test(n) if n else 0.0 for n in self.names]
        if bc["type"] == "pressure":
            out = ctx.ev(self.bc_get(bc, "p", "0")) * dot(ctx.n, v)
            if bc.get("stabilise_inflow") and self.get("inertia"):
                # fluid entering through an open boundary brings kinetic energy with it, which can feed
                # on itself at high Reynolds numbers. This removes half of it (directional do-nothing
                # condition), which amounts to setting the total pressure where fluid enters.
                u = ctx.vec(self.names)
                un = dot(u, ctx.n)
                out = add(out, -0.5 * self.ev(ctx, "rho") * ctx.M.call("min", un, 0.0) * dot(u, v))
            return out
        if bc["type"] == "slip" and self.model.flat_axis(ctx.boundary) is None:
            u = ctx.vec(self.names)
            return 1e3 * self.ev(ctx, "mu") / ctx.h * dot(u, ctx.n) * dot(v, ctx.n)
        return 0.0

    def auto_conditions(self):
        out = [("axis", self.names[0], 0.0)] if self.model.axisymmetric else []
        return out

    def needs_pressure_pin(self):
        """With no opening the pressure is only known up to a constant."""
        for items in self.conditions.values():
            if any(b["type"] == "pressure" for b in items):
                return False
        outer = set(self.model.outer_boundaries(self.domains)) - {"axis"}
        return outer <= set(self.conditions)

    def check(self):
        out = []
        free = [b for b in self.model.outer_boundaries(self.domains) if b not in self.conditions and b != "axis"]
        if free:
            out.append(f"Laminar flow: no condition on {', '.join(free)}, so fluid can leave there at zero stress. "
                       "Set 'wall' if that is not intended.")
        return out

    def velocity(self, ctx):
        return ctx.vec(self.names)

    def derived(self):
        def speed(ctx):
            u = ctx.vec(self.names)
            return ctx.M.call("sqrt", dot(u, u) + 1e-60)

        def shear2(ctx):
            S = ctx.sym(ctx.grad_vec(self.names))
            return 2.0 * ddot(S, S)

        out = {
            "speed": ("Speed (m/s)", speed),
            "shear_rate": ("Shear rate (1/s)", lambda ctx: ctx.M.call("sqrt", shear2(ctx) + 1e-12)),
            "Q_viscous": ("Viscous heating (W/m3)", lambda ctx: self.ev(ctx, "mu") * shear2(ctx)),
        }
        if self.model.dim == 2 and not self.model.axisymmetric:
            out["vorticity"] = ("Vorticity (1/s)", lambda ctx: ctx.grad("v")[0] - ctx.grad("u")[1])
        return out


class Darcy(Physics):
    type = "darcy"
    label = "Porous flow (Darcy)"
    equation = "div(-(kappa/mu) (grad p - rho g)) = Qm,  velocity is superficial"
    params = [
        Param("permeability", "Permeability", "1e-12", "m2"),
        Param("mu", "Viscosity", "mat.mu", "Pa s"),
        Param("rho_g", "Weight per volume", ["0", "0", "0"], "N/m3", "e.g. [0, -rho*g_const]", kind="vector"),
        Param("Qm", "Volume source", "0", "1/s"),
    ]
    bcs = [
        BC("pressure", "Pressure", [Param("p", "Pressure", "0", "Pa")]),
        BC("inflow", "Inflow velocity", [Param("U", "Superficial velocity in", "0", "m/s")]),
        BC("no_flow", "No flow"),
    ]
    verified_by = ("darcy_radial", "darcy_gravity_and_sources", "darcy_drives_species")

    def fields(self):
        return [FieldSpec("pd", self.domains, self.field_order(), "pd", self, "Pore pressure", "Pa")]

    def _u(self, ctx):
        k = self.ev(ctx, "permeability") / self.ev(ctx, "mu")
        g, b = ctx.grad("pd"), ctx.ev_vec(self.get("rho_g", ctx))
        return [mul(mul(-1.0, k), add(g[i], mul(-1.0, b[i]))) for i in range(3)]

    def residual(self, ctx):
        return add(mul(-1.0, dot(self._u(ctx), ctx.tgrad("pd"))), mul(-1.0, mul(self.ev(ctx, "Qm"), ctx.test("pd"))))

    def dirichlet(self, bc, boundary):
        return {"pd": self.bc_get(bc, "p")} if bc["type"] == "pressure" else {}

    def boundary_residual(self, ctx, bc):
        if bc["type"] == "inflow":
            return mul(-1.0, mul(ctx.ev(self.bc_get(bc, "U")), ctx.test("pd")))
        return 0.0

    def velocity(self, ctx):
        return self._u(ctx)

    def derived(self):
        return {f"ud_{a}": (f"Superficial velocity, {a} (m/s)", lambda ctx, i=i: self._u(ctx)[i])
                for i, a in enumerate(self.model.axes)}
