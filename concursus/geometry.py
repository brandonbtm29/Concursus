"""Parametric geometry.

Two ways to describe a shape, both driven by named dimensions so that one changed number
rebuilds, renames and remeshes everything:

* a **template** (``{"template": "channel_cylinder", "params": {...}}``)
* a **shape list** (``{"dim": 2, "shapes": [...]}``) that adds, cuts and embeds primitives,
  with repeat patterns; or a STEP file (``{"step": "part.step"}``).

Every template documents the names of its domains and boundaries. Those names, not numbers,
are what physics settings refer to, so they survive a change of dimensions.
Axisymmetric shapes are drawn in the (r, z) half-plane with the axis at r = 0.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from netgen.occ import (Axes, Box, Cylinder, Glue, OCCGeometry, Pipe, Pnt, Sphere, Vec, Wire,
                        WorkPlane, X, Y, Z)

from .expr import ExprError, evaluate, numeric


@dataclass
class Geometry:
    """A built shape. ``dim`` is the space dimension of the mesh (1, 2 or 3).

    The CAD kernel and the mesher work with absolute tolerances near 1e-7, so shapes are drawn in
    units of ``unit`` metres, chosen so that the numbers are of order one. The solver layer puts the
    factor back; ``params``, ``size`` and every expression a user writes are in metres."""
    dim: int
    axisymmetric: bool = False
    shape: object = None
    segments: list = field(default_factory=list)   # 1D: (length, domain name)
    params: dict = field(default_factory=dict)
    label: str = ""
    unit: float = 1.0

    @property
    def bbox(self):
        if self.dim == 1:
            return (0.0, 0.0, 0.0), (sum(s[0] for s in self.segments), 0.0, 0.0)
        a, b = self.shape.bounding_box
        return (a.x, a.y, a.z), (b.x, b.y, b.z)

    @property
    def size(self) -> float:
        """Diagonal of the bounding box in metres."""
        a, b = self.bbox
        return math.dist(a, b) * self.unit

    def domains(self) -> list[str]:
        if self.dim == 1:
            names = [n for _, n in self.segments]
        else:
            names = [s.name or "default" for s in (self.shape.faces if self.dim == 2 else self.shape.solids)]
        return list(dict.fromkeys(names))

    def boundaries(self) -> list[str]:
        if self.dim == 1:
            inner = [f"interface{i}" for i in range(1, len(self.segments))]
            return ["left", *inner, "right"]
        parts = self.shape.edges if self.dim == 2 else self.shape.faces
        return list(dict.fromkeys(s.name or "default" for s in parts))


@dataclass
class Template:
    name: str
    label: str
    group: str
    params: dict            # name -> (default expression, description)
    build: object
    domains: str = ""
    boundaries: str = ""


TEMPLATES: dict[str, Template] = {}


def template(name, label, group, params, domains="", boundaries=""):
    def deco(fn):
        TEMPLATES[name] = Template(name, label, group, params, fn, domains, boundaries)
        return fn
    return deco


# ---------------------------------------------------------------- helpers

def rect(x0, y0, w, h, name="domain"):
    f = WorkPlane().MoveTo(x0, y0).Rectangle(w, h).Face()
    f.name = name
    return f


def disc(x, y, r, name="domain", edge=None):
    f = WorkPlane().MoveTo(x, y).Circle(r).Face()
    f.name = name
    if edge:
        for e in f.edges:
            e.name = edge
    return f


def _entities(shape, dim):
    return shape.edges if dim == 2 else shape.faces


def name_by(shape, dim, rules, default=None, overwrite=True):
    """Name edges (2D) or faces (3D) by a test on their centre."""
    for e in _entities(shape, dim):
        c = e.center
        for nm, test in rules:
            if test(c) and (overwrite or not e.name):
                e.name = nm
                break
        else:
            if default and not e.name:
                e.name = default


def name_sides(shape, dim, axisymmetric=False):
    """Give still-unnamed outer faces lying in a bounding-box plane their side's name."""
    a, b = shape.bounding_box
    tol = 3e-6 * math.dist((a.x, a.y, a.z), (b.x, b.y, b.z))
    planes = [("left", 0, a.x), ("right", 0, b.x), ("bottom", 1, a.y), ("top", 1, b.y)]
    if dim == 3:
        planes = [("left", 0, a.x), ("right", 0, b.x), ("front", 1, a.y), ("back", 1, b.y),
                  ("bottom", 2, a.z), ("top", 2, b.z)]
    for e in _entities(shape, dim):
        ea, eb = e.bounding_box
        lo, hi = (ea.x, ea.y, ea.z), (eb.x, eb.y, eb.z)
        for nm, i, v in planes:
            if abs(lo[i] - v) < tol and abs(hi[i] - v) < tol:
                if axisymmetric and nm == "left" and abs(v) < tol:
                    e.name = "axis"
                elif not e.name:
                    e.name = nm
                break
        else:
            if not e.name:
                e.name = "interface"


def near(a, b, scale):
    return abs(a - b) < 1e-6 * scale


# ---------------------------------------------------------------- 1D

@template("line", "Line (1D)", "1D", {"L": ("1", "length"), "area": ("1", "cross-section area")},
          "domain", "left, right")
def _line(p):
    return Geometry(1, segments=[(p["L"], "domain")])


