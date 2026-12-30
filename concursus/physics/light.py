"""Light as energy: a beam absorbed along its path (Beer-Lambert), and what it leaves behind as heat
or absorbed photons. No waves, no interference, no bending of rays.

The unknown is the optical depth tau, not the irradiance itself. Along a ray,

    dI/ds = -(mu_a + mu_s) I        becomes        d(tau)/ds = mu_a + mu_s,    I = (1 - R) I0 exp(-tau)

where I0 is what the beam would deliver at that point with nothing absorbed. Solving for tau has
three practical advantages over solving for I: where the absorption coefficient is uniform tau is
a straight line, which the elements hold exactly however strongly the material absorbs; I can never
turn negative; and a beam with a sharp edge or a mask needs no special care, because the edge lives
in I0 and tau stays smooth.

A shadow is carried the same way, by a second field that is 1 behind anything that blocks the beam
and 0 elsewhere. Domains of the model that the beam is not given are taken to be opaque.

Limits, stated plainly. Rays are straight. Light that leaves the beam's domains is gone: if it would
re-enter further on (across a notch or a gap) it does so at full strength, which is wrong, so mesh
such gaps and give them absorption 0. Where tau has a kink or a shadow has an edge the numbers
ripple over two to four elements. The heat source Q_light is exact at every point but is added up by
quadrature, so elements near the lit surface must be smaller than about 2/mu_a.

With ``heats: true`` the beam writes its heat into the temperature equation itself, as what the flow of
light S = I e loses between entering and leaving. Integrated by parts against a test function v,

    int Q v = int f S.grad v - surface int f S.n v,        f = the share of the lost light that becomes heat

so with v = 1 the total is the power entering minus the power leaving, whatever the mesh. On a mesh that
does not resolve the absorption depth the heat lands in the first element, which is the best it can hold.
"""
from __future__ import annotations

import re

from ..expr import CONSTANTS, ExprError, numeric
from .base import BC, FieldSpec, Param, Physics, add, dot, is_zero, mul

H_PLANCK, C_LIGHT, N_AVOGADRO = 6.62607015e-34, 299792458.0, 6.02214076e23
TAU_FLOOR = -0.09531017980432486    # -log(1.1): I never exceeds 1.1 times what enters, whatever the mesh


