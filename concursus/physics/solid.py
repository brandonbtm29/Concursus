"""Solids in balance: elastic with small or large displacements, nearly incompressible, and viscoelastic.

Two things go beyond plain elasticity. Near Poisson's ratio 0.5 the mean stress can no longer be read off
the displacement, so it becomes a field of its own. And a viscoelastic material remembers: its shear
stiffness is a sum of springs that let go one after the other (generalized Maxwell solid, Prony series),

    s = 2 G0 (e - g1 q1 - g2 q2 - ...),     dq_k/dt = (e - q_k) / (tau_k aT)

with s and e the stress and strain without their mean, g_k the share of the instantaneous stiffness that
is lost with the relaxation time tau_k, and aT the time-temperature shift. Within one time step the rate is
a0 q + h, so q_k at its end is a formula in e. It is put into the stress, which leaves the usual elastic
equations with a smaller stiffness and a known extra stress: many terms cost hardly more than one.
"""
from ..expr import ExprError
from .base import BC, FieldSpec, Param, Physics, add, ddot, dot, is_zero, mul

SHIFTS = ("none", "wlf", "arrhenius", "custom")
COLLAPSED = 0.5             # a volume ratio below this is reported: no solid is squeezed to half its volume
FROZEN = 60.0               # aT is kept between 10^-60 and 10^60; WLF has no end toward low temperatures


def deviator(e):
    m = mul(1.0 / 3.0, add(e[0][0], e[1][1], e[2][2]))
    return [[add(e[i][j], mul(-1.0, m)) if i == j else e[i][j] for j in range(3)] for i in range(3)]