@template("layered_wall", "Layered wall (1D)", "1D",
          {"L1": ("0.1", "thickness of layer 1"), "L2": ("0.05", "thickness of layer 2"),
           "L3": ("0.02", "thickness of layer 3"),
           **{f"L{i}": ("0", f"thickness of layer {i}, 0 for none") for i in range(4, 9)},
           "area": ("1", "cross-section area")},
          "layer1, layer2, layer3 (up to layer8)", "left, interface1, interface2, right")
def _layers(p):
    return Geometry(1, segments=[(p[f"L{i}"], f"layer{i}") for i in range(1, 9) if p[f"L{i}"] > 0])


# ---------------------------------------------------------------- 2D planar

@template("rectangle", "Rectangle", "2D", {"W": ("1", "width"), "H": ("1", "height")},
          "domain", "left, right, bottom, top")
def _rectangle(p):
    return Geometry(2, shape=rect(0, 0, p["W"], p["H"]))


@template("channel", "Straight channel", "2D", {"L": ("0.1", "length"), "H": ("0.01", "height")},
          "fluid", "inlet, outlet, wall_bottom, wall_top")
def _channel(p):
    s = rect(0, 0, p["L"], p["H"], "fluid")
    L, H = p["L"], p["H"]
    name_by(s, 2, [("inlet", lambda c: near(c.x, 0, L)), ("outlet", lambda c: near(c.x, L, L)),
                   ("wall_bottom", lambda c: near(c.y, 0, H)), ("wall_top", lambda c: near(c.y, H, H))])
    return Geometry(2, shape=s)


@template("channel_cylinder", "Channel with a cylinder", "2D",
          {"L": ("2.2", "length"), "H": ("0.41", "height"), "D": ("0.1", "cylinder diameter"),
           "xc": ("0.2", "cylinder centre x"), "yc": ("0.2", "cylinder centre y")},
          "fluid", "inlet, outlet, wall, cylinder")
def _channel_cyl(p):
    L, H = p["L"], p["H"]
    s = rect(0, 0, L, H, "fluid")
    name_by(s, 2, [("inlet", lambda c: near(c.x, 0, L)), ("outlet", lambda c: near(c.x, L, L))], "wall")
    s = s - disc(p["xc"], p["yc"], p["D"] / 2, edge="cylinder")
    s.faces.name = "fluid"
    return Geometry(2, shape=s)


@template("pillar_array", "Channel with a pillar array", "2D",
          {"L": ("4[mm]", "length"), "H": ("1[mm]", "height"), "D": ("0.15[mm]", "pillar diameter"),
           "nx": ("6", "columns of pillars"), "ny": ("3", "rows of pillars"),
           "stagger": ("1", "1 shifts every other column by half a pitch")},
          "fluid", "inlet, outlet, wall, pillars")
def _pillars(p):
    L, H, nx, ny = p["L"], p["H"], int(p["nx"]), int(p["ny"])
    s = rect(0, 0, L, H, "fluid")
    name_by(s, 2, [("inlet", lambda c: near(c.x, 0, L)), ("outlet", lambda c: near(c.x, L, L))], "wall")
    pitch_x, pitch_y = 0.6 * L / nx, H / ny
    for i in range(nx):
        shifted = p["stagger"] > 0 and i % 2 == 1
        ys = [pitch_y * (j + 1) for j in range(ny - 1)] if shifted else [pitch_y * (j + 0.5) for j in range(ny)]
        for y in ys:
            s = s - disc(0.2 * L + pitch_x * (i + 0.5), y, p["D"] / 2, edge="pillars")
    s.faces.name = "fluid"
    return Geometry(2, shape=s)


@template("backward_step", "Backward-facing step", "2D",
          {"H": ("1", "channel height after the step"), "S": ("0.5", "step height"),
           "L1": ("2", "length before the step"), "L2": ("15", "length after the step")},
          "fluid", "inlet, outlet, wall")
def _step(p):
    H, S, L1, L2 = p["H"], p["S"], p["L1"], p["L2"]
    s = (WorkPlane().MoveTo(-L1, S).LineTo(0, S).LineTo(0, 0).LineTo(L2, 0).LineTo(L2, H).LineTo(-L1, H).Close().Face())
    s.name = "fluid"
    name_by(s, 2, [("inlet", lambda c: near(c.x, -L1, L2)), ("outlet", lambda c: near(c.x, L2, L2))], "wall")
    return Geometry(2, shape=s)


@template("t_mixer", "T mixer", "2D",
          {"W": ("0.2[mm]", "main channel width"), "Wi": ("0.2[mm]", "inlet arm width"),
           "Li": ("0.6[mm]", "inlet arm length"), "L": ("4[mm]", "main channel length")},
          "fluid", "inlet1 (lower arm), inlet2 (upper arm), outlet, wall")
def _tmixer(p):
    W, Wi, Li, L = p["W"], p["Wi"], p["Li"], p["L"]
    s = rect(0, -W / 2, L, W) + rect(-Wi, -W / 2 - Li, Wi, W + 2 * Li)
    s = s.faces[0] if len(s.faces) == 1 else s
    y = W / 2 + Li
    name_by(s, 2, [("inlet1", lambda c: near(c.y, -y, y)), ("inlet2", lambda c: near(c.y, y, y)),
                   ("outlet", lambda c: near(c.x, L, L))], "wall")
    s.faces.name = "fluid"
    return Geometry(2, shape=s)


@template("serpentine", "Serpentine channel", "2D",
          {"W": ("0.2[mm]", "channel width"), "P": ("0.5[mm]", "pitch between legs"),
           "H": ("2[mm]", "leg length"), "n": ("5", "number of legs")},
          "fluid", "inlet, outlet, wall")
