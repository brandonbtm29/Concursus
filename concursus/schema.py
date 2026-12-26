"""Settings of every part of a model file that is not a physics module, as lists of ``Param``.

The desktop window builds its forms from these lists and ``validate`` takes its known keys from them, so
they follow what the code reads: ``model`` (top level), ``geometry`` (shape and mesh), ``solver`` (study),
``results`` (outputs), ``plots`` (plots) and ``sweep`` (sweeps). ``backend`` is left out on purpose:
there is one backend, so it is not a choice a user makes.
"""
from __future__ import annotations

from .geometry import COUNTS, PRIMITIVES, TEMPLATES
from .materials import LIBRARY
from .physics import PHYSICS
from .physics.base import BC, Param  # noqa: F401  (BC is what bc_types returns)

# Keys that hold further entries of the file (each with its own settings list) and not one setting.
STRUCTURE = {"geometry": ("params", "shapes", "select"), "physics": ("type", "boundaries"), "study": ("steps",),
             "sweep": ("parameters",)}

TOP = [
    Param("name", "Model name", "Untitled model", "", "shown in the window title and in saved results",
          kind="text", optional=True),
    Param("notes", "Notes", "", "", "what the model is for, in your own words", kind="long", optional=True),
    Param("order", "Element order", 2, "", "2, or 3 for more accuracy on the same mesh at a higher cost", kind="int"),
    Param("T_ref", "Reference temperature", "293.15", "K",
          "the temperature wherever heat transfer is not solved, and the starting temperature where it is"),
    Param("thickness", "Thickness", "1", "m",
          "depth of a 2D model that is not axisymmetric (totals are per metre when left out), "
          "or the cross-section area of a 1D model in m2", optional=True),
]

GEOMETRY = [
    Param("template", "Shape template", "rectangle", "", "a ready-made shape with named dimensions", kind="choice",
          choices=tuple(TEMPLATES), optional=True),
    Param("dim", "Dimensions of a shape list", 2, "", "2 or 3, for a shape drawn from a list of shapes", kind="int",
          optional=True),
    Param("axisymmetric", "Axisymmetric", False, "", "a shape list drawn in the r-z half plane, with the axis at r = 0",
          kind="flag", optional=True),
    Param("step", "STEP file", "", "", "path of a CAD file to use as the shape", kind="text", optional=True),
    Param("scale", "STEP file unit", "1e-3", "m", "metres per unit of length in the STEP file", optional=True),
]

MESH = [
    Param("h", "Largest element size", "", "m", "leave blank to have a size picked from the shape", optional=True),
    Param("refine", "Finer size in regions", {}, "m", "element size per domain or boundary name", kind="table",
          optional=True),
    Param("grading", "Grading", 0.25, "", "between 0 and 1: smaller lets elements grow more slowly away from fine regions",
          optional=True),
    Param("uniform_refinements", "Uniform refinements", 0, "", "split every element this many times after meshing",
          kind="int", optional=True),
]

STUDY_TYPES = {"stationary": "Steady state", "transient": "Time-dependent", "modes": "Vibration modes"}

_STEP_PHYSICS = Param("physics", "Physics solved", "", "",
                      "names or types of the physics solved in this step, all of them when blank; the others stay "
                      "as the step before left them", kind="names", optional=True)
_STUDY = {
    "stationary": [
        _STEP_PHYSICS,
        Param("ramp", "Ramp of a parameter", {}, "",
              "one parameter with a list of values to walk through before its own value, for a hard problem",
              kind="table", optional=True),
    ],
    "transient": [
        Param("t_end", "End time", "1", "s", "units are allowed, e.g. 2[h]"),
        Param("n_out", "Stored times", 20, "", "how many evenly spaced times are stored for plots and outputs",
              kind="int"),
        Param("times", "Stored times, listed", "", "s", "the times to store, in place of an end time and a count",
              kind="vector", optional=True),
        Param("tol", "Error allowed per step", 1e-4, "", "relative to the size of each field; halve it and compare "
              "when a number matters"),
        Param("dt_max", "Largest time step", "", "s", "blank allows a twentieth of the end time", optional=True),
        Param("dt", "Fixed time step", "", "s", "switches the automatic step size off", optional=True),
        Param("dt_first", "First time step", "", "s", "blank starts at a hundred-thousandth of the end time, or earlier when a material relaxes",
              optional=True),
        Param("smooth_start", "Apply boundary values before the first step", False, "",
              "for boundary values that do not match the starting values", kind="flag", optional=True),
        _STEP_PHYSICS,
    ],
    "modes": [
        Param("n", "Number of modes", 6, "", "the lowest natural frequencies of the solid mechanics module", kind="int"),
    ],
}


