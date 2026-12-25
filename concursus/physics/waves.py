"""Light and microwaves as waves in flat layers: standing waves, interference, thin films.

One frequency, steady oscillation, layers stacked along x, a plane wave arriving at any angle. The complex
amplitude is solved as two real fields, so it shares one Newton solve with heat, also when the loss factor
depends on temperature. With the time factor exp(-i omega t) and eps = eps' + i eps'':

    TE, E along the layers:    E'' + (k0^2 eps - kx^2) E = 0
    TM, H along the layers:    ((1/eps) H')' + (k0^2 - kx^2/eps) H = 0

where k0 = 2 pi f/c and kx = k0 n sin(angle) is the same in every layer. The heat released is
omega eps0 eps'' |E|^2 / 2, with E the amplitude (peak value).
"""
from __future__ import annotations

import math

from ..expr import CONSTANTS, ExprError, numeric
from .base import BC, FieldSpec, Param, Physics, add, mul

C0, EPS0 = 299792458.0, 8.8541878188e-12
MU0 = 1.0 / (EPS0 * C0 * C0)
Z0 = MU0 * C0
FINE = 12               # elements per wavelength when the mesh is left to the program
ENOUGH = {1: 40, 2: 10, 3: 5}        # below this many per wavelength the heat is off by about 1 % or more
MOST = 40000            # elements of an automatic mesh


# ---- complex numbers as (real part, imaginary part), for numbers and for expressions alike
def _times(a, b):
    return add(mul(a[0], b[0]), mul(-1.0, mul(a[1], b[1]))), add(mul(a[0], b[1]), mul(a[1], b[0]))


def _minus(a, b):
    return add(a[0], mul(-1.0, b[0])), add(a[1], mul(-1.0, b[1]))


def _size2(a):
    return add(mul(a[0], a[0]), mul(a[1], a[1]))


def _pair(z):
    return float(z.real), float(z.imag)


