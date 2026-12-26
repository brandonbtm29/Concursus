from ..expr import CONSTANTS, ExprError, blackbody_below
from .base import BC, Param, Physics, add, mul

SIGMA = CONSTANTS["sigma_sb"]


class SurfaceRadiation(Physics):
    """Heat radiation between surfaces that see each other, through empty or transparent space.

    Every radiating boundary element holds one value of the irradiation G. It follows from the temperatures of
    all surfaces at once, so it is not a field of the model: the backend solves it exactly inside every Newton
    step (see ``backends/exchange.py``) and hands it back through ``ctx.P.incident``. What this module adds to
    the heat equation is then an ordinary boundary term, eps*(sigma T^4 - G)."""
    type = "surface_radiation"
    label = "Radiation between surfaces"
    equation = ("q = eps (sigma T^4 - G),  G = sum of F J + F_amb sigma T_amb^4,  J = eps sigma T^4 + (1 - eps - rho_s) G, "
                "with F counting what is seen by way of mirrors")
    params = [
        Param("T_amb", "Temperature seen through openings", "none", "K",
              "none for a closed cavity; otherwise whatever is not another surface counts as black at this temperature"),
        Param("above", "Only wavelengths above", "", "m", "for surfaces whose emissivity depends on wavelength: one "
              "entry per band", optional=True),
        Param("below", "Only wavelengths below", "", "m", "the upper end of the band", optional=True),
        Param("mirror_x", "Mirror plane at x =", "", "m", "the model is one half of a symmetric arrangement", optional=True),
        Param("mirror_y", "Mirror plane at y =", "", "m", "the same for y", optional=True),
        Param("tag", "Name of this entry", "", "", "added to its quantities, as in G_rad_short; needed when there are "
              "several entries", kind="text", optional=True),
    ]
    bcs = [BC("surface", "Radiating surface", [Param("emissivity", "Emissivity", "0.9", "", "may depend on T"),
                                               Param("specular", "Mirror reflectivity", "", "", "the share of the arriving "
                                                     "radiation reflected as from a mirror, for polished metal; a number. "
                                                     "What is left after the emissivity is reflected evenly", optional=True)],
              "opaque and grey within the band. Reflects evenly in all directions unless specular is given")]
    verified_by = ("radiating_cylinders", "radiation_shield", "radiating_plates", "radiation_bands",
                   "mirror_groove", "mirror_tube")

    def __init__(self, spec, model):
        super().__init__(spec, model)
        if model.dim != 2 or model.axisymmetric:
            raise ExprError(f"{self.label} works in planar 2D models only (not in 1D, axisymmetric or 3D ones)")
        tag = str(self.spec.get("tag") or "")
        if tag and not tag.isidentifier():
            raise ExprError(f"{self.label}: '{tag}' cannot be used as a name (letters, digits and _ only)")
        self.sfx = f"_{tag}" if tag else ""
        self.on_surfaces = tuple(self.derived())
        if "name" not in spec and tag:
            self.name = f"{self.type}{self.sfx}"
        if any(p.type == self.type and p.sfx == self.sfx for p in model.physics):
            raise ExprError(f"{self.label}: several entries need different names, for example tag: short and tag: long")
        if not self.conditions:
            raise ExprError(f"{self.label}: list the surfaces that see each other under boundaries, each with its "
                            "emissivity")

    def fields(self):
        return []

    def residual(self, ctx):
        return 0.0

    # ---- what the backend asks for
    @property
    def closed(self):
        return str(self.get("T_amb")).strip().lower() == "none"

    def mirrors(self):
        return [(i, self.model.number(self.spec[key])) for i, key in enumerate(("mirror_x", "mirror_y"))
                if self.spec.get(key) not in (None, "")]

    def band(self):
        lo, hi = (None if self.spec.get(k) in (None, "") else self.model.number(self.spec[k]) for k in ("above", "below"))
        if (lo is not None and lo < 0) or (hi is not None and hi <= (lo or 0.0)):
            raise ExprError(f"{self.label}: the band must run from a shorter to a longer wavelength")
        return lo or None, hi

    def black(self, ctx, T):
        """What a black surface at ``T`` emits in the band of this entry (W/m2)."""
        lo, hi = self.band()
        share = 1.0 if hi is None else blackbody_below(hi * T, ctx.M)
        return add(share, mul(-1.0, blackbody_below(lo * T, ctx.M)) if lo else 0.0) * SIGMA * (T * T * T * T)

    def surroundings(self, ctx):
        return 0.0 if self.closed else self.black(ctx, ctx.ev(self.get("T_amb")))

    def emissivity(self, ctx, bc):
        e = ctx.ev(self.bc_get(bc, "emissivity", "0.9"))
        if isinstance(e, float) and not 0.0 <= e <= 1.0:
            raise ExprError(f"{self.label}: an emissivity lies between 0 and 1, not {e:g}")
        return e

    def specular(self, b):
        """Mirror reflectivity of a boundary. A plain number, because what the surfaces see depends on it."""
        bc = self.conditions[b][0]
        v = bc.get("specular")
        r = 0.0 if v in (None, "") else self.model.number(v)
        if not 0.0 <= r <= 1.0:
            raise ExprError(f"{self.label}: the mirror reflectivity of '{b}' lies between 0 and 1, not {r:g}")
        try:
            e = self.model.number(bc.get("emissivity", "0.9"))
        except ExprError:                       # depends on temperature: checked while solving
            return r
        if e <= 1 < e + r - 1e-9:
            raise ExprError(f"{self.label}: emissivity {e:g} and mirror reflectivity {r:g} of '{b}' add up to more than 1")
        return r

    def emitted(self, ctx, bc):
        return mul(self.emissivity(ctx, bc), self.black(ctx, ctx.val("T")))

    # ---- the heat equation
    def drives(self):
        return ("T",) if "T" in self.model.fields else ()

    def drive_boundary(self, ctx, bc, name):
        return mul(self.net(ctx, bc), ctx.test(name))

    def net(self, ctx, bc):
        return add(self.emitted(ctx, bc), mul(-1.0, mul(self.emissivity(ctx, bc), ctx.P.incident(self))))

    def derived(self):
        def on_surface(fn, name):
            def f(ctx):
                if ctx.boundary not in self.conditions:
                    raise ExprError(f"'{name}' exists only on the radiating surfaces ({', '.join(self.conditions)})")
                return fn(ctx, self.conditions[ctx.boundary][0])
            return f
        s = self.sfx
        return {n: (label, on_surface(fn, n)) for n, label, fn in (
            (f"q_rad{s}", "Net heat radiated away from a surface (W/m2)", self.net),
            (f"G_rad{s}", "Radiation arriving at a surface (W/m2)", lambda ctx, bc: ctx.P.incident(self)),
            (f"J_rad{s}", "Radiation leaving a surface, emitted and reflected (W/m2)",
             lambda ctx, bc: add(self.net(ctx, bc), ctx.P.incident(self))))}

    def check(self):
        m, out = self.model, []
        for ph in m.physics:
            if ph.type == "heat":
                for b in self.conditions:
                    if any(bc["type"] == "radiation" for bc in ph.conditions.get(b, [])):
                        out.append(f"{self.label}: '{b}' also has the heat condition 'radiation', so what it radiates "
                                   "is counted twice. Keep one of the two.")
        for name in self.derived():
            if name in m.parameters or name in m.geometry.params or name in CONSTANTS:
                out.append(f"{self.label}: the name '{name}' is also a parameter, which hides the radiation's own "
                           f"'{name}' in expressions. Rename it.")
        for b in self.conditions:
            entries = [p for p in m.physics if p.type == self.type and b in p.conditions]
            if entries[0] is self:              # a remark about all entries of a surface appears once
                out += self._spectrum(b, [p.band() for p in entries])
        return out

    def _spectrum(self, b, bands):
        """Warn when the bands on a surface leave wavelengths out or count some twice."""
        at, gap = 0.0, False
        for lo, hi in sorted(((lo or 0.0, float("inf") if hi is None else hi) for lo, hi in bands)):
            if lo < at * (1 - 1e-9) or at == float("inf"):
                return [f"{self.label}: the wavelength bands on '{b}' overlap, so part of the heat counts twice."]
            gap, at = gap or lo > at * (1 + 1e-9), hi
        if gap or at < float("inf"):
            return [f"{self.label}: the wavelength bands on '{b}' do not cover every wavelength. What lies outside "
                    "them is left out."]
        return []