def _serp(p):
    W, P, H, n = p["W"], p["P"], p["H"], int(p["n"])
    s = None
    for i in range(n):
        leg = rect(i * P, 0, W, H)
        s = leg if s is None else s + leg
        if i < n - 1:
            s = s + rect(i * P, H - W if i % 2 == 0 else 0, P + W, W)
    yo = H if n % 2 == 1 else 0
    name_by(s, 2, [("inlet", lambda c: near(c.y, 0, H) and c.x < W),
                   ("outlet", lambda c: near(c.y, yo, H) and c.x > (n - 1) * P)], "wall")
    s.faces.name = "fluid"
    return Geometry(2, shape=s)


@template("finned_heat_sink", "Finned heat sink on a chip", "2D",
          {"W": ("40[mm]", "base width"), "Hb": ("5[mm]", "base thickness"), "n": ("8", "number of fins"),
           "tf": ("1.5[mm]", "fin thickness"), "Hf": ("20[mm]", "fin height"),
           "Wc": ("15[mm]", "chip width"), "Hc": ("1[mm]", "chip thickness")},
          "sink, chip", "surface (cooled), chip_bottom, chip_side, interface")
def _fins(p):
    W, Hb, n, tf, Hf, Wc, Hc = (p[k] for k in ("W", "Hb", "n", "tf", "Hf", "Wc", "Hc"))
    n = int(n)
    s = rect(-W / 2, 0, W, Hb)
    for i in range(n):
        x = -W / 2 + (W - tf) * (i / (n - 1) if n > 1 else 0.5)
        s = s + rect(x, 0, tf, Hb + Hf)
    s.faces.name = "sink"
    chip = rect(-Wc / 2, -Hc, Wc, Hc, "chip")
    g = Glue([s, chip])
    name_by(g, 2, [("chip_bottom", lambda c: near(c.y, -Hc, Hf)),
                   ("chip_side", lambda c: c.y < -1e-9 * Hf),
                   ("interface", lambda c: near(c.y, 0, Hf) and abs(c.x) < 1e-6 * W)], "surface")
    return Geometry(2, shape=g)


@template("plate_hole", "Plate with a hole (quarter model)", "2D",
          {"W": ("0.1", "half width"), "H": ("0.1", "half height"), "R": ("0.01", "hole radius")},
          "domain", "sym_x (left edge, x=0), sym_y (bottom edge, y=0), right, top, hole")
def _plate_hole(p):
    W, H, R = p["W"], p["H"], p["R"]
    s = rect(0, 0, W, H) - disc(0, 0, R, edge="hole")
    name_by(s, 2, [("sym_x", lambda c: near(c.x, 0, W)), ("sym_y", lambda c: near(c.y, 0, H)),
                   ("right", lambda c: near(c.x, W, W)), ("top", lambda c: near(c.y, H, H))], "hole")
    s.faces.name = "domain"
    return Geometry(2, shape=s)


@template("bilayer_beam", "Two-layer beam", "2D",
          {"L": ("0.1", "length"), "h1": ("1[mm]", "bottom layer thickness"), "h2": ("1[mm]", "top layer thickness")},
          "bottom_layer, top_layer", "left, right, bottom, top, interface")
def _bilayer(p):
    a = rect(0, 0, p["L"], p["h1"], "bottom_layer")
    b = rect(0, p["h1"], p["L"], p["h2"], "top_layer")
    return Geometry(2, shape=Glue([a, b]))


@template("l_bracket", "L bracket with a rounded corner", "2D",
          {"A": ("0.1", "arm length"), "tk": ("0.02", "arm thickness"), "Rf": ("8[mm]", "inner corner radius")},
          "domain", "clamped (top end), loaded (right end), corner, surface")
def _bracket(p):
    A, t, R = p["A"], p["tk"], p["Rf"]
    s = (WorkPlane().MoveTo(0, 0).LineTo(A, 0).LineTo(A, t).LineTo(t + R, t)
         .Direction(-1, 0).Arc(R, -90).LineTo(t, A).LineTo(0, A).Close().Face())
    s.name = "domain"
    name_by(s, 2, [("clamped", lambda c: near(c.y, A, A)), ("loaded", lambda c: near(c.x, A, A)),
                   ("corner", lambda c: t * 1.0001 < c.x < t + R * 0.9999 and t * 1.0001 < c.y < t + R * 0.9999)],
            "surface")
    return Geometry(2, shape=s)


@template("annulus", "Annulus (cross-section)", "2D",
          {"Ri": ("0.01", "inner radius"), "Ro": ("0.03", "outer radius")}, "domain", "inner, outer")
def _annulus(p):
    s = disc(0, 0, p["Ro"], edge="outer") - disc(0, 0, p["Ri"], edge="inner")
    s.faces.name = "domain"
    return Geometry(2, shape=s)


@template("wire_in_box", "Round conductor in a surrounding medium", "2D",
          {"R": ("1[mm]", "conductor radius"), "Rb": ("20[mm]", "outer radius of the medium")},
          "conductor, medium", "surface (of the conductor), outer")
def _wire(p):
    w = disc(0, 0, p["R"], "conductor", edge="surface")
    m = disc(0, 0, p["Rb"], "medium", edge="outer") - w
    m.faces.name = "medium"
    return Geometry(2, shape=Glue([w, m]))