class Beam(Physics):
    type = "beam"
    label = "Light beam (absorption)"
    equation = "e.grad(tau) = mu_a + mu_s,  I = (1-R) I0 exp(-tau),  Q_light = mu_a I"
    params = [
        Param("I0", "Irradiance without absorption", "1000", "W/m2",
              "what the beam would deliver at each point if nothing absorbed it. A profile is written in the "
              "coordinates across the beam, e.g. 2*P/(pi*w0^2)*exp(-2*(x/w0)^2) for a Gaussian of power P and "
              "1/e^2 radius w0"),
        Param("direction", "Direction of travel", None, "", "[ex, ey, ez]; any length. May depend on position "
              "for light spreading from a point outside the model, as long as I0 spreads with it", kind="vector",
              measure="any"),
        Param("absorption", "Absorption coefficient", "mat.mu_a", "1/m",
              "base e: 1/(penetration depth). With a dye of molar absorptivity eps (base 10): log(10)*eps*c"),
        Param("scattering", "Scattering loss coefficient", "0", "1/m",
              "light scattered out of the beam is treated as lost: it weakens the beam but heats nothing"),
        Param("reflectance", "Fraction reflected on entry", "0", ""),
        Param("heat_fraction", "Fraction of absorbed light that becomes heat", "1", ""),
        Param("heats", "Heat the model directly", False, "", "puts the absorbed light into the heat equation so "
              "that no energy is lost on a coarse mesh. Leave Q_light out of the heat source then", kind="flag"),
        Param("wavelength", "Wavelength", "", "m", "needed for the photon quantities", optional=True),
        Param("beam", "Beam name", "", "", "set this when a model has more than one beam: the names then "
              "become tau_<name>, I_<name>, Q_light_<name>", kind="text", optional=True),
    ]
    bcs = [
        BC("open", "Open", help="where the beam points into the model it enters at full strength; elsewhere "
                                "it leaves freely. This is what every outside boundary does unless told otherwise"),
        BC("blocked", "Blocked (shadow)", help="no light enters through this boundary. This is what the surface "
                                               "of a domain the beam is not given does unless told otherwise"),
        BC("attenuated", "Enters already weakened", [Param("tau", "Optical depth on entry", "0", "",
                                                           "e.g. a filter in front: -log(transmittance)")]),
        BC("opaque", "Absorbs what arrives", [Param("absorptivity", "Fraction absorbed at the surface", "1", "",
                                                    "the rest is lost, it is not sent back")],
           help="light reaching this surface from inside the beam's domains turns into heat there, and no light "
                "enters through it. Needs heats: true"),
    ]
    verified_by = ("beam_slab", "beam_oblique", "beam_gaussian_axi", "beam_point_source", "beam_heating_steady",
                   "beam_heating_transient", "beam_gaussian_spot", "beam_self_heating", "beam_options", "beam_shadow",
                   "beam_direct_heating", "beam_opaque_surface", "beam_dose", "photobleach_front", "photobleach_background", "photocure_depth", "photocure_film_heat")
    conditions_carry_nothing = True     # for the balance: its boundary terms set tau, they move no power

    def __init__(self, spec, model):
        super().__init__(spec, model)
        tag = str(self.spec.get("beam") or "").strip()
        if tag and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", tag):
            raise ExprError(f"{self.label}: the beam name '{tag}' must be letters, digits and _ (it becomes "
                            "part of names such as I_<name>)")
        self.sfx = f"_{tag}" if tag else ""
        self.f = "tau" + self.sfx
        d = self.spec.get("direction")
        if d in (None, ""):
            raise ExprError(f"{self.label}: give the direction the light travels in, e.g. direction: [0, -1]")
        comps = list(d) if isinstance(d, (list, tuple)) else [d]
        table = {**model.table, **{a: 0.37 * model.geometry.size for a in model.axes}}
        if model.axisymmetric:
            table["r"] = 0.0
        nums = [self._plain(c, table) if c not in (None, "") else 0.0 for c in comps]
        if all(v is not None for v in nums) and not any(nums):
            raise ExprError(f"{self.label}: the direction is zero")
        if model.axisymmetric:
            if len(comps) > 2 and nums[2] != 0.0:
                raise ExprError(f"{self.label}: in an axisymmetric model the direction has two components, [er, ez]")
            if nums[0] not in (None, 0.0):
                raise ExprError(f"{self.label}: in an axisymmetric model light cannot cross the axis, so the "
                                "radial part of the direction must vanish at r = 0 (a beam along the axis is "
                                "[0, -1]; light from a point on the axis outside the model is [r, z - z0])")
        R = self._plain(self.spec.get("reflectance", 0), model.table)
        if R is not None and not 0.0 <= R < 1.0:
            raise ExprError(f"{self.label}: the reflectance is a fraction, 0 up to but not including 1")
        self.heats = str(self.spec.get("heats")).strip().lower() in ("true", "yes", "on", "1")
        if not self.heats and any(bc["type"] == "opaque" for items in self.conditions.values() for bc in items):
            raise ExprError(f"{self.label}: an opaque surface turns light into heat, which needs heats: true on the "
                            "beam (and Q_light taken out of the heat source)")
        blocked = any(bc["type"] in ("blocked", "opaque") for items in self.conditions.values() for bc in items)
        # a second transported field marks what lies in shadow; it is only carried when something casts one
        self.shade = "shade" + self.sfx if blocked or set(self.domains) != set(model.geometry.domains()) else None

    @staticmethod
    def _plain(text, table):
        """A setting as a number when it is one (parameters and dimensions allowed), else None."""
        try:
            return float(numeric(text, table))
        except (ExprError, TypeError, ValueError, ZeroDivisionError, OverflowError):
            return None

    def fields(self):
        out = [FieldSpec(self.f, self.domains, self.field_order(), self.f, self, "Optical depth", "",
                         algebraic=True)]
        if self.shade:
            out.append(FieldSpec(self.shade, self.domains, self.field_order(), self.shade, self,
                                 "Shadow (1 where the beam is blocked)", "", algebraic=True))
        return out

    def boundary_items(self):
        m = self.model
        mine = [b for b in m.outer_boundaries(self.domains) if b != "axis"]
        for b in self.conditions:
            if b not in mine and b != "axis":
                raise ExprError(f"{self.label}: '{b}' lies inside the beam's domains, where a condition has no "
                                "effect. Put a thin absorbing layer there, or give the two sides to two beams.")
        outside = set(m.outer_boundaries(m.geometry.domains()))
        out = {b: [{"type": "open" if b in outside else "blocked"}] for b in mine}
        out.update(self.conditions)
        if self.heats:
            share = self._shares()
            for b in m.geometry.boundaries():       # where the heated share changes, the parts integrated by
                if b in out or b == "axis":         # parts on the two sides do not cancel
                    continue
                pairs = {frozenset(e) for e in m._boundary_facts(b)["domains"] if len(set(e) & set(share)) == 2}
                if not pairs or all(len({share[d] for d in p}) == 1 for p in pairs):
                    continue
                if len(pairs) > 1:
                    raise ExprError(f"{self.label}: the boundary '{b}' separates more than two domains with "
                                    "different shares of heat. Give its parts different names, or use Q_light.")
                first = m.sides(b, self.domains)[0]
                other = next(d for d in next(iter(pairs)) if d != first)
                out[b] = [{"type": "share_step", "jump": share[first] - share[other]}]
        return out

    def _setting(self, d, key):
        """A setting in domain ``d`` as a number if it is constant there, else None."""
        over = (self.spec.get("per_domain") or {}).get(d) or {}
        text = over[key] if key in over else self.get(key)
        if isinstance(text, str) and re.fullmatch(r"\s*mat\.\w+\s*", text):
            text = self.model.materials.get(d, {}).get(text.strip()[4:])
        return self._plain(text, self.model.table)

    def _shares(self):
        """{domain: share of the light lost there that becomes heat}, for ``heats``."""
        if getattr(self, "_share", None) is None:
            m = self.model
            heat = [p for p in m.physics if any(f.name == "T" for f in p.fields())]
            covered = {d for p in heat for d in p.domains}
            missing = [d for d in self.domains if d not in covered]
            if missing:
                raise ExprError(f"{self.label}: heats: true needs heat transfer solved in every domain of the beam, "
                                f"and it is not in {', '.join(missing)}")
            for p in heat:
                texts = [p.spec.get("Q"), *((v or {}).get("Q") for v in (p.spec.get("per_domain") or {}).values())]
                if any(re.search(rf"\b(Q_light|P_abs){self.sfx}\b", str(q)) for q in texts):
                    raise ExprError(f"{self.label}: with heats: true the beam heats the model by itself, so take "
                                    f"Q_light{self.sfx} out of the heat source Q or it counts twice")
            for d, over in (self.spec.get("per_domain") or {}).items():
                if "I0" in (over or {}) or "reflectance" in (over or {}):
                    raise ExprError(f"{self.label}: heats: true needs the same I0 and reflectance in every domain, and "
                                    f"'{d}' has its own. Use Q_light in the heat source instead")
            share = {}
            for d in self.domains:
                f, ms = self._setting(d, "heat_fraction"), self._setting(d, "scattering")
                ma = 1.0 if ms == 0 else self._setting(d, "absorption")
                if f is None or ms is None or ma is None:
                    raise ExprError(f"{self.label}: heats: true needs a constant heat_fraction and, with scattering, "
                                    f"constant absorption and scattering in each domain, which '{d}' does not have. "
                                    "Use Q_light in the heat source instead")
                share[d] = f * ma / (ma + ms) if ma + ms > 0 else f
            self._share = share
        return self._share

    # ---- pieces
    def direction(self, ctx):
        e = ctx.ev_vec(self.get("direction", ctx))
        n2 = dot(e, e)
        if is_zero(n2):
            raise ExprError(f"{self.label}: the direction is zero")
        s = (n2 ** 0.5) if isinstance(n2, float) else ctx.M.call("sqrt", n2)
        return [x / s if not is_zero(x) else 0.0 for x in e]

    def _coef(self, ctx, key):
        """An absorption or scattering coefficient. It is kept from going negative: an expression such as
        mu0*(1 + b*(T - T0)) can dip below zero on the way to the solution, and exp(-tau) would then grow."""
        v = self.ev(ctx, key)
        if isinstance(v, float):
            if v < 0:
                raise ExprError(f"{self.label}: the {key} coefficient is negative")
            return v
        return ctx.M.call("max", v, 0.0)

    def extinction(self, ctx):
        return add(self._coef(ctx, "absorption"), self._coef(ctx, "scattering"))

    def irradiance(self, ctx):
        M = ctx.M
        # tau has a floor just below zero: next to a steep rise that the mesh does not follow it can
        # undershoot, and exp would amplify that without limit. The floor is not at zero itself, because
        # ordinary small errors of either sign around tau = 0 would then no longer cancel.
        out = (1.0 - self.ev(ctx, "reflectance")) * self.ev(ctx, "I0") * M.call("exp", -1.0 * M.call(
            "max", ctx.val(self.f), TAU_FLOOR))
        return out * M.call("step", 0.5 - ctx.val(self.shade)) if self.shade else out

    def absorbed(self, ctx):
        return mul(self._coef(ctx, "absorption"), self.irradiance(ctx))

    def lost(self, ctx):
        """Power leaving the beam per volume: absorbed plus scattered out."""
        return mul(self.extinction(ctx), self.irradiance(ctx))

    def _per_photon(self, ctx):
        return self.ev(ctx, "wavelength") / (H_PLANCK * C_LIGHT * N_AVOGADRO)

    # ---- heat put straight into the temperature equation
    def drives(self):
        return ("T",) if self.heats else ()

    def drive(self, ctx, name):
        return mul(-self._shares()[ctx.domain], mul(self.irradiance(ctx), dot(self.direction(ctx), ctx.tgrad(name))))

    def drive_boundary(self, ctx, bc, name):
        kind, M = bc["type"], ctx.M
        en, v = dot(self.direction(ctx), ctx.n), ctx.test(name)
        if kind == "share_step":
            return mul(bc["jump"], mul(en, self.irradiance(ctx) * v))
        share = self._shares()[ctx.domain]
        # what enters is taken from the condition, not from the solved tau, so the total is exact
        enters = 0.0
        if kind not in ("blocked", "opaque"):
            enters = (1.0 - self.ev(ctx, "reflectance")) * self.ev(ctx, "I0")
            if kind == "attenuated":
                enters = enters * M.call("exp", -1.0 * ctx.ev(self.bc_get(bc, "tau")))
        kept = share - (ctx.ev(self.bc_get(bc, "absorptivity", "1")) if kind == "opaque" else 0.0)
        out = mul(kept, M.call("max", en, 0.0) * self.irradiance(ctx))
        return mul(add(out, mul(-share, mul(M.call("max", mul(-1.0, en), 0.0), enters))), v)

    def drive_source(self, ctx, name):
        return mul(self._shares()[ctx.domain], self.lost(ctx))

    # ---- equations
    def residual(self, ctx):
        e, f = self.direction(ctx), self.f
        # streamline upwinding: the test function is shifted along the ray, which vanishes for the exact tau
        h = ctx.h / self.model.fields[f].order
        strong = add(dot(e, ctx.grad(f)), mul(-1.0, self.extinction(ctx)))
        out = strong * (ctx.test(f) + 0.5 * h * dot(e, ctx.tgrad(f)))
        if self.shade:
            s = self.shade
            out = add(out, dot(e, ctx.grad(s)) * (ctx.test(s) + 0.5 * h * dot(e, ctx.tgrad(s))))
        return out

    def boundary_residual(self, ctx, bc):
        kind = bc["type"]
        tau_in = ctx.ev(self.bc_get(bc, "tau")) if kind == "attenuated" else 0.0
        into = ctx.M.call("max", mul(-1.0, dot(self.direction(ctx), ctx.n)), 0.0)
        out = mul(into, add(ctx.val(self.f), mul(-1.0, tau_in)) * ctx.test(self.f))
        if self.shade:
            dark = 1.0 if kind in ("blocked", "opaque") else 0.0
            out = add(out, mul(into, (ctx.val(self.shade) - dark) * ctx.test(self.shade)))
        return out

    def initial(self):
        return {self.f: 0.0, **({self.shade: 0.0} if self.shade else {}), **super().initial()}

    def derived(self):
        s = self.sfx
        out = {
            f"I{s}": ("Irradiance (W/m2)", self.irradiance),
            f"Q_light{s}": ("Heat from absorbed light (W/m3)",
                            lambda ctx: mul(self.ev(ctx, "heat_fraction"), self.absorbed(ctx))),
            f"P_abs{s}": ("Absorbed light, all of it (W/m3)", self.absorbed),
            f"tau_cell{s}": ("Optical depth across one element (keep below about 2 where the light enters)",
                             lambda ctx: self.extinction(ctx) * ctx.h),
        }
        if self.spec.get("wavelength") not in (None, ""):
            out[f"photons{s}"] = ("Absorbed photons, by everything that absorbs (mol/(m3 s))",
                                  lambda ctx: mul(self._per_photon(ctx), self.absorbed(ctx)))
            out[f"photon_flux{s}"] = ("Photon flux (mol/(m2 s)); times a napierian molar absorptivity and a "
                                      "concentration it is the photons one species absorbs",
                                      lambda ctx: mul(self._per_photon(ctx), self.irradiance(ctx)))
        return out

    def check(self):
        m, out = self.model, []
        for name in self.derived():
            if name in m.parameters or name in m.geometry.params or name in CONSTANTS or name in m.fields:
                out.append(f"{self.label}: the name '{name}' is also a parameter or a solved field, which hides "
                           f"the beam's own '{name}' in expressions. Rename it or give the beam a name.")
        try:
            out += self._resolution()
        except Exception:               # a warning must never stop a solve
            pass
        return out

    def _resolution(self):
        """Warn where even the smallest element is deeper than the light gets."""
        import ngsolve as ng
        m, out = self.model, []
        ir = ng.IntegrationRule([{1: (0.5,), 2: (1 / 3, 1 / 3), 3: (0.25, 0.25, 0.25)}[m.dim]], [1.0])
        for d in self.domains:
            parts = [self._setting(d, key) for key in ("absorption", "scattering")]
            mu = None if None in parts else sum(parts)
            if not mu:
                continue
            h = float(ng.specialcf.mesh_size(m.mesh.MapToAllElements(ir, m.mesh.Materials(d))).min()) * m.geometry.unit
            if mu * h > 3.0:
                if self.heats:
                    out.append(f"{self.label}: in '{d}' the light is absorbed within about {1 / mu:.3g} m but the "
                               f"smallest element there is {h:.3g} m. The heat is all counted, but it is spread over "
                               "the first element instead of its true depth.")
                    continue
                out.append(f"{self.label}: in '{d}' the light is absorbed within about {1 / mu:.3g} m but the "
                           f"smallest element there is {h:.3g} m, so the heat it leaves is under-counted (the "
                           f"balance of T will show a gap). Make the elements where the light enters smaller than "
                           f"{2 / mu:.3g} m, or set heats: true on the beam and take Q_light out of the heat "
                           "source.")
        return out
