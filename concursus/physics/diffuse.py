"""Diffuse light: the P1 (diffusion) approximation for media that scatter strongly.

Where light is scattered many times before it is absorbed (tissue, paint, filled resins, foams,
powders, a hot gas full of soot) its direction is soon forgotten and only the fluence rate G
matters: the light arriving at a point from all directions together, in W/m2. It then spreads
like a diffusing substance,

    -div(D grad G) + mu_a G = S + 4 mu_a n^2 sigma_sb T^4 (emission, optional)
    D = 1 / (3 (mu_a + mu_s'))

with mu_a the absorption coefficient and mu_s' the reduced scattering coefficient, mu_s (1 - g).
The net radiative flux is q = -D grad G, and the medium gains mu_a G per volume (less what it
emits). The same equation with the emission term is the P1 model of thermal radiation in a
participating medium, where G is called the incident radiation.

At a boundary to a clear outside the condition is Marshak's (also called the partial-current
condition): the net flux leaving is

    q.n = (G - G_ext) / (2 A)

A = 1 for a black wall or a surface with matched refractive index, (2 - e)/e for a grey diffuse
wall of emissivity e, (1 + R)/(1 - R) for a surface that reflects a fraction R of the diffuse
light back inside. G_ext = 4 n^2 sigma_sb T_wall^4 for a hot wall, 4 E for diffuse light of
irradiance E arriving from outside.

Where the approximation is poor. It assumes the light is nearly the same in every direction, so it
is good in the interior of a medium that scatters much more than it absorbs (mu_s' several times
mu_a) and is at least a few transport lengths 1/(mu_a + mu_s') thick. It is poor
- in optically thin media, where light crosses without being scattered (the flux between black
  plates is right in the thin and thick limits and about 3 % high at optical thickness 1, but the
  fluence near the walls is off);
- within about one transport length of a collimated source, a point source or a boundary;
- where absorption is as strong as scattering or stronger: a non-scattering absorber lit
  diffusely takes in 7 % more than arrives.
A collimated beam should be carried by the beam module, with only its scattered part handed to
this one: give the beam `scattering: mat.mu_s` and this module `source: "mat.mu_s*I"`.
"""
from __future__ import annotations

from ..expr import ExprError
from .base import BC, FieldSpec, Param, Physics, add, dot, mul

SIGMA_SB = 5.670374419e-8
H_PLANCK, C_LIGHT, N_AVOGADRO = 6.62607015e-34, 299792458.0, 6.02214076e23


def _on(value):
    return value is True or str(value).strip().lower() in ("true", "yes", "on", "1")