@template("electrode_cell", "Cell with two plate electrodes", "2D",
          {"W": ("20[mm]", "cell width"), "H": ("10[mm]", "cell height"), "te": ("1[mm]", "electrode thickness"),
           "He": ("7[mm]", "electrode immersion depth"), "gap": ("8[mm]", "gap between the electrodes")},
          "electrolyte", "anode, cathode, wall, surface (top)")
def _cell(p):
    W, H, te, He, gap = (p[k] for k in ("W", "H", "te", "He", "gap"))
    s = rect(0, 0, W, H)
    name_by(s, 2, [("surface", lambda c: near(c.y, H, H))], "wall")
    for nm, x in (("anode", W / 2 - gap / 2 - te), ("cathode", W / 2 + gap / 2)):
        r = rect(x, H - He, te, He * 1.5)
        r.edges.name = nm
        s = s - r
    s.faces.name = "electrolyte"
    return Geometry(2, shape=s)


# ---------------------------------------------------------------- 2D axisymmetric

@template("cylinder_axi", "Cylinder or pipe interior", "Axisymmetric",
          {"R": ("5[mm]", "radius"), "L": ("0.1", "length")},
          "domain", "axis, inlet (z=0), outlet (z=L), wall")
def _cyl_axi(p):
    s = rect(0, 0, p["R"], p["L"])
    R, L = p["R"], p["L"]
    name_by(s, 2, [("axis", lambda c: near(c.x, 0, R)), ("inlet", lambda c: near(c.y, 0, L)),
                   ("outlet", lambda c: near(c.y, L, L))], "wall")
    return Geometry(2, True, s)


@template("pipe_with_wall", "Pipe with a solid wall", "Axisymmetric",
          {"R": ("5[mm]", "inner radius"), "tw": ("1[mm]", "wall thickness"), "L": ("0.1", "length")},
          "fluid, wall", "axis, inlet, outlet, interface, outside, wall_ends")
def _pipe_wall(p):
    R, tw, L = p["R"], p["tw"], p["L"]
    g = Glue([rect(0, 0, R, L, "fluid"), rect(R, 0, tw, L, "wall")])
    name_by(g, 2, [("axis", lambda c: near(c.x, 0, R)), ("outside", lambda c: near(c.x, R + tw, R)),
                   ("interface", lambda c: near(c.x, R, R)),
                   ("wall_ends", lambda c: c.x > R), ("inlet", lambda c: near(c.y, 0, L)),
                   ("outlet", lambda c: near(c.y, L, L))])
    return Geometry(2, True, g)


@template("packed_column", "Packed column with end spaces", "Axisymmetric",
          {"R": ("10[mm]", "column radius"), "L": ("40[mm]", "bed length"),
           "Rin": ("2[mm]", "inlet and outlet port radius"), "Hin": ("3[mm]", "open space before the bed"),
           "Hout": ("3[mm]", "open space after the bed")},
          "inlet_space, bed, outlet_space", "axis, inlet, outlet, wall, bed_in, bed_out, open (inside the end spaces)")
def _column(p):
    R, L, Rin, Hin, Hout = (p[k] for k in ("R", "L", "Rin", "Hin", "Hout"))
    a = rect(0, -Hin, R, Hin, "inlet_space")
    b = rect(0, 0, R, L, "bed")
    c0 = rect(0, L, R, Hout, "outlet_space")
    # split the end faces at the port radius
    ports = [rect(0, -Hin, Rin, Hin, "inlet_space"), rect(0, L, Rin, Hout, "outlet_space")]
    a, c0 = a - ports[0], c0 - ports[1]
    a.faces.name, c0.faces.name = "inlet_space", "outlet_space"
    g = Glue([ports[0], a, b, ports[1], c0])
    name_by(g, 2, [("axis", lambda c: near(c.x, 0, R)),
                   ("inlet", lambda c: near(c.y, -Hin, L) and c.x < Rin),
                   ("outlet", lambda c: near(c.y, L + Hout, L) and c.x < Rin),
                   ("bed_in", lambda c: near(c.y, 0, L)), ("bed_out", lambda c: near(c.y, L, L)),
                   ("open", lambda c: near(c.x, Rin, R))], "wall")
    return Geometry(2, True, g)


@template("venturi", "Venturi or nozzle", "Axisymmetric",
          {"R1": ("10[mm]", "pipe radius"), "R2": ("5[mm]", "throat radius"), "L1": ("30[mm]", "upstream length"),
           "Lc": ("15[mm]", "converging length"), "Lt": ("10[mm]", "throat length"),
           "Ld": ("40[mm]", "diverging length"), "L2": ("50[mm]", "downstream length")},
          "fluid", "axis, inlet, outlet, wall")
def _venturi(p):
    R1, R2 = p["R1"], p["R2"]
    z = [0.0]
    for k in ("L1", "Lc", "Lt", "Ld", "L2"):
        z.append(z[-1] + p[k])
    w = WorkPlane().MoveTo(0, 0).LineTo(R1, 0).LineTo(R1, z[1]).LineTo(R2, z[2]).LineTo(R2, z[3])
    s = w.LineTo(R1, z[4]).LineTo(R1, z[5]).LineTo(0, z[5]).Close().Face()
    s.name = "fluid"
    name_by(s, 2, [("axis", lambda c: near(c.x, 0, R1)), ("inlet", lambda c: near(c.y, 0, z[5])),
                   ("outlet", lambda c: near(c.y, z[5], z[5]))], "wall")
    return Geometry(2, True, s)