def study_params(type="stationary"):
    """Settings of a study, or of one step of a multi-step study, of the given type."""
    kind = Param("type", "Study type", "stationary", "", "what is solved for", kind="choice", choices=tuple(STUDY_TYPES))
    return [kind] + list(_STUDY.get(type, []))


OUTPUT_KINDS = {"average": "Average", "integral": "Integral", "max": "Largest value", "min": "Smallest value",
                "point": "Value at a point", "inflow": "Total entering through a boundary",
                "formula": "Formula of other outputs"}

_OUT_EXPR = {"inflow": ("Field", "a solved field: T gives W, a species mol/s, V gives A, a velocity or displacement "
                                 "the force in N", "name"),
             "formula": ("Formula", "a formula of earlier outputs and parameters, e.g. heat_W/T_max", "expr")}
_OUT_ON = {"average": ("a domain or boundary; the whole model when blank", True),
           "integral": ("a domain or boundary; the whole model when blank", True),
           "max": ("a domain or boundary; the whole model when blank", True),
           "min": ("a domain or boundary; the whole model when blank", True),
           "inflow": ("the boundary the total crosses", False)}


def output_params(kind="average"):
    """Settings of one named output of the given kind."""
    label, help, how = _OUT_EXPR.get(kind, ("Quantity", "a field or any expression of fields, e.g. T-273.15", "expr"))
    out = [Param("kind", "Kind of output", "average", "", "how one number is taken from the solution", kind="choice",
                 choices=tuple(OUTPUT_KINDS)),
           Param("expr", label, "", "", help, kind=how)]
    if kind in _OUT_ON:
        out.append(Param("on", "Where", "", "", _OUT_ON[kind][0], kind="name", optional=_OUT_ON[kind][1]))
    if kind == "point":
        out.append(Param("at", "Point", "", "m", "one coordinate in 1D, two in 2D, three in 3D", kind="vector"))
    out.append(Param("history", "Follow over time", True, "",
                     "record the value at every time step of a time-dependent run", kind="flag", optional=True))
    return out


# every key an output may carry, whatever its kind
OUTPUT = [output_params("average")[0], output_params("average")[1],
          Param("on", "Where", "", "", "a domain or boundary", kind="name", optional=True),
          Param("at", "Point", "", "m", "for the point kind, one coordinate in 1D, two in 2D, three in 3D", kind="vector",
                optional=True),
          output_params("average")[-1]]

PLOT_KINDS = {"auto": "Automatic for the model", "field": "Heat map (2D)", "profile": "Profile along a line",
              "history": "Outputs over time", "slice": "Slice (3D)", "surface": "Surface (3D)",
              "geometry": "Shape with its names", "point": "Value at a point over time"}

_EXPR = Param("expr", "Quantity", "", "", "a field or any expression of fields, e.g. T or sqrt(u^2+v^2)")
_TIME = Param("time", "Stored time", "", "", "number of the stored time, counted from 0; blank is the last one, "
              "and a profile then shows a spread of times", kind="int", optional=True)
_ANIMATE = Param("animate", "Save as an animation", False, "", "a run then saves a GIF over all stored times",
                 kind="flag", optional=True)
_CMAP = Param("cmap", "Colour map", "", "", "a Matplotlib name such as viridis, inferno or coolwarm", kind="text",
              optional=True)