class Waves(Physics):
    type = "waves"
    label = "Light and microwaves as waves (flat layers)"
    equation = "TE: E'' + (k0^2 eps - kx^2) E = 0;  TM: ((1/eps) H')' + (k0^2 - kx^2/eps) H = 0;  eps = eps' + i eps''"
    params = [
        Param("frequency", "Frequency", "", "Hz", "give this or the wavelength", optional=True),
        Param("wavelength", "Wavelength in vacuum", "", "m", "give this or the frequency", optional=True),
        Param("eps_r", "Relative permittivity", "mat.eps_r", "", "at this frequency, not the static value. May depend on T"),
        Param("loss", "Loss factor eps''", "mat.eps_loss", "", "relative; eps_r times the loss tangent, or "
              "sigma/(2*pi*f*8.854e-12) for a conductor. May depend on T"),
        Param("n", "Refractive index", "", "", "instead of eps_r and loss, e.g. mat.n", optional=True),
        Param("kappa", "Extinction coefficient", "0", "", "with a refractive index: the imaginary part of the index. "
              "An absorption coefficient mu (base e) is 4*pi*kappa/wavelength"),
        Param("polarisation", "Polarisation", "TE", "", "TE: the electric field lies along the layers. TM: the magnetic "
              "field does. At normal incidence both are the same", kind="choice", choices=("TE", "TM")),
        Param("angle", "Angle of incidence", "0", "rad", "from the normal, in the medium the wave comes from: 30[deg]"),
        Param("tag", "Name of this wave", "", "", "added to its quantities, as in Q_wave_red; needed when a model has "
              "several waves", kind="text", optional=True),
    ]
    bcs = [
        BC("incident", "A wave comes in", [
            Param("I0", "Intensity", "1", "W/m2", "measured across the direction of travel. The surface gets I0*cos(angle)"),
            Param("n", "Refractive index outside", "1", "", "of the clear medium the wave comes from"),
            Param("phase", "Phase", "0", "rad", "of the electric field along the layers. Matters only with waves from both sides", optional=True)],
           "what is reflected leaves the same way"),
        BC("open", "Open", [Param("n", "Refractive index outside", "1", ""),
                            Param("kappa", "Extinction coefficient outside", "0", "")],
           "the wave leaves and nothing returns: the medium outside is taken as endless. This is what an outer boundary "
           "does unless told otherwise, with air outside"),
        BC("conductor", "Metal wall", help="a perfect reflector: the electric field along it is zero"),
        BC("symmetry", "Symmetry plane", help="the model is one half of a stack lit alike from both sides"),
    ]
    verified_by = ("wave_slab", "wave_stack_oblique", "wave_microwave_slab", "wave_heating_feedback")

    def __init__(self, spec, model):
        super().__init__(spec, model)
        if model.dim != 1:
            raise ExprError(f"{self.label} works in 1D models only: layers stacked along x")
        tag = str(self.spec.get("tag") or "")
        if tag and not tag.isidentifier():
            raise ExprError(f"{self.label}: '{tag}' cannot be used as a name (letters, digits and _ only)")
        self.sfx = f"_{tag}" if tag else ""
        if "name" not in spec and tag:
            self.name = f"{self.type}{self.sfx}"
        if any(p.type == self.type and p.sfx == self.sfx for p in model.physics):
            raise ExprError(f"{self.label}: several waves need different names, for example tag: red and tag: blue")
        self.pol = str(self.get("polarisation")).strip().upper()
        if self.pol not in ("TE", "TM"):
            raise ExprError(f"{self.label}: the polarisation is TE or TM")
        f, w = (self.spec.get(k) not in (None, "") for k in ("frequency", "wavelength"))
        if f == w:
            raise ExprError(f"{self.label}: give either a frequency or a wavelength")
        given = self.number("frequency" if f else "wavelength")
        if given <= 0:
            raise ExprError(f"{self.label}: the {'frequency' if f else 'wavelength'} must be above zero")
        self.freq = given if f else C0 / given
        self.k0, self.omega = 2 * math.pi * self.freq / C0, 2 * math.pi * self.freq
        self.angle = self.number("angle")
        if not 0 <= self.angle < math.pi / 2:
            raise ExprError(f"{self.label}: the angle of incidence runs from 0 to just below 90 degrees, and "
                            f"{self.angle:g} is in radians. Write degrees as 30[deg]")
        self.sources = {b: bc for b, items in self.conditions.items() for bc in items if bc["type"] == "incident"}
        if not self.sources:
            raise ExprError(f"{self.label}: no wave comes in. Give one boundary the condition 'incident' with its I0")
        outer = self._outer()
        for b in self.conditions:
            if b not in outer:
                raise ExprError(f"{self.label}: '{b}' is not an end of the stack the wave is solved in ({', '.join(outer)})")
        n = {b: self.number("n", bc) for b, bc in self.sources.items()}
        if self.angle and len(set(n.values())) > 1:
            raise ExprError(f"{self.label}: waves from two sides at an angle need the same refractive index outside")
        self.kx = self.k0 * next(iter(n.values())) * math.sin(self.angle)
        for items in self.conditions.values():
            for bc in items:
                self._outside(bc) if bc["type"] in ("incident", "open") else None
        u = "E" if self.pol == "TE" else "H"
        self.re, self.im = f"{u}_re{self.sfx}", f"{u}_im{self.sfx}"
        self.on_surfaces = (f"wave_out{self.sfx}",)

    def number(self, key, bc=None):
        """A setting that must be a plain number (parameters allowed)."""
        text = self.get(key) if bc is None else bc.get(key) if bc.get(key) not in (None, "") else {"n": 1.0}.get(key, 0.0)
        try:
            return float(numeric(text, self.model.table))
        except (ExprError, TypeError, ValueError) as exc:
            raise ExprError(f"{self.label}: the {key} must be a number or built from parameters, not '{text}' ({exc})") from None

    def _outer(self):
        """The two ends of each stretch of layers this wave is solved in: {boundary: 1 on its left, -1 on its right}."""
        names = [n for _, n in self.model.geometry.segments]
        inside = [False] + [n in self.domains for n in names] + [False]
        return {b: 1 if r else -1 for b, l, r in zip(self.model.geometry.boundaries(), inside, inside[1:]) if l != r}

    def _outside(self, bc):
        """(refractive index, wavenumber along x) of the medium beyond a boundary, both complex."""
        n = complex(self.number("n", bc), self.number("kappa", bc) if bc["type"] == "open" else 0.0)
        if n.real <= 0 or n.imag < 0:
            raise ExprError(f"{self.label}: the refractive index outside must be above zero, and its extinction "
                            "coefficient not negative")
        if bc["type"] == "incident":
            return n, self.k0 * n * math.cos(self.angle)
        q = ((self.k0 * n) ** 2 - self.kx ** 2) ** 0.5
        return n, -q if q.imag < 0 else q

    def boundary_items(self):
        return {**{b: [{"type": "open"}] for b in self._outer()}, **self.conditions}

    def fields(self):
        what, unit = ("Electric", "V/m") if self.pol == "TE" else ("Magnetic", "A/m")
        order = self.field_order() if self.spec.get("order") else max(3, self.field_order())
        return [FieldSpec(f, self.domains, order, self.re, self, f"{what} field along the layers, {part} part", unit,
                          algebraic=True) for f, part in ((self.re, "real"), (self.im, "imaginary"))]

    # ---- pieces
    def permittivity(self, ctx):
        """(eps', eps'')"""
        if self.get("n", ctx) in (None, ""):
            return self.ev(ctx, "eps_r"), self.ev(ctx, "loss")
        n, k = self.ev(ctx, "n"), self.ev(ctx, "kappa")
        return add(mul(n, n), mul(-1.0, mul(k, k))), mul(2.0, mul(n, k))

    def _weights(self, ctx):
        """(p, s) of the equation (p u')' + s u = 0, both complex."""
        e = self.permittivity(ctx)
        if self.pol == "TE":
            return (1.0, 0.0), (add(mul(self.k0 ** 2, e[0]), -self.kx ** 2), mul(self.k0 ** 2, e[1]))
        s = 1.0 / _size2(e)
        p = mul(s, e[0]), mul(-1.0, mul(s, e[1]))
        return p, (add(self.k0 ** 2, mul(-self.kx ** 2, p[0])), mul(-self.kx ** 2, p[1]))

    def _arriving(self, ctx, bc):
        """Amplitude of the incoming wave at its boundary, complex."""
        n = self._outside(bc)[0].real
        came = ctx.ev(self.bc_get(bc, "I0", "1"))
        if not isinstance(came, float):         # a power that starts at zero: the slope of the root must stay finite
            came = ctx.M.call("max", came, 1e-30)
        elif came < 0:
            raise ExprError(f"{self.label}: the intensity I0 is negative")
        peak = ctx.M.call("sqrt", mul(2.0 * Z0 / n, came))
        if self.pol == "TM":        # the phase is that of E, and H turns over with the direction of travel
            peak = mul(self._outer()[ctx.boundary] * n / Z0, peak)
        ph = self.number("phase", bc)
        return mul(math.cos(ph), peak), mul(math.sin(ph), peak)

    def _edge(self, bc):
        """p times the wavenumber of the medium outside, complex."""
        n, q = self._outside(bc)
        return q if self.pol == "TE" else q / n ** 2

    def value(self, ctx):
        return ctx.val(self.re), ctx.val(self.im)

    def slope(self, ctx):
        return ctx.grad(self.re)[0], ctx.grad(self.im)[0]

    def strength(self, ctx):
        """Square of the electric field's amplitude, all components."""
        if self.pol == "TE":
            return _size2(self.value(ctx))
        across = add(_size2(self.slope(ctx)), mul(self.kx ** 2, _size2(self.value(ctx))))
        return mul((Z0 / self.k0) ** 2, across / _size2(self.permittivity(ctx)))

    def heat(self, ctx):
        return mul(0.5 * self.omega * EPS0, mul(self.permittivity(ctx)[1], self.strength(ctx)))

    # ---- equations
    def residual(self, ctx):
        p, s = self._weights(ctx)
        a, b = _times(p, self.slope(ctx)), _times(s, self.value(ctx))
        return add(*(add(mul(a[i], ctx.tgrad(f)[0]), mul(-1.0, mul(b[i], ctx.test(f))))
                     for i, f in enumerate((self.re, self.im))))

    def boundary_residual(self, ctx, bc):
        if bc["type"] not in ("incident", "open"):
            return 0.0
        u = self.value(ctx)
        if bc["type"] == "incident":
            u = _minus(u, _times((2.0, 0.0), self._arriving(ctx, bc)))
        g = _times(_pair(-1j * self._edge(bc)), u)
        return add(mul(g[0], ctx.test(self.re)), mul(g[1], ctx.test(self.im)))

    def dirichlet(self, bc, boundary):
        zero = "conductor" if self.pol == "TE" else "symmetry"
        return {self.re: 0.0, self.im: 0.0} if bc["type"] == zero else {}

    # ---- quantities
    def _power(self):
        return 0.5 / (self.omega * (MU0 if self.pol == "TE" else EPS0))

    def flux(self, ctx):
        """Net power flow along +x, averaged over a cycle."""
        a, u = _times(self._weights(ctx)[0], self.slope(ctx)), self.value(ctx)
        return mul(self._power(), add(mul(u[0], a[1]), mul(-1.0, mul(u[1], a[0]))))

    def leaving(self, ctx):
        """Share of all incoming power that leaves through this boundary."""
        if ctx.boundary not in self._outer():
            raise ExprError(f"'wave_out{self.sfx}' is read at an end of the stack ({', '.join(self._outer())}): "
                            f"{{kind: average, expr: wave_out{self.sfx}, on: {next(iter(self._outer()))}}}")
        bc = self.boundary_items()[ctx.boundary][0]
        if bc["type"] not in ("incident", "open"):
            return 0.0
        u = self.value(ctx)
        if bc["type"] == "incident":
            u = _minus(u, self._arriving(ctx, bc))
        total = mul(math.cos(self.angle), add(*(ctx.ev(self.bc_get(b, "I0", "1")) for b in self.sources.values())))
        return mul(self._power() * self._edge(bc).real, _size2(u)) / total

    def derived(self):
        s = self.sfx
        return {
            f"Q_wave{s}": ("Heat from the absorbed wave (W/m3)", self.heat),
            f"E_amp{s}": ("Amplitude of the electric field, peak value (V/m)",
                          lambda ctx: ctx.M.call("sqrt", add(self.strength(ctx), 1e-30))),
            f"S_wave{s}": ("Net power flow along x (W/m2)", self.flux),
            f"wave_out{s}": ("Share of the incoming power that leaves through an end of the stack: reflected where the "
                             "wave comes in, transmitted at the far side", self.leaving),
        }

    # ---- mesh and warnings
    def _constant(self, d, key):
        """A material setting in domain ``d`` as a number, at the reference temperature if it depends on T."""
        over = (self.spec.get("per_domain") or {}).get(d) or {}
        text = over[key] if key in over else self.get(key)
        if text in (None, ""):
            return None
        if isinstance(text, str) and text.strip().startswith("mat."):
            text = self.model.materials.get(d, {}).get(text.strip()[4:])
        try:
            table = self.model.table
            return float(numeric(text, {**table, "t": 0.0, "x": 0.0, "T": numeric(self.model.T_ref, table)}))
        except (ExprError, TypeError, ValueError, ZeroDivisionError, OverflowError):
            return None

    def wave_index(self, d):
        """Complex refractive index of domain ``d``, or None when it is not a constant."""
        n = self._constant(d, "n")
        if n is not None:
            return complex(n, self._constant(d, "kappa") or 0.0)
        e = self._constant(d, "eps_r"), self._constant(d, "loss")
        return None if None in e else complex(*e) ** 0.5

    def _scale(self, d):
        """The wavelength in a domain, shortened by strong absorption (m)."""
        n = self.wave_index(d)
        return 2 * math.pi / (self.k0 * abs(n)) if n else None

    def element_size(self, d):
        """The element size this module wants in a domain when the user does not set one (m)."""
        lam, g = self._scale(d), self.model.geometry
        if lam is None:
            return None
        count = sum(FINE * L * g.unit / (self._scale(nm) or math.inf) for L, nm in g.segments if nm in self.domains)
        return lam / FINE * max(1.0, count / MOST)

    def check(self):
        m, out = self.model, []
        for name in (*self.derived(), self.re, self.im):
            if name in m.parameters or name in m.geometry.params or name in CONSTANTS:
                out.append(f"{self.label}: the name '{name}' is also a parameter, which hides the wave's own '{name}' in "
                           "expressions. Rename it.")
        need = ENOUGH.get(self.fields()[0].order, 4)
        sizes = m.element_sizes()
        for d in self.domains:
            lam, n = self._scale(d), self.wave_index(d)
            if lam is None:
                continue
            if sizes[d] > lam / need:
                out.append(f"{self.label}: the wave repeats every {lam:.3g} m in '{d}' and the elements there are "
                           f"{sizes[d]:.3g} m, which is too coarse. Leave the element size out, or stay below "
                           f"{lam / need:.2g} m.")
            thick = max(L * m.geometry.unit for L, nm in m.geometry.segments if nm == d)
            if thick > 100 * lam and 2 * self.k0 * n.imag * thick < 5:
                out.append(f"{self.label}: '{d}' is {thick / lam:.0f} wavelengths thick and nearly clear. The result then "
                           "swings with the last digit of its thickness, which a real lamp or a real plate averages "
                           "out. Take it as the medium outside (open, with its n), or use the beam module.")
        return out