class DiffuseLight(Physics):
    type = "diffuse_light"
    label = "Diffuse light (scattering media)"
    equation = "-div(D grad G) + mu_a G = S (+ 4 mu_a n^2 sigma_sb T^4),  D = 1/(3 (mu_a + mu_s'))"
    params = [
        Param("absorption", "Absorption coefficient", "mat.mu_a", "1/m", "base e"),
        Param("scattering", "Reduced scattering coefficient", "mat.mu_s", "1/m",
              "mu_s (1 - g): the scattering coefficient times one minus the mean cosine of the scattering angle"),
        Param("source", "Light source", "0", "W/m3",
              "light released in the medium, in all directions. For a beam scattered out of its path: mat.mu_s*I, "
              "with scattering: mat.mu_s set on the beam so that the beam loses what this field gains"),
        Param("emission", "Thermal emission by the medium", False, "",
              "on for heat radiation in a hot medium: it then emits 4 mu_a n^2 sigma_sb T^4", kind="flag"),
        Param("T", "Temperature of the medium", "T", "K", "used for emission only"),
        Param("index", "Refractive index", "1", "", "used for emission only (the factor n^2)"),
        Param("wavelength", "Wavelength", "", "m", "only needed for the absorbed photon rate", optional=True),
        Param("field", "Field name", "G", "", "give a second diffuse field another name, e.g. G_uv; its "
              "derived quantities then end in that name", kind="text"),
    ]
    bcs = [
        BC("surface", "Surface to a clear outside or a wall", [
            Param("emissivity", "Emissivity of the wall", "1", "",
                  "1 for a black wall or an open surface. A grey diffuse wall sends back the fraction 1 - e"),
            Param("A", "Boundary factor A", "", "", "instead of the emissivity. For a step in refractive index "
                  "A = (1+R)/(1-R), with R the fraction of diffuse light reflected back inside (Fresnel's law "
                  "averaged over directions): R = 0.431 and A = 2.52 for water against air (n = 1.33), "
                  "R = 0.493 and A = 2.95 for n = 1.40", optional=True),
            Param("T_wall", "Wall temperature", "", "K", "a hot wall radiates into the medium; leave empty for "
                  "a cold or open surface", optional=True),
            Param("incident", "Diffuse light arriving from outside", "0", "W/m2",
                  "irradiance on the surface, from all directions of the outside half space")],
           "the net flux leaving is (G - G_ext)/(2 A): Marshak's condition"),
        BC("fluence", "Fluence rate", [Param("G", "Fluence rate", "0", "W/m2")]),
        BC("flux", "Net flux in", [Param("q", "Inward net radiative flux", "0", "W/m2")]),
        BC("mirror", "Mirror or symmetry", help="no net flux; this is what a boundary does if nothing is set"),
    ]
    verified_by = ("diffuse_slab", "diffuse_surface", "diffuse_layers", "diffuse_point_source", "diffuse_marshak",
                   "diffuse_beam_source", "diffuse_emission")

    def __init__(self, spec, model):
        super().__init__(spec, model)
        self.f = str(self.get("field"))
        self.sfx = "" if self.f == "G" else f"_{self.f}"

    def fields(self):
        return [FieldSpec(self.f, self.domains, self.field_order(), self.f, self, "Fluence rate", "W/m2",
                          algebraic=True)]

    # ---- pieces
    def diffusivity(self, ctx):
        return 1.0 / (3.0 * add(self.ev(ctx, "absorption"), self.ev(ctx, "scattering")))

    def emits(self, ctx=None):
        return _on(self.get("emission", ctx))

    def emitted(self, ctx):
        """Power emitted per volume, 4 mu_a n^2 sigma_sb T^4 (0 with emission off)."""
        if not self.emits(ctx):
            return 0.0
        T, n = self.ev(ctx, "T"), self.ev(ctx, "index")
        return mul(4.0 * SIGMA_SB, mul(self.ev(ctx, "absorption"), mul(n * n, T * T * T * T)))

    def absorbed(self, ctx):
        return mul(self.ev(ctx, "absorption"), ctx.val(self.f))

    def net_source(self, ctx):
        """Radiant power produced per volume: source plus emission minus absorption (for the balance)."""
        return add(self.ev(ctx, "source"), self.emitted(ctx), mul(-1.0, self.absorbed(ctx)))

    # ---- equations
    def residual(self, ctx):
        f = self.f
        return add(mul(self.diffusivity(ctx), dot(ctx.grad(f), ctx.tgrad(f))),
                   mul(-1.0, mul(self.net_source(ctx), ctx.test(f))))

    def dirichlet(self, bc, boundary):
        return {self.f: self.bc_get(bc, "G")} if bc["type"] == "fluence" else {}

    def boundary_residual(self, ctx, bc):
        v, kind = ctx.test(self.f), bc["type"]
        if kind == "flux":
            return mul(-1.0, mul(ctx.ev(self.bc_get(bc, "q")), v))
        if kind != "surface":
            return 0.0
        if bc.get("A") not in (None, ""):
            A = ctx.ev(bc["A"])
        else:
            e = ctx.ev(self.bc_get(bc, "emissivity", "1"))
            if isinstance(e, float) and not 0.0 < e <= 1.0:
                raise ExprError(f"{self.label}: the emissivity must be above 0 and at most 1 (a mirror is 'mirror')")
            A = (2.0 - e) / e
        G_ext = mul(4.0, ctx.ev(self.bc_get(bc, "incident", "0")))
        if bc.get("T_wall") not in (None, ""):
            Tw, n = ctx.ev(bc["T_wall"]), self.ev(ctx, "index")
            G_ext = add(G_ext, mul(4.0 * SIGMA_SB, mul(n * n, Tw * Tw * Tw * Tw)))
        return add(ctx.val(self.f), mul(-1.0, G_ext)) / (2.0 * A) * v

    def derived(self):
        s = self.sfx
        out = {
            f"Q_rad{s}": ("Heat from absorbed light, less what the medium emits (W/m3)",
                          lambda ctx: add(self.absorbed(ctx), mul(-1.0, self.emitted(ctx)))),
            f"P_abs_{self.f}": ("Absorbed diffuse light (W/m3)", self.absorbed),
        }
        for i, a in enumerate(self.model.axes):
            out[f"qrad{a}{s}"] = (f"Net radiative flux, {a} (W/m2)",
                                 lambda ctx, i=i: -1.0 * self.diffusivity(ctx) * ctx.grad(self.f)[i])
        if self.spec.get("wavelength") not in (None, ""):
            out[f"photons_{self.f}"] = ("Absorbed photons (mol/(m3 s))", lambda ctx: mul(
                self.ev(ctx, "wavelength") / (H_PLANCK * C_LIGHT * N_AVOGADRO), self.absorbed(ctx)))
        return out

    def check(self):
        if not self.conditions:
            return [f"{self.label}: no boundary has a condition, so every boundary acts as a mirror and "
                    "no light leaves. Give open surfaces the condition 'surface'."]
        return []


def balance(ph):
    """Entry for the balance check: light crosses boundaries by its net flux only; inside, it is
    produced by the source and emission and removed by absorption; none is stored."""
    return [(ph.f, lambda c: 0.0, ph.net_source, lambda c: 0.0)]