_VMIN = Param("vmin", "Lowest colour value", "", "", "blank fits the values shown", optional=True)
_VMAX = Param("vmax", "Highest colour value", "", "", "blank fits the values shown", optional=True)
_LEVELS = Param("levels", "Contour lines", 0, "", "how many contour lines to draw; 0 for none", kind="int", optional=True)
_FIELD = [
    _LEVELS,
    Param("streamlines", "Streamlines", "", "", "two expressions for the direction, e.g. [u, v]", kind="vector",
          optional=True),
    Param("arrows", "Arrows", "", "", "two expressions for the direction, e.g. [u, v]", kind="vector", optional=True),
    Param("deform", "Deformed shape", "", "", "displacement names and a scale, e.g. [ux, uy, 50]; no scale picks one",
          kind="vector", optional=True),
    Param("mesh", "Draw the mesh", False, "", "lines of the mesh over the colours", kind="flag", optional=True),
    Param("mirror", "Show both halves", True, "", "an axisymmetric section mirrored across its axis", kind="flag",
          optional=True),
    Param("region", "Region", "", "", "one domain to show; all of them when blank", kind="name", optional=True),
    _CMAP, _VMIN, _VMAX,
]
_PROFILE = [
    Param("start", "Line start", "", "m", "coordinates of the first point; blank uses a corner of the bounding box",
          kind="vector", optional=True),
    Param("end", "Line end", "", "m", "coordinates of the last point; blank uses the opposite corner", kind="vector",
          optional=True),
    Param("times", "Stored times", "", "", "numbers of the stored times to draw, counted from 0", kind="vector",
          optional=True),
]
_SURFACE = Param("deform", "Deformed shape", "", "", "displacement names and a scale, e.g. [ux, uy, uz, 50]",
                 kind="vector", optional=True)
_PLOT = {
    "field": [_EXPR, *_FIELD, _TIME, _ANIMATE],
    "profile": [_EXPR, *_PROFILE, _TIME, _ANIMATE],
    "history": [
        Param("names", "Outputs", "", "", "names of the outputs to draw; all of them when blank", kind="names",
              optional=True),
        Param("expr", "One output", "", "", "one output name, in place of a list", kind="name", optional=True),
        Param("normalise", "Scale each curve to 1", False, "", "divides each curve by its largest value", kind="flag",
              optional=True),
    ],
    "slice": [
        _EXPR,
        Param("normal", "Perpendicular to", "z", "", "the axis the cut is perpendicular to", kind="choice",
              choices=("x", "y", "z")),
        Param("position", "Position", "", "m", "where the cut sits along that axis; blank is the middle", optional=True),
        _LEVELS, _CMAP, _VMIN, _VMAX, _TIME, _ANIMATE,
    ],
    "surface": [_EXPR, _SURFACE, _CMAP, _VMIN, _VMAX, _TIME, _ANIMATE],
    "geometry": [Param("expr", "Quantity", "", "", "not used for a picture of the shape", optional=True)],
    "point": [_EXPR, Param("at", "Point", "", "m", "one coordinate in 1D, two in 2D, three in 3D", kind="vector")],
}
# automatic means a profile in 1D, a heat map in 2D and a surface in 3D, so it takes the settings of all three
_PLOT["auto"] = [_EXPR, *_FIELD, *_PROFILE, _TIME, _ANIMATE]


def plot_params(kind="auto"):
    """Settings of one plot of the given kind: the kind's own, then the ones every plot has."""
    common = [
        Param("kind", "Kind of plot", "auto", "", "automatic gives a profile in 1D, a heat map in 2D, a surface in 3D",
              kind="choice", choices=tuple(PLOT_KINDS)),
        Param("title", "Title", "", "", "replaces the title written above the picture", kind="text", optional=True),
        Param("file", "File name", "", "", "name of the picture a run saves, without the ending", kind="text",
              optional=True),
        Param("show", "Show in the window", True, "", "untick to keep the view in the file without drawing it",
              kind="flag", optional=True),
    ]
    return [common[0]] + list(_PLOT.get(kind, [_EXPR])) + common[1:]


SWEEP = [
    Param("combine", "Combine the values", "all", "",
          "all runs every combination; paired takes the lists together row by row, so they need equal lengths",
          kind="choice", choices=("all", "paired")),
    Param("keep", "Keep every run", False, "", "keep each run's full result in the campaign, not only its outputs",
          kind="flag", optional=True),
]