def trace(e):
    return add(e[0][0], e[1][1], e[2][2])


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
        Param("incompressible", "Nearly incompressible", False, kind="flag",
              help="solves for the mean stress too; for nu near or at 0.5"),
        Param("relax_g", "Relaxation: shares", "", "", "viscoelastic: the part of the shear stiffness each term loses, "
              "for example 0.3, 0.5. E and nu are then those of a sudden load", kind="vector", optional=True),
        Param("relax_tau", "Relaxation: times", "", "s", "one relaxation time per share, at the reference temperature",
              kind="vector", optional=True),
        Param("shift", "Time-temperature shift", "none", "", "wlf: log10 aT = -C1 (T - Tr)/(C2 + T - Tr); arrhenius: "
              "ln aT = Ea/R (1/T - 1/Tr); custom: aT", kind="choice", choices=SHIFTS),
        Param("T_shift", "Shift: reference temperature Tr", "293.15", "K", "where the relaxation times apply", optional=True),
        Param("C1", "WLF: C1", "17.44", "", "this value goes with Tr at the glass transition", optional=True),
        Param("C2", "WLF: C2", "51.6", "K", "this value goes with Tr at the glass transition", optional=True,
              measure="difference"),
        Param("Ea", "Arrhenius: activation energy", "0", "J/mol", optional=True),
        Param("aT", "Custom: aT", "1", "", "multiplies every relaxation time, below 1 when hot", optional=True),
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
                   "cantilever_modes", "bar_3d", "flag_bending", "nafems_solids", "incompressible_tube", "creeping_tube",
                   "held_bar", "polymer_dma", "cooled_film", "large_stretch")

    def __init__(self, spec, model):
        super().__init__(spec, model)
        self.names = self.vector_names(("ux", "uy", "uz"), ("ur", "uz"))
        if self.get("large") and self.get("plane") == "stress" and model.dim == 2 and not model.axisymmetric:
            raise ExprError("large displacements in 2D are available for plane strain only")
        self.terms = {d: self._terms(d) for d in self.domains}
        # with the mean stress as a field of its own: always where the shear stiffness falls away
        self.mixed = [] if self.plane_stress else [d for d in self.domains if self.terms[d] or self._own(d, "incompressible")]
        self.saddle = bool(self.mixed)
        if self.get("large") and (self.mixed or any(self.terms.values())):
            raise ExprError("large displacements cannot be combined with relaxation or a nearly incompressible material yet")
        if self.mixed and self.field_order() < 2:
            raise ExprError("a nearly incompressible or viscoelastic solid needs order 2 or higher")

    def _own(self, domain, key):
        """A setting as it holds in one domain."""
        over = (self.spec.get("per_domain") or {}).get(domain) or {}
        return over[key] if key in over else self.get(key)

    def _terms(self, domain):
        """[(share, relaxation time), ...] of a domain, still as they were written."""
        g, tau = (v if isinstance(v, (list, tuple)) else [] if v in (None, "") else [v]
                  for v in (self._own(domain, k) for k in ("relax_g", "relax_tau")))
        if len(g) != len(tau):
            raise ExprError(f"relax_g has {len(g)} values and relax_tau has {len(tau)}: every share needs its relaxation time")
        return list(zip(g, tau))

    @property
    def plane_stress(self):
        return self.model.dim == 1 or (self.model.dim == 2 and not self.model.axisymmetric
                                       and self.get("plane") == "stress")

    def fields(self):
        labels = dict(zip([n for n in self.names if n], self.model.axes))
        out = [FieldSpec(n, self.domains, self.field_order(), "displacement", self, f"Displacement, {labels[n]}", "m")
               for n in self.names if n]
        # one field per domain, since the mean stress jumps where two materials meet
        out += [FieldSpec(self._mean_name(d), [d], self.field_order() - 1, "mean stress", self,
                          "Mean stress" + (f" in {d}" if len(self.mixed) > 1 else ""), "Pa", algebraic=True) for d in self.mixed]
        for k in range(max((len(t) for t in self.terms.values()), default=0)):
            where = [d for d in self.domains if len(self.terms[d]) > k]
            out += [FieldSpec(self._memory_name(k, c), where, max(self.field_order() - 1, 1), "memory", self,
                              f"Relaxed strain of term {k + 1}", "", local=True, follows=True) for c in self._memory_parts()]
        return out

    def _mean_name(self, domain):
        return "s_mean" if len(self.mixed) == 1 else f"s_mean_{domain}"

    def _memory_parts(self):
        """Components of a strain without mean that are stored: the last one on the diagonal follows from the others."""
        if self.model.dim == 1:
            return [(0, 0)]
        return [(0, 0), (1, 1), (0, 1)] + ([(0, 2), (1, 2)] if self.model.dim == 3 else [])

    @staticmethod
    def _memory_name(k, part):
        return f"relaxed_{k + 1}_{part[0] + 1}{part[1] + 1}"

    def _free_strain(self, ctx):
        a = self.ev(ctx, "alpha")
        th = 0.0 if is_zero(a) else a * (ctx.ev("T") - self.ev(ctx, "T_strain_ref"))
        return add(th, self.ev(ctx, "swelling"))

    # ---- viscoelastic and nearly incompressible materials
    def shift(self, ctx):
        """aT, the factor on every relaxation time at the temperature here."""
        kind = self.get("shift", ctx)
        if kind == "none":
            return 1.0
        if kind == "custom":
            return self.ev(ctx, "aT")
        M, T, Tr = ctx.M, ctx.ev("T"), self.ev(ctx, "T_shift")
        if kind == "arrhenius":
            power = self.ev(ctx, "Ea") / ctx.ev("R_gas") * (1.0 / T - 1.0 / Tr)
        elif kind == "wlf":
            C1, C2 = self.ev(ctx, "C1"), self.ev(ctx, "C2")
            # below Tr - C2 the formula has no meaning: the material is frozen long before that
            power = -2.302585092994046 * C1 * (T - Tr) / M.call("max", C2 + T - Tr, 1e-3 * C2)
        else:
            raise ExprError(f"unknown shift '{kind}' (use {', '.join(SHIFTS)})")
        most = 2.302585092994046 * FROZEN
        return M.call("exp", M.call("max", M.call("min", power, most), -most))

    def _times(self, ctx):
        """[(share, relaxation time at the temperature here), ...]"""
        terms = self.terms.get(ctx.domain) or []
        a = self.shift(ctx) if terms else 1.0
        return [(ctx.ev(g), mul(ctx.ev(tau), a)) for g, tau in terms]

    def _recall(self, ctx, k, time):
        """(A, B) with q_k = A e + B at the end of the time step, B a symmetric tensor without mean."""
        B, A = [[0.0] * 3 for _ in range(3)], 0.0
        for i, j in self._memory_parts():
            a0, h, still, old = ctx.past(self._memory_name(k, (i, j)))
            if isinstance(still, float) and still == 1.0:               # a stored state: the value is there
                A, B[i][j] = 0.0, old
            else:
                own = 1.0 / (1.0 + mul(time, a0)) if not is_zero(a0) else 1.0
                moves = 1.0 if is_zero(still) else 1.0 - still
                A = mul(moves, own)
                B[i][j] = add(mul(still, old), mul(-1.0, mul(A, mul(time, h))))
            B[j][i] = B[i][j]
        if self.model.dim == 1:
            B[1][1] = B[2][2] = mul(-0.5, B[0][0])
        else:
            B[2][2] = mul(-1.0, add(B[0][0], B[1][1]))
        return A, B

    def _viscous(self, ctx):
        """(e, s, softness): the strain and the stress, both without their mean, and 1/K. In plane stress and in
        a 1D bar the strain across follows from the condition that nothing pulls there."""
        E, nu = self.ev(ctx, "E"), self.ev(ctx, "nu")
        G, soft = E / (2.0 * (1.0 + nu)), 3.0 * (1.0 - 2.0 * nu) / E
        e, e0 = ctx.sym(ctx.grad_vec(self.names)), self._free_strain(ctx)
        e = [[add(e[i][j], mul(-1.0, e0)) if i == j else e[i][j] for j in range(3)] for i in range(3)]
        left, S = 1.0, [[0.0] * 3 for _ in range(3)]                    # s = 2 G (left e - S)
        for k, (g, time) in enumerate(self._times(ctx)):
            A, B = self._recall(ctx, k, time)
            left = add(left, mul(-1.0, mul(g, A)))
            S = [[add(S[i][j], mul(g, B[i][j])) for j in range(3)] for i in range(3)]
        if self.plane_stress:
            # K (trace) + 2 G (left e_zz' - S_zz) = 0, divided by K so that it also holds at nu = 0.5
            r = mul(2.0 * G * soft, left)
            if self.model.dim == 1:
                e[1][1] = e[2][2] = add(mul(2.0 * G * soft, S[2][2]), mul(r / 3.0 - 1.0, e[0][0])) / (2.0 + r / 3.0)
            else:
                e[2][2] = add(mul(2.0 * G * soft, S[2][2]), mul(r / 3.0 - 1.0, add(e[0][0], e[1][1]))) / (1.0 + 2.0 * r / 3.0)
        d = deviator(e)
        s = [[mul(2.0 * G, add(mul(left, d[i][j]), mul(-1.0, S[i][j]))) for j in range(3)] for i in range(3)]
        return e, s, soft

    def _special(self, ctx):
        """True where the stress is worked out by ``_viscous``."""
        return bool(self.terms.get(ctx.domain) or self._own(ctx.domain, "incompressible"))

    def follow(self, ctx):
        """The strain that has relaxed in each term, at the end of the time step."""
        out = {}
        if self.terms.get(ctx.domain):
            d = deviator(self._viscous(ctx)[0])
            for k, (_, time) in enumerate(self._times(ctx)):
                A, B = self._recall(ctx, k, time)
                out.update({self._memory_name(k, (i, j)): add(mul(A, d[i][j]), B[i][j]) for i, j in self._memory_parts()})
        return out

    def dissipation(self, ctx):
        """Work turned into heat, per volume and time: 2 G g (e - q) : dq/dt, summed over the terms."""
        if not self.terms.get(ctx.domain):
            return 0.0
        G = self.ev(ctx, "E") / (2.0 * (1.0 + self.ev(ctx, "nu")))
        d, out = deviator(self._viscous(ctx)[0]), 0.0
        for k, (g, time) in enumerate(self._times(ctx)):
            A, B = self._recall(ctx, k, time)
            gap = [[add(mul(1.0 - A, d[i][j]), mul(-1.0, B[i][j])) for j in range(3)] for i in range(3)]
            out = add(out, mul(2.0 * G * g / time, ddot(gap, gap)))
        return out

    # ---- stress
    def _deformation(self, ctx):
        """F, the deformation gradient, and J, the volume now over the volume before."""
        G = ctx.grad_vec(self.names)
        F = [[add(G[i][j], 1.0 if i == j else 0.0) for j in range(3)] for i in range(3)]
        J = add(*(mul(F[0][i], add(mul(F[1][(i + 1) % 3], F[2][(i + 2) % 3]), mul(-1.0, mul(F[1][(i + 2) % 3], F[2][(i + 1) % 3]))))
                  for i in range(3)))
        return F, J

    def _true_stress(self, ctx):
        """Cauchy stress: the force per area of the part as it is now, along the fixed axes."""
        s = self._stress(ctx)
        if not self.get("large"):
            return s
        F, J = self._deformation(ctx)
        P = [[add(*(mul(F[i][k], s[k][j]) for k in range(3))) for j in range(3)] for i in range(3)]
        return [[add(*(mul(P[i][k], F[j][k]) for k in range(3))) / J for j in range(3)] for i in range(3)]

    def _stress(self, ctx):
        """Cauchy stress (small strain) or second Piola-Kirchhoff stress (large)."""
        if self._special(ctx):
            _, s, _ = self._viscous(ctx)
            mean = mul(-1.0, s[2][2]) if self.plane_stress else ctx.val(self._mean_name(ctx.domain))
            s = [[add(s[i][j], mean) if i == j else s[i][j] for j in range(3)] for i in range(3)]
            if self.plane_stress:
                s[2][2] = 0.0
                if self.model.dim == 1:
                    s[1][1] = 0.0
            return s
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
        if ctx.domain in self.mixed:                    # the volume follows the mean stress: trace(e) = p / K
            e, _, soft = self._viscous(ctx)
            p = self._mean_name(ctx.domain)
            return [out, mul(add(trace(e), mul(-1.0, mul(soft, ctx.val(p)))), ctx.test(p))]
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
        return self._check_material()

    def _check_material(self):
        """Doubts about constants that are plain numbers."""
        out = []

        def number(v):
            try:
                return self.model.number(v)
            except (ExprError, TypeError, ValueError):
                return None                             # it changes in space or time
        for d in self.domains:
            g, tau = ([number(v) for v in col] for col in zip(*self.terms[d])) if self.terms[d] else ([], [])
            if any(v is not None and v < 0 for v in g) or (None not in g and sum(g) > 1 + 1e-9):
                out.append(f"Solid mechanics: the shares in relax_g are parts of one stiffness, so each has to be positive and "
                           f"their sum at most 1. In {d} that is not so, and the answer has no meaning.")
            if any(v is not None and v <= 0 for v in tau):
                out.append(f"Solid mechanics: every relaxation time has to be above zero, and in {d} one is not.")
            nu = self._own(d, "nu")
            if isinstance(nu, str) and nu.strip() == "mat.nu":
                nu = self.model.materials.get(d, {}).get("nu")
            nu = number(nu)
            if nu is not None and nu > 0.48 and d not in self.mixed and not self.plane_stress and not self.get("large"):
                out.append(f"Solid mechanics: with Poisson's ratio {nu:g} in {d} the displacement comes out right and the "
                           "stress can be far off. Set incompressible: true, which solves for the mean stress as well.")
        study = self.model.spec.get("study") or {}
        kinds = [s.get("type", "stationary") for s in (study.get("steps") or [study]) if isinstance(s, dict)]
        if any(self.terms.values()) and "transient" not in kinds:
            out.append("Solid mechanics: relaxation needs a time-dependent study. A steady one gives the state after a very "
                       "long time, when all of it is over.")
        return out

    def doubts(self, extreme):
        """Signs in a finished answer that the material law was pushed beyond what it is meant for. ``extreme(expr,
        domains)`` gives the smallest value found."""
        if not self.get("large"):
            return []
        low = extreme("volume_ratio", self.domains)
        if low <= 0.01:
            return ["Part of the solid has collapsed or turned inside out, so this answer is not real. The material law of "
                    "large: true is for parts that bend far and stretch little. Use a smaller load."]
        if low < COLLAPSED:
            return [f"Part of the solid is squeezed to {100 * low:.2g} % of its volume, which no real solid does. The material "
                    "law of large: true is for parts that bend far and stretch little, so do not use the numbers there."]
        return []

    def derived(self):
        out = {}
        ax = ("r", "z", "t") if self.model.axisymmetric else ("x", "y", "z")
        for i in range(3):
            for j in range(i, 3):
                if self.model.dim < 3 and i != j and j == 2:
                    continue
                out[f"s{ax[i]}{ax[j]}"] = (f"Stress {ax[i]}{ax[j]} (Pa)", lambda ctx, i=i, j=j: self._true_stress(ctx)[i][j])
                out[f"e{ax[i]}{ax[j]}"] = (f"Strain {ax[i]}{ax[j]}",
                                           lambda ctx, i=i, j=j: ctx.sym(ctx.grad_vec(self.names))[i][j])

        def mises(ctx):
            s = self._true_stress(ctx)
            a, b, c = add(s[0][0], mul(-1., s[1][1])), add(s[1][1], mul(-1., s[2][2])), add(s[2][2], mul(-1., s[0][0]))
            sh = add(*(mul(s[i][j], s[i][j]) for i, j in ((0, 1), (1, 2), (0, 2))))
            return ctx.M.call("sqrt", add(mul(0.5, add(mul(a, a), mul(b, b), mul(c, c))), mul(3.0, sh)) + 1e-30)

        def size(ctx):
            u = ctx.vec(self.names)
            return ctx.M.call("sqrt", dot(u, u) + 1e-60)

        out["mises"] = ("Von Mises stress (Pa)", mises)
        out["disp"] = ("Displacement magnitude (m)", size)
        if self.get("large"):
            out["volume_ratio"] = ("Volume now over volume before", lambda ctx: self._deformation(ctx)[1])
        if any(self.terms.values()):
            out["aT_shift"] = ("Time-temperature shift factor", self.shift)
            out["Q_visc"] = ("Heat made by relaxation (W/m3)", self.dissipation)
        return out