@template("sphere_axi", "Sphere or pellet", "Axisymmetric", {"R": ("1[mm]", "radius")}, "domain", "axis, surface")
def _sphere_axi(p):
    R = p["R"]
    s = WorkPlane().MoveTo(0, -R).Arc(R, 180).Close().Face()
    s.name = "domain"
    name_by(s, 2, [("axis", lambda c: near(c.x, 0, R))], "surface")
    return Geometry(2, True, s)


@template("coated_sphere", "Sphere with a coating", "Axisymmetric",
          {"R": ("0.5[mm]", "core radius"), "tc": ("50[um]", "coating thickness")},
          "core, coating", "axis, surface, interface")
def _coated(p):
    R, Ro = p["R"], p["R"] + p["tc"]
    core = WorkPlane().MoveTo(0, -R).Arc(R, 180).Close().Face()
    core.name = "core"
    core.edges.name = "interface"
    shell = WorkPlane().MoveTo(0, -Ro).Arc(Ro, 180).Close().Face()
    shell.edges.name = "surface"
    shell = shell - core
    shell.faces.name = "coating"
    g = Glue([core, shell])
    for e in g.edges:
        if near(e.center.x, 0, Ro):
            e.name = "axis"
    return Geometry(2, True, g)


@template("hollow_cylinder", "Thick-walled cylinder", "Axisymmetric",
          {"Ri": ("0.05", "inner radius"), "Ro": ("0.1", "outer radius"), "H": ("0.05", "height")},
          "domain", "inner, outer, bottom, top")
def _hollow(p):
    s = rect(p["Ri"], 0, p["Ro"] - p["Ri"], p["H"])
    m = (p["Ri"] + p["Ro"]) / 2
    name_by(s, 2, [("inner", lambda c: near(c.x, p["Ri"], m)), ("outer", lambda c: near(c.x, p["Ro"], m)),
                   ("bottom", lambda c: near(c.y, 0, m)), ("top", lambda c: near(c.y, p["H"], m))])
    return Geometry(2, True, s)


@template("solenoid", "Coil around a core in air", "Axisymmetric",
          {"Rc": ("5[mm]", "core radius"), "Lc": ("40[mm]", "core length"), "gap": ("1[mm]", "core to coil gap"),
           "tw": ("4[mm]", "coil thickness"), "Lw": ("30[mm]", "coil length"), "Rb": ("120[mm]", "radius of the air")},
          "core, coil, air", "axis, outer, core_surface, coil_surface")
def _solenoid(p):
    core = rect(0, -p["Lc"] / 2, p["Rc"], p["Lc"], "core")
    coil = rect(p["Rc"] + p["gap"], -p["Lw"] / 2, p["tw"], p["Lw"], "coil")
    R = p["Rb"]
    for s, n in ((core, "core_surface"), (coil, "coil_surface")):
        s.edges.name = n
    air = WorkPlane().MoveTo(0, -R).Arc(R, 180).Close().Face()
    air.edges.name = "outer"
    air = air - core - coil
    air.faces.name = "air"
    g = Glue([core, coil, air])
    for e in g.edges:
        if near(e.center.x, 0, R):
            e.name = "axis"
    return Geometry(2, True, g)


# ---------------------------------------------------------------- 3D

@template("box", "Box", "3D", {"Lx": ("1", "length in x"), "Ly": ("1", "length in y"), "Lz": ("1", "length in z")},
          "domain", "left, right, front, back, bottom, top")
def _box(p):
    s = Box(Pnt(0, 0, 0), Pnt(p["Lx"], p["Ly"], p["Lz"]))
    s.solids.name = "domain"
    s.faces.name = ""
    return Geometry(3, shape=s)


@template("cylinder", "Cylinder", "3D", {"R": ("0.01", "radius"), "L": ("0.05", "length (along x)")},
          "domain", "inlet (x=0), outlet (x=L), wall")
def _cyl(p):
    s = Cylinder(Pnt(0, 0, 0), X, p["R"], p["L"])
    s.solids.name = "domain"
    s.faces.name = ""
    name_by(s, 3, [("inlet", lambda c: near(c.x, 0, p["L"])), ("outlet", lambda c: near(c.x, p["L"], p["L"]))], "wall")
    return Geometry(3, shape=s)


@template("sphere", "Sphere", "3D", {"R": ("0.01", "radius")}, "domain", "surface")
def _sphere(p):
    s = Sphere(Pnt(0, 0, 0), p["R"])
    s.solids.name, s.faces.name = "domain", "surface"
    return Geometry(3, shape=s)


@template("plate_holes_3d", "Plate with a row of holes", "3D",
          {"L": ("0.12", "length"), "W": ("0.04", "width"), "tk": ("0.01", "thickness"),
           "n": ("3", "number of holes"), "D": ("0.012", "hole diameter")},
          "domain", "left, right, front, back, bottom, top, holes")
def _plate3(p):
    s = Box(Pnt(0, 0, 0), Pnt(p["L"], p["W"], p["tk"]))
    s.faces.name = ""
    n = int(p["n"])
    for i in range(n):
        c = Cylinder(Pnt(p["L"] * (i + 0.5) / n, p["W"] / 2, -p["tk"]), Z, p["D"] / 2, 3 * p["tk"])
        c.faces.name = "holes"
        s = s - c
    s.solids.name = "domain"
    return Geometry(3, shape=s)


