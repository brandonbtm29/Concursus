"""The model: a plain description (dict or YAML) of geometry, materials, physics and studies.

Nothing here knows how the equations are solved; ``solver`` turns a model into numbers with a
chosen backend. The same dictionary is what the desktop window edits and what is saved to disk.
"""
from __future__ import annotations

import copy
import math
import threading
from pathlib import Path

import yaml

from . import dimensions, linear
from .expr import ExprError, numeric
from .geometry import build_geometry, generate_mesh
from .materials import lookup
from .physics import PHYSICS

# The CAD kernel and the mesher are not safe to use from two threads at once. The desktop window meshes away
# from its own thread, so every shape build and every meshing goes through this one lock.
KERNEL = threading.RLock()

TOP_KEYS = {"name", "notes", "geometry", "mesh", "parameters", "materials", "physics", "study", "outputs", "T_ref",
            "thickness", "order", "backend", "plots", "sweeps", "solver"}


SOLVED = TOP_KEYS - {"plots", "sweeps"}         # the sections that decide the answer of a run


class Model:
    def __init__(self, spec: dict, geometry=None, check_units=True):
        """``geometry`` may hand in the shape already built from this spec, to save building it again. A unit that
        cannot fit its setting is refused before anything is built, unless ``check_units`` is off."""
        spec = copy.deepcopy(spec)
        extra = set(spec) - TOP_KEYS
        if extra:
            raise ExprError(f"unknown section {', '.join(sorted(extra))} (use {', '.join(sorted(TOP_KEYS))})")
        self.spec = spec
        self.name = spec.get("name", "Untitled model")
        self.parameters = dict(spec.get("parameters") or {})
        clash = {"t", "x", "y", "z", "r"} & (set(self.parameters) | set((spec.get("geometry") or {}).get("params") or {}))
        if clash:
            raise ExprError(f"the name {', '.join(sorted(clash))} is taken (time or a coordinate): "
                            "give the parameter another name")
        self.order = int(spec.get("order", 2))
        linear.settings(spec.get("solver"))         # checked here so that `concursus check` reports mistakes
        self.T_ref = spec.get("T_ref", 293.15)
        if check_units:
            dimensions.refuse(spec, under=("geometry",))        # 25[kg] for a width would be a shape of 25 m
        with KERNEL:
            self.geometry = geometry or build_geometry(spec.get("geometry") or {"template": "rectangle"}, self.parameters)
        self.dim, self.axisymmetric = self.geometry.dim, self.geometry.axisymmetric
        self.axes = ("r", "z") if self.axisymmetric else ("x", "y", "z")[: self.dim]
        area = self.geometry.params.get("area", 1.0) if self.dim == 1 else 1.0
        self.thickness = numeric(spec.get("thickness", area), self.table)
        doms = self.geometry.domains()
        mats = spec.get("materials") or {}
        if isinstance(mats, str):
            mats = {d: mats for d in doms}
        for d in mats:
            if d not in doms and d != "all":
                raise ExprError(f"materials name '{d}', which is not a domain ({', '.join(doms)})")
        self.materials = {d: lookup(mats.get(d, mats.get("all"))) for d in doms}
        self.physics, self.fields = [], {}
        self.fields_declared: set = set()
        for ps in spec.get("physics") or []:
            if ps.get("type") not in PHYSICS:
                raise ExprError(f"no physics '{ps.get('type')}' (use {', '.join(PHYSICS)})")
            ph = PHYSICS[ps["type"]](ps, self)
            for d in ph.domains:
                if d not in doms:
                    raise ExprError(f"{ph.label}: '{d}' is not a domain ({', '.join(doms)})")
            self.physics.append(ph)
        self._mesh = None
        self._facts = {}
        bnds = self.geometry.boundaries()
        for ph in self.physics:
            for b in ph.conditions:
                if b not in bnds:
                    raise ExprError(f"{ph.label}: '{b}' is not a boundary ({', '.join(bnds)})")
            for f in ph.fields():
                if f.name in self.fields:
                    raise ExprError(f"two modules both solve for '{f.name}'")
                if f.name in self.parameters:
                    raise ExprError(f"'{f.name}' is both a parameter and a solved field")
                self.fields[f.name] = f
                self.fields_declared.add(f.name)
        if check_units:
            dimensions.refuse(spec, self, SOLVED)

    # ---- files
    @classmethod
    def load(cls, path):
        return cls(load_spec(path))

    def save(self, path):
        Path(path).write_text(yaml.safe_dump(self.spec, sort_keys=False, allow_unicode=True), encoding="utf-8")

    @property
    def table(self):
        """Names usable where a plain number is needed."""
        return {**self.parameters, **self.geometry.params}

    def number(self, text):
        return numeric(text, self.table)

    # ---- mesh and facts about it
    @property
    def mesh(self):
        with KERNEL:
            if self._mesh is None:
                self._mesh = generate_mesh(self.geometry, self.spec.get("mesh"), self.table,
                                           curve=max(2, self.order), wanted=self._wanted())
        return self._mesh

    def _wanted(self):
        """Element sizes that the physics ask for, {domain: m}, where the user leaves the mesh to the program (1D)."""
        mesh = self.spec.get("mesh") or {}
        if self.dim != 1 or mesh.get("h"):
            return {}
        usual, out = self.geometry.size / 100, {}
        for d in self.geometry.domains():
            asked = [s for s in (ph.element_size(d) for ph in self.physics if d in ph.domains) if s]
            if asked and min(asked) < usual:
                out[d] = min(asked)
        return out

    def element_sizes(self):
        """The largest element in each domain of a 1D model, {domain: m}, without meshing."""
        mesh = self.spec.get("mesh") or {}
        h = self.number(mesh["h"]) if mesh.get("h") else self.geometry.size / 100
        out = {**{d: h for d in self.geometry.domains()}, **self._wanted()}
        out.update({k: self.number(v) for k, v in (mesh.get("refine") or {}).items() if k in out})
        thick = {d: max(s for s, n in self.geometry.segments if n == d) * self.geometry.unit for d in out}
        return {d: min(s, thick[d] / 2) for d, s in out.items()}

    def _boundary_facts(self, name):
        """Points, outward normals and neighbouring domains of a boundary (mesh units)."""
        if name in self._facts:
            return self._facts[name]
        import ngsolve as ng
        import numpy as np
        m = self.mesh
        pts, normals, doms, outer = [], [], [], True
        for el in m.Boundaries(name).Elements():
            P = np.array([m[v].point for v in el.vertices], float).reshape(len(el.vertices), -1)
            pts.append(P)
            if self.dim == 1:
                vols = [e for e in m.Elements(ng.VOL) if el.vertices[0] in e.vertices]
            else:
                facet = el.edges[0] if self.dim == 2 else el.faces[0]
                vols = [m[ng.ElementId(ng.VOL, e.nr)] for e in m[facet].elements]
            here = []
            for ve in vols:
                c = np.mean([m[v].point for v in ve.vertices], axis=0).reshape(-1)
                if self.dim == 1:
                    n = np.array([1.0])
                elif self.dim == 2:
                    t = P[1] - P[0]
                    n = np.array([t[1], -t[0]])
                else:
                    n = np.cross(P[1] - P[0], P[2] - P[0])
                n = n / np.linalg.norm(n)
                here.append((ve.mat, n if np.dot(P.mean(0) - c, n) > 0 else -n))
            doms.append([d for d, _ in here])
            normals.append(here)
        self._facts[name] = dict(points=pts, normals=normals, domains=doms)
        return self._facts[name]

    def boundary_domains(self, name):
        return sorted({d for ds in self._boundary_facts(name)["domains"] for d in ds})

    def outer_boundaries(self, domains):
        """Boundaries with one of ``domains`` on one side only. Parts of a boundary that touch none of them do not
        count: "interface" is the name of every inner boundary nobody named."""
        out = []
        for b in self.geometry.boundaries():
            ds = self._boundary_facts(b)["domains"]
            if {sum(d in domains for d in e) for e in ds} - {0} == {1}:
                out.append(b)
        return out

    def side_domain(self, boundary, domains):
        """The domain whose material and outward normal a condition on ``boundary`` uses."""
        near = [d for d in self.boundary_domains(boundary) if d in domains]
        if not near:
            raise ExprError(f"'{boundary}' does not touch {', '.join(domains)}")
        return near[0]

    def sides(self, boundary, domains):
        """Domains (among ``domains``) whose material a condition on ``boundary`` uses: every one it touches
        when the boundary is on the outside, the first one when it is an interface between two of them."""
        near = [d for d in self.boundary_domains(boundary) if d in domains]
        if not near:
            raise ExprError(f"'{boundary}' does not touch {', '.join(domains)}")
        return near if boundary in self.outer_boundaries(domains) else near[:1]

    def flat_axis(self, boundary):
        """Index of the axis a flat boundary is perpendicular to, or None."""
        import numpy as np
        N = np.array([e[0][1] for e in self._boundary_facts(boundary)["normals"]])
        for i in range(self.dim):
            if np.all(np.abs(np.abs(N[:, i]) - 1) < 1e-6):
                return i
        return None

    def inlet_profile(self, boundary):
        """Fully developed profile with mean 1, as a function of a context's coordinates."""
        import numpy as np
        P = np.concatenate(self._boundary_facts(boundary)["points"]) * self.geometry.unit
        if self.dim == 3:
            N = np.array([e[0][1] for e in self._boundary_facts(boundary)["normals"]])
            c = (P.max(0) + P.min(0)) / 2
            d = np.linalg.norm(P - c, axis=1)
            R = d.max()
            # every rim vertex of a round opening is at R: compare the opening's extent in its own plane
            t1 = np.linalg.svd(P - c)[2][:2]
            ext = np.ptp((P - c) @ t1.T, axis=0)
            if np.ptp(N, axis=0).max() > 1e-6 or abs(ext[0] - 2 * R) > 0.05 * R or abs(ext[1] - 2 * R) > 0.05 * R:
                raise ExprError(f"a developed inlet in 3D needs a flat round opening; give '{boundary}' a velocity instead")
            return lambda ctx: 2.0 * (1.0 - sum((ctx.coord(i) - float(c[i])) * (ctx.coord(i) - float(c[i]))
                                                for i in range(3)) / float(R * R))
        a, b = P[np.lexsort(P.T)][0], P[np.lexsort(P.T)][-1]
        L2 = float(np.dot(b - a, b - a))
        off = np.abs((P - a) @ np.array([-(b - a)[1], (b - a)[0]])) / L2
        if off.max() > 1e-6:
            raise ExprError(f"a developed inlet needs one straight opening; '{boundary}' is not")

        def s(ctx):
            return sum((ctx.coord(i) - float(a[i])) * float((b - a)[i]) for i in range(2)) / L2

        if self.axisymmetric:
            lo, hi = sorted((float(a[0]), float(b[0])))
            if lo > 1e-9 * hi or abs(a[1] - b[1]) > 1e-9 * math.sqrt(L2):
                raise ExprError("a developed inlet in an axisymmetric model must span the axis to the wall")
            return lambda ctx: 2.0 * (1.0 - ctx.coord(0) * ctx.coord(0) / (hi * hi))
        return lambda ctx: 6.0 * s(ctx) * (1.0 - s(ctx))

    def shown_fields(self):
        """What to draw when nobody asked for anything in particular: the unknowns, but one average in place of
        the many that sit at points along the radius of a particle."""
        return [f.name for f in self.fields.values() if not f.local] + [n for ph in self.physics for n in ph.averages()]

    def derived_names(self):
        """name -> description, for every solved field and derived quantity."""
        out = {f.name: f"{f.label} ({f.unit})" if f.unit else f.label for f in self.fields.values() if not f.follows}
        for ph in self.physics:
            out.update({k: v[0] for k, v in ph.derived().items()})
        return out

    def warnings(self):
        return [w for ph in self.physics for w in self.physics_warnings(ph)]

    def physics_warnings(self, ph):
        """Warnings about one physics module of this model."""
        out = list(ph.check())
        if ph.type in ("heat", "species", "packed_bed", "porous_bed", "darcy", "currents", "electrostatics", "pde"):
            if not ph.conditions and ph.type not in ("packed_bed", "porous_bed"):
                out.append(f"{ph.label}: every boundary is closed. A steady solution is then not unique.")
        return out