_PROPERTIES = (("k", "Thermal conductivity", "W/(m K)"), ("rho", "Density", "kg/m3"), ("cp", "Heat capacity", "J/(kg K)"),
               ("mu", "Viscosity", "Pa s"), ("sigma", "Electrical conductivity", "S/m"),
               ("eps_r", "Relative permittivity", ""),
               ("eps_loss", "Loss factor eps'' at the working frequency", ""), ("mu_r", "Relative permeability", ""),
               ("E", "Young's modulus", "Pa"), ("nu", "Poisson's ratio", ""),
               ("alpha", "Thermal expansion, linear", "1/K"), ("beta", "Thermal expansion of a fluid, by volume", "1/K"),
               ("mu_a", "Absorption of light, base e", "1/m"), ("mu_s", "Reduced scattering of light", "1/m"))
MATERIAL = [Param("base", "Library material", "", "", "start from this material and change single properties below",
                  kind="choice", choices=tuple(LIBRARY), optional=True)] + [
    Param(key, label, "", unit, f"used in expressions as mat.{key}; may depend on T", optional=True)
    for key, label, unit in _PROPERTIES]

PHYSICS_COMMON = [
    Param("domains", "Domains", "", "", "where this physics is solved; every domain when blank", kind="names",
          optional=True),
    Param("name", "Name", "", "", "a name of your own for study steps to refer to; the type when blank", kind="text",
          optional=True),
    Param("order", "Element order", "", "", "for this physics only; the model's order when blank", kind="int",
          optional=True),
    Param("initial", "Starting values", {}, "", "a value per field, e.g. T: 300; time-dependent runs start from these",
          kind="table", optional=True),
    Param("per_domain", "Settings per domain", {}, "", "settings that differ in one domain, e.g. chip: {Q: 1e6}",
          kind="table", optional=True),
]


def geometry_params(template):
    """The dimensions of a shape template. Nothing for a name that is not a template."""
    t = TEMPLATES.get(template)
    out = []
    for key, (default, meaning) in (t.params if t else {}).items():
        unit = "m2" if key == "area" else "" if key in COUNTS else "m"
        worded = meaning[:1].isalpha()                  # a meaning that starts with a value explains, it does not name
        out.append(Param(key, meaning[:1].upper() + meaning[1:] if worded else key.capitalize(), default, unit,
                         f"used in expressions as {key}, a number, an expression or a parameter name" if worded else meaning,
                         kind="int" if key in COUNTS and key != "area" else "expr"))
    return out


def shape_params(kind="rectangle", dim=2):
    """Settings of one entry of a shape list."""
    sizes = PRIMITIVES.get(dim, {}).get(kind, {})
    out = [Param("kind", "Shape", "rectangle" if dim == 2 else "box", "", "the primitive to draw", kind="choice",
                 choices=tuple(PRIMITIVES.get(dim, {})))]
    for key, default in sizes.items():
        if key == "axis":
            out.append(Param(key, "Axis", default, "", "the axis the cylinder runs along", kind="choice",
                             choices=("x", "y", "z")))
        elif key == "points":
            out.append(Param(key, "Corner points", default, "m", "the corners in order, each as [x, y]", kind="vector"))
        else:
            out.append(Param(key, _SIZES.get(key, key), default, "m", "a number, an expression or a parameter name",
                             optional=key in ("x", "y", "z")))
    return out + [
        Param("op", "Operation", "add", "", "add to the shape, cut out of it, or embed as a new region inside it",
              kind="choice", choices=("add", "cut", "embed")),
        Param("domain", "Domain name", "domain", "", "the name physics and materials refer to", kind="text"),
        Param("boundary", "Boundary name", "", "", "a name for the edges or faces of this shape", kind="text",
              optional=True),
        Param("repeat", "Repeat pattern", {}, "", "counts nx, ny, nz and steps dx, dy, dz in metres", kind="table",
              optional=True),
    ]


_SIZES = {"x": "Position x", "y": "Position y", "z": "Position z", "w": "Width", "h": "Height", "r": "Radius",
          "rx": "Radius along x", "ry": "Radius along y", "lx": "Length in x", "ly": "Length in y",
          "lz": "Length in z", "l": "Length"}


def physics_params(type):
    """Settings of a physics module: its own, then the ones every module has. Nothing for an unknown type."""
    return list(PHYSICS[type].params) + PHYSICS_COMMON if type in PHYSICS else []


def bc_types(type):
    """The boundary conditions a physics module offers, as ``BC`` objects. Nothing for an unknown type."""
    return list(PHYSICS[type].bcs) if type in PHYSICS else []


def keys(params):
    """The setting names of a list of Params."""
    return [p.name for p in params]