@template("pin_heat_sink", "Pin-fin heat sink", "3D",
          {"W": ("30[mm]", "base side"), "Hb": ("4[mm]", "base thickness"), "n": ("4", "pins per side"),
           "D": ("4[mm]", "pin diameter"), "Hp": ("15[mm]", "pin height")},
          "sink", "bottom, surface")
def _pins(p):
    W, Hb, n = p["W"], p["Hb"], int(p["n"])
    s = Box(Pnt(0, 0, 0), Pnt(W, W, Hb))
    for i in range(n):
        for j in range(n):
            s = s + Cylinder(Pnt(W * (i + 0.5) / n, W * (j + 0.5) / n, Hb / 2), Z, p["D"] / 2, Hb / 2 + p["Hp"])
    s.faces.name = ""
    name_by(s, 3, [("bottom", lambda c: near(c.z, 0, Hb))], "surface")
    s.solids.name = "sink"
    return Geometry(3, shape=s)


@template("pipe_tee", "Pipe tee", "3D",
          {"R": ("5[mm]", "main pipe radius"), "Rb": ("3[mm]", "branch radius"), "L": ("60[mm]", "main length"),
           "Lb": ("20[mm]", "branch length from the axis")},
          "fluid", "inlet (x=0), outlet (x=L), branch, wall")
def _tee(p):
    L = p["L"]
    s = Cylinder(Pnt(0, 0, 0), X, p["R"], L) + Cylinder(Pnt(L / 3, 0, 0), Y, p["Rb"], p["Lb"])
    s.faces.name = ""
    name_by(s, 3, [("inlet", lambda c: near(c.x, 0, L)), ("outlet", lambda c: near(c.x, L, L)),
                   ("branch", lambda c: near(c.y, p["Lb"], L))], "wall")
    s.solids.name = "fluid"
    return Geometry(3, shape=s)


@template("pipe_bend", "90 degree pipe bend", "3D",
          {"R": ("5[mm]", "pipe radius"), "Rb": ("20[mm]", "bend radius"), "L1": ("20[mm]", "straight inlet length"),
           "L2": ("30[mm]", "straight outlet length")},
          "fluid", "inlet, outlet, wall")
def _bend(p):
    from netgen.occ import ArcOfCircle, Segment
    R, Rb, L1, L2 = p["R"], p["Rb"], p["L1"], p["L2"]
    q = Rb * (1 - math.sqrt(0.5))
    path = Wire([Segment(Pnt(0, 0, 0), Pnt(L1, 0, 0)),
                 ArcOfCircle(Pnt(L1, 0, 0), Pnt(L1 + Rb * math.sqrt(0.5), q, 0), Pnt(L1 + Rb, Rb, 0)),
                 Segment(Pnt(L1 + Rb, Rb, 0), Pnt(L1 + Rb, Rb + L2, 0))])
    prof = WorkPlane(Axes(Pnt(0, 0, 0), X, Y)).Circle(R).Face()
    s = Pipe(path, prof)
    s.faces.name = ""
    name_by(s, 3, [("inlet", lambda c: near(c.x, 0, L1) and abs(c.y) < R * .1),
                   ("outlet", lambda c: near(c.y, Rb + L2, L2))], "wall")
    s.solids.name = "fluid"
    return Geometry(3, shape=s)


# ---------------------------------------------------------------- shape lists

PRIMITIVES = {
    2: {"rectangle": {"x": "0", "y": "0", "w": "1", "h": "1"}, "circle": {"x": "0", "y": "0", "r": "0.5"},
        "ellipse": {"x": "0", "y": "0", "rx": "0.5", "ry": "0.25"}, "polygon": {"points": [["0", "0"], ["1", "0"], ["0", "1"]]}},
    3: {"box": {"x": "0", "y": "0", "z": "0", "lx": "1", "ly": "1", "lz": "1"},
        "cylinder": {"x": "0", "y": "0", "z": "0", "r": "0.5", "l": "1", "axis": "z"},
        "sphere": {"x": "0", "y": "0", "z": "0", "r": "0.5"}},
}


def _primitive(kind, dim, v, spec):
    if dim == 2:
        if kind == "rectangle":
            return WorkPlane().MoveTo(v("x", 0), v("y", 0)).Rectangle(v("w"), v("h")).Face()
        if kind == "circle":
            return WorkPlane().MoveTo(v("x", 0), v("y", 0)).Circle(v("r")).Face()
        if kind == "ellipse":
            rx, ry = v("rx"), v("ry")
            wp = WorkPlane().MoveTo(v("x", 0), v("y", 0))
            if rx < ry:
                wp = wp.Rotate(90)
            return wp.Ellipse(max(rx, ry), min(rx, ry)).Face()
        if kind == "polygon":
            pts = [(v.ev(a), v.ev(b)) for a, b in spec["points"]]
            if sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:] + pts[:1])) < 0:
                pts.reverse()                   # a face drawn clockwise points down, and Netgen cannot mesh it
            wp = WorkPlane().MoveTo(*pts[0])
            for q in pts[1:]:
                wp = wp.LineTo(*q)
            return wp.Close().Face()
    else:
        o = Pnt(v("x", 0), v("y", 0), v("z", 0))
        if kind == "box":
            return Box(o, Pnt(o.x + v("lx"), o.y + v("ly"), o.z + v("lz")))
        if kind == "cylinder":
            ax = {"x": X, "y": Y, "z": Z}[spec.get("axis", "z")]
            return Cylinder(o, ax, v("r"), v("l"))
        if kind == "sphere":
            return Sphere(o, v("r"))
    raise ExprError(f"unknown {dim}D shape '{kind}' (use {', '.join(PRIMITIVES[dim])})")