def read_text(path) -> str:
    """The text of a model file. It is UTF-8 on every system; a file from an older version on Windows may not be."""
    try:
        return Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return Path(path).read_text()


def load_spec(path) -> dict:
    from .yamlio import load as _yload
    spec = _yload(read_text(path))
    if not isinstance(spec, dict):
        raise ExprError(f"{path} is not a model file")
    return spec


def with_values(spec: dict, values: dict) -> dict:
    """A copy of a model description with parameters or dotted settings changed.
    ``{"D": 3e-3}`` sets a parameter or geometry dimension; ``{"mesh.h": 1e-3}`` a nested setting."""
    out = copy.deepcopy(spec)
    for key, val in values.items():
        if "." in key:
            node, *rest = key.split(".")
            cur = out.setdefault(node, {})
            for r in rest[:-1]:
                cur = cur[int(r)] if isinstance(cur, list) else cur.setdefault(r, {})
            if isinstance(cur, list):
                cur[int(rest[-1])] = val
            else:
                cur[rest[-1]] = val
        elif key in (out.get("parameters") or {}):
            out["parameters"][key] = val
        else:
            geo = out.setdefault("geometry", {})
            from .geometry import TEMPLATES
            known = set(geo.get("params") or {})
            if "template" in geo:
                known |= set(TEMPLATES[geo["template"]].params)
            if key not in known:
                raise ExprError(f"'{key}' is neither a parameter nor a dimension of this model")
            geo.setdefault("params", {})[key] = val
    return out