COUNTS = {"n", "nx", "ny", "stagger", "area"}      # template inputs that are not lengths


def _unit_for(lengths) -> float:
    big = max((abs(v) for v in lengths), default=1.0)
    return 10.0 ** math.floor(math.log10(big)) if big > 0 else 1.0


def _shape_lengths(shapes, table):
    for item in shapes:
        for k, e in item.items():
            if k in ("x", "y", "z", "w", "h", "r", "rx", "ry", "lx", "ly", "lz", "l"):
                yield numeric(e, table)
            elif k == "points":
                for a, b in e:
                    yield numeric(a, table)
                    yield numeric(b, table)


def build_shapes(spec, table) -> Geometry:
    """Shape list. Each entry: ``kind``, sizes, ``op`` (add, cut or embed), ``domain``, ``boundary``
    and optional ``repeat: {nx, ny, nz, dx, dy, dz}``. ``embed`` puts a new material region inside
    what is already there. ``select`` names boundaries by a test, e.g. ``{"inlet": "x<1e-6"}``."""
    dim, axi = int(spec.get("dim", 2)), bool(spec.get("axisymmetric", False))
    regions: list[tuple[str, object]] = []
    unit = _unit_for(_shape_lengths(spec["shapes"], table))

    for item in spec["shapes"]:
        def v(key, default=None, _it=item):
            if key not in _it and default is None:
                raise ExprError(f"shape '{_it.get('kind')}' needs a value for '{key}'")
            val = v.ev(_it.get(key, default))
            if key not in ("x", "y", "z") and not val > 0:      # the CAD kernel can crash on such a size
                raise ExprError(f"shape '{_it.get('kind')}': '{key}' must be larger than zero (it is {val * unit:g})")
            return val
        v.ev = lambda e: numeric(e, table) / unit
        rep = {k: numeric(e, table) for k, e in (item.get("repeat") or {}).items()}
        counts = [int(round(rep.get(k, 1))) for k in ("nx", "ny", "nz")]
        steps = [rep.get(k, 0.0) / unit for k in ("dx", "dy", "dz")]
        base = _primitive(item["kind"], dim, v, item)
        for e in _entities(base, dim):
            e.name = item.get("boundary") or ""
        op, dom = item.get("op", "add"), item.get("domain", "domain")
        for i in range(counts[0]):
            for j in range(counts[1]):
                for k in range(counts[2] if dim == 3 else 1):
                    s = base.Move(Vec(i * steps[0], j * steps[1], k * steps[2]))
                    if op == "cut":
                        regions = [(n, r - s) for n, r in regions]
                    elif op == "add":
                        for idx, (n, r) in enumerate(regions):
                            if n == dom:
                                regions[idx] = (n, r + s)
                                break
                        else:
                            regions.append((dom, s))
                    elif op == "embed":
                        regions = [(n, r - s) for n, r in regions]
                        for idx, (n, r) in enumerate(regions):
                            if n == dom:
                                regions[idx] = (n, Glue([r, s]))
                                break
                        else:
                            regions.append((dom, s))
                    else:
                        raise ExprError(f"unknown operation '{op}' (use add, cut or embed)")
    parts = []
    for n, r in regions:
        sub = r.faces if dim == 2 else r.solids
        if len(sub) == 0:
            continue
        sub.name = n
        parts.append(r)
    if not parts:
        raise ExprError("the shape list leaves nothing to solve on")
    shape = Glue(parts) if len(parts) > 1 else parts[0]
    g = Geometry(dim, axi, shape, unit=unit)
    name_sides(shape, dim, axi)
    axes = ("r", "z") if axi else ("x", "y", "z")
    for nm, rule in (spec.get("select") or {}).items():
        hits = 0
        for e in _entities(shape, dim):
            c = dict(zip(axes, (e.center.x * unit, e.center.y * unit, e.center.z * unit)))
            if evaluate(rule, lambda s: c[s] if s in c else numeric(s, table)):
                e.name = nm
                hits += 1
        if not hits:
            raise ExprError(f"the selection '{nm}' ({rule}) matches no boundary")
    return g


def build_geometry(spec: dict, parameters: dict | None = None) -> Geometry:
    """Build from a model's ``geometry`` section. Model parameters may be used in dimensions."""
    parameters = parameters or {}
    if "template" in spec:
        t = TEMPLATES.get(spec["template"])
        if t is None:
            raise ExprError(f"no geometry template '{spec['template']}' ({', '.join(TEMPLATES)})")
        given = spec.get("params") or {}
        extra = set(given) - set(t.params)
        if extra:
            raise ExprError(f"'{t.name}' has no dimension {', '.join(sorted(extra))} (it has {', '.join(t.params)})")
        table = {**parameters, **{k: given.get(k, d) for k, (d, _) in t.params.items()}}
        # a dimension given as its own name means the model parameter of that name
        for k in t.params:
            if isinstance(table[k], str) and table[k].strip() == k:
                if k not in parameters:
                    raise ExprError(f"dimension '{k}' refers to a model parameter that does not exist")
                table[k] = parameters[k]
        p = {k: numeric(k, table) for k in t.params}
        for k, val in p.items():
            if val < 0:
                raise ExprError(f"dimension '{k}' is negative ({val:g})")
            if val == 0 and t.group == "3D" and k not in COUNTS:   # the CAD kernel can crash on this
                raise ExprError(f"dimension '{k}' must be larger than zero")
        unit = _unit_for(v for k, v in p.items() if k not in COUNTS)
        g = t.build({k: v if k in COUNTS else v / unit for k, v in p.items()})
        g.unit = unit
        if g.dim > 1:
            name_sides(g.shape, g.dim, g.axisymmetric)
        g.params, g.label = p, t.label
    elif "shapes" in spec:
        table = {**parameters, **(spec.get("params") or {})}
        g = build_shapes(spec, table)
        g.params = {k: numeric(k, table) for k in (spec.get("params") or {})}
        g.label = "Shape list"
    elif "step" in spec:
        scale = numeric(spec.get("scale", 1e-3), parameters)
        shape = OCCGeometry(str(spec["step"])).shape
        for i, s in enumerate(shape.solids):
            s.name = s.name or ("domain" if len(shape.solids) == 1 else f"domain{i + 1}")
        for i, f in enumerate(shape.faces):
            f.name = f.name or f"face{i + 1}"
        g = Geometry(3, False, shape, label="STEP file", unit=scale)
    else:
        raise ExprError("the geometry needs a 'template', a 'shapes' list or a 'step' file")
    if g.dim == 1 and spec.get("axisymmetric"):
        raise ExprError("1D axisymmetric models are not supported; use a thin 2D axisymmetric strip")
    if any(k <= 0 for k, _ in g.segments):
        raise ExprError("a layer has zero thickness")
    return g


def generate_mesh(g: Geometry, mesh: dict | None = None, table: dict | None = None, curve: int = 2,
                  wanted: dict | None = None):
    """Mesh a geometry. ``mesh``: ``h`` (largest element), ``refine`` ({region name: element size}),
    ``grading`` (0-1, smaller is smoother), ``uniform_refinements``. ``wanted`` gives sizes in metres per domain
    where the user set none (1D)."""
    import ngsolve as ng
    mesh = mesh or {}
    table = {**(table or {}), **g.params}
    h = numeric(mesh["h"], table) / g.unit if mesh.get("h") else None
    refine = {k: numeric(v, table) / g.unit for k, v in (mesh.get("refine") or {}).items()}
    known = set(g.domains()) | set(g.boundaries())
    for k in refine:
        if k not in known:
            raise ExprError(f"mesh refinement names '{k}', which is not a region ({', '.join(sorted(known))})")
    if g.dim == 1:
        m = _mesh_1d(g, h or g.size / g.unit / 100, {**{k: v / g.unit for k, v in (wanted or {}).items()}, **refine})
    else:
        auto = h is None
        h = h or g.size / g.unit / (25 if g.dim == 2 else 10)
        for e in _entities(g.shape, g.dim):
            e.maxh = refine.get(e.name, 1e99)
        for s in (g.shape.faces if g.dim == 2 else g.shape.solids):
            if s.name in refine:
                s.maxh = refine[s.name]
            elif auto:      # keep several elements across thin parts: 2 area/perimeter is their thickness
                size = (2 * s.mass / sum(e.mass for e in s.edges) / 4 if g.dim == 2
                        else 2 * s.mass / sum(f.mass for f in s.faces) / 1.5)
                s.maxh = min(h, size)
        geo = OCCGeometry(g.shape, dim=g.dim)
        m = ng.Mesh(geo.GenerateMesh(maxh=h, grading=float(mesh.get("grading", 0.25))))
        for _ in range(int(mesh.get("uniform_refinements", 0))):
            m.Refine()
        if curve > 1:
            m.Curve(curve)
    return m


def _graded(length, h, h_left, h_right, growth=1.3):
    """Node positions on [0, length]: size ``h`` inside, smaller sizes at the ends growing back to ``h``."""
    n = max(2, math.ceil(length / h - 1e-9))
    if h_left >= h and h_right >= h:
        return [length * i / n for i in range(n + 1)]

    def ramp(h0):
        out, step, pos = [], min(h0, h), 0.0
        while step < h and pos + step < length / 2:
            pos += step
            out.append(pos)
            step *= growth
        return out
    left, right = ramp(h_left), [length - v for v in ramp(h_right)][::-1]
    a, b = (left[-1] if left else 0.0), (right[0] if right else length)
    k = max(1, math.ceil((b - a) / h - 1e-9))
    mid = [a + (b - a) * i / k for i in range(1, k)]
    return [0.0] + left + mid + right + [length]


def _mesh_1d(g, h, refine):
    import ngsolve as ng
    from netgen.meshing import Element0D, Element1D, Mesh as NMesh, MeshPoint, Pnt as MP
    m = NMesh(dim=1)
    names = [n for _, n in g.segments]
    regs = {n: m.AddRegion(n, dim=1) for n in dict.fromkeys(names)}
    x, last = 0.0, m.Add(MeshPoint(MP(0, 0, 0)))
    ends = [last]
    bnames = g.boundaries()
    for k, (length, nm) in enumerate(g.segments):
        hs = refine.get(nm, h)
        ends_h = [refine.get(bnames[k], hs), refine.get(bnames[k + 1], hs)]
        for s in _graded(length, hs, *ends_h)[1:]:
            p = m.Add(MeshPoint(MP(x + s, 0, 0)))
            m.Add(Element1D([last, p], index=regs[nm]))
            last = p
        x += length
        ends.append(last)
    for nm, p in zip(g.boundaries(), ends):
        m.Add(Element0D(p, index=m.AddRegion(nm, dim=0)))
    return ng.Mesh(m)
