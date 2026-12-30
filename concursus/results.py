"""Results: numbers, curves, checks and exports."""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from .expr import ExprError


class Result:
    def __init__(self, model, system, log=None):
        self.model, self.system, self.log = model, system, log
        self.times: list[float] = []
        self.states: list[np.ndarray] = []
        self.rates: list = []
        self.history: dict[str, list] = {"t": []}
        self.frequencies: list[float] = []
        self.steps = 0
        self.seconds = 0.0
        self.warnings: list[str] = []       # doubts the solver has about this answer
        self.stopped = False        # the run was stopped: the stored times end before the study does
        self.index = None           # which stored state is the current one

    # ---- stored states
    def store(self, t):
        self.times.append(float(t))
        self.states.append(self.system.x.copy())
        self.rates.append(self.system.rate_state())
        self.index = len(self.times) - 1

    def record(self, t, probes):
        self.history["t"].append(float(t))
        from .expr import numeric
        row = {}
        for name, spec in probes.items():
            row[name] = (numeric(spec["expr"], {**self.model.table, "t": float(t), **row})
                         if spec.get("kind") == "formula" else self._output(spec))
            self.history.setdefault(name, []).append(row[name])

    def at(self, i):
        """Make stored state ``i`` (a time or a mode) the current one."""
        self.system.x[:] = self.states[i]
        if not self.frequencies:
            self.system.restore_rate(self.times[i], self.rates[i])
        self.index = i % len(self.states)
        return self

    # ---- numbers
    def value(self, expr, at):
        """At one point, or an array for a list of points (metres)."""
        dim = self.model.dim
        single = np.ndim(at) == 0 or (np.ndim(at) == 1 and len(at) == dim and dim > 1) or np.size(at) == 1 == dim
        out = self.system.points(expr, np.reshape(at, (1, -1)) if single else np.reshape(at, (-1, dim)))
        return float(out[0]) if single else out

    def integral(self, expr, region=None):
        return float(self.system.integrate(expr, region))

    def average(self, expr, region=None):
        return float(self.system.integrate(expr, region, average=True))

    def extreme(self, expr, region=None, which="max"):
        if isinstance(region, str) and region in self.model.geometry.boundaries() \
                and region not in self.model.geometry.domains():
            v = self.system.boundary_values(expr, region)
            return float(np.nanmax(v) if which == "max" else np.nanmin(v))
        v = self.system.sample([expr], region, n=3 if self.model.dim < 3 else 2)[2][expr]
        return float(np.nanmax(v) if which == "max" else np.nanmin(v))

    def span(self, expr, region=None):
        """(smallest, largest) value at the current state, from one sampling."""
        if isinstance(region, str) and region in self.model.geometry.boundaries() \
                and region not in self.model.geometry.domains():
            v = self.system.boundary_values(expr, region)
        else:
            v = self.system.sample([expr], region, n=3 if self.model.dim < 3 else 2)[2][expr]
        return float(np.nanmin(v)), float(np.nanmax(v))

    def maximum(self, expr, region=None):
        return self.extreme(expr, region, "max")

    def minimum(self, expr, region=None):
        return self.extreme(expr, region, "min")

    def inflow(self, field, boundary):
        """Total entering the model through a boundary: W for T, mol/s for a species, A for V, and for a
        displacement or velocity the support force in N. Where the field is fixed this is the conducted or
        diffused part, taken from the residual. Elsewhere (an outlet, a flux or exchange condition) it is
        the same total the balance reports, including what the flow carries, so it is negative at an outlet."""
        m = self.model
        for ph in m.physics:
            for name, carried, _, _ in BALANCES.get(ph.type, lambda p: [])(ph):
                if name != field or boundary not in m.outer_boundaries(ph.domains):
                    continue
                if any(name in ph.dirichlet(bc, boundary) for bc in ph.conditions.get(boundary, [])):
                    break
                return self._open_flow(ph, name, carried, boundary)
        return self.system.reaction(field, boundary)

    def _open_flow(self, ph, name, carried, b):
        """What crosses a boundary where the field is not fixed: its conditions plus what the flow carries."""
        total = 0.0
        for dom in self.model.sides(b, ph.domains):           # an outer boundary may span several domains
            for bc in ph.conditions.get(b, []):
                total -= _safe(self.system, lambda ctx, bc=bc: _only(ph, name, ctx, bc), b, dom)
            total += _safe(self.system, carried, b, dom)
        return float(total)

    def line(self, expr, start, end, n=101):
        """(distance, values) along a straight line."""
        a, b = np.atleast_1d(np.asarray(start, float)), np.atleast_1d(np.asarray(end, float))
        s = np.linspace(0, 1, n)[:, None]
        return s[:, 0] * np.linalg.norm(b - a), self.system.points(expr, a + s * (b - a))

    # ---- outputs named in the model file
    def output_specs(self):
        outs = self.model.spec.get("outputs") or {}
        return [{"name": k, **(v if isinstance(v, dict) else {"expr": v, "kind": "value"})} for k, v in outs.items()]

    def _output(self, o):
        kind, expr, on = o.get("kind", "average"), o.get("expr"), o.get("on")
        num = self.model.number
        if kind == "point":
            return self.value(expr, [num(v) for v in o["at"]])
        if kind in ("integral", "average"):
            return getattr(self, kind)(expr, on)
        if kind in ("max", "min"):
            return self.extreme(expr, on, kind)
        if kind == "inflow":
            return self.inflow(expr, on)
        raise ExprError(f"unknown output kind '{kind}' (use point, integral, average, max, min or inflow)")

    def outputs(self):
        """Every named output at the current state. ``kind: formula`` combines earlier ones."""
        from .expr import numeric
        out, now = {}, {"t": self.times[self.index]} if self.times and self.index is not None and not self.frequencies else {}
        for o in self.output_specs():
            out[o["name"]] = (numeric(o["expr"], {**self.model.table, **now, **out}) if o.get("kind") == "formula"
                              else self._output(o))
        return out

    # ---- checks
    def balance(self):
        """Does what enters equal what is produced and stored? For each conserved field this adds up the
        totals through every outer boundary (conduction or diffusion, plus what the flow carries), the
        sources and the rate of storage. The equations conserve exactly, so the gap is zero to rounding
        unless something is wrong: most often a velocity field that is not quite divergence-free on a
        coarse mesh. Returns {field: {flows, source, stored, gap}}, gap relative to the largest term."""
        from .physics.base import is_zero
        out, sysm, m = {}, self.system, self.model
        for ph in m.physics:
            if any(f.name in sysm.frozen for f in ph.fields()):
                continue
            for name, carried, source, stored in BALANCES.get(ph.type, lambda p: [])(ph):
                outer = [b for b in m.outer_boundaries(ph.domains) if b != "axis"]
                fixed = [b for b in outer if any(name in ph.dirichlet(bc, b) for bc in ph.conditions.get(b, []))]
                flows = dict(sysm.reactions(name, fixed))
                for b in outer:
                    if b in fixed:
                        flows[b] = float(flows[b] + sum(_safe(sysm, carried, b, d) for d in m.sides(b, ph.domains)))
                    else:
                        flows[b] = self._open_flow(ph, name, carried, b)
                src = float(sysm.integrate_fn(source, ph.domains)) + self._driven(name)
                acc = float(sysm.integrate_fn(stored, ph.domains))
                # in a closed vessel nothing crosses a boundary: what moves is the uptake, so that sets the scale
                moved = float(sysm.integrate_fn(ph.turnover, ph.domains)) if hasattr(ph, "turnover") else 0.0
                gross = max([abs(v) for v in flows.values()] + [abs(src), abs(acc), abs(moved), 1e-300])
                out[name] = dict(flows=flows, source=src, stored=acc,
                                 gap=(sum(flows.values()) + src - acc) / gross)
        return out

    def passing(self, name):
        """The most of ``name`` that the flow carries through one outer boundary, in and out added up."""
        most = 0.0
        for ph in self.model.physics:
            for field, carried, _, _ in BALANCES.get(ph.type, lambda p: [])(ph):
                if field == name:
                    for b in self.model.outer_boundaries(ph.domains):
                        most = max(most, sum(_safe(self.system, lambda c: (carried(c) * carried(c)) ** 0.5, b, d)
                                             for d in self.model.sides(b, ph.domains)))
        return float(most)

    def _driven(self, name):
        """What other modules put into the equation of ``name`` directly (a beam that heats)."""
        total = 0.0
        for q in self.model.physics:
            if name in q.drives():
                for b, items in q.boundary_items().items():
                    for d in self.model.sides(b, q.domains):
                        total -= sum(_safe(self.system, lambda c, bc=bc: q.drive_boundary(c, bc, name), b, d)
                                     for bc in items)
        return float(total)

    # ---- saving and reopening
    def save(self, folder):
        """Write everything needed to query or plot this result later: the model, every stored state,
        named outputs, the history of outputs over time and the log."""
        import json

        import yaml
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "model.yaml").write_text(yaml.safe_dump(self.model.spec, sort_keys=False, allow_unicode=True), encoding="utf-8")
        rates = [r for r in self.rates if r is not None]
        np.savez_compressed(folder / "states.npz", times=np.array(self.times), states=np.array(self.states),
                            a0=np.array([r[0] for r in rates]), hist=np.array([r[1] for r in rates]),
                            frequencies=np.array(self.frequencies), mesh=self.system.fingerprint())
        outs = {}
        if self.output_specs():
            keep, where = self.system.x.copy(), self.index
            for i, t in enumerate(self.times):
                self.at(i)
                for k, v in self.outputs().items():
                    outs.setdefault(k, []).append(v)
            if where is not None:
                self.at(where)
            self.system.x[:] = keep
        info = {"name": self.model.name, "study": "modes" if self.frequencies else
                ("transient" if len(self.times) > 1 or rates else "stationary"), "times": self.times,
                "stopped": bool(self.stopped),
                "frequencies_Hz": self.frequencies, "unknowns": self.system.ndof, "elements": self.system.mesh_size(),
                "seconds": round(self.seconds, 2), "outputs": outs, "balance": self.balance() if not self.frequencies else {},
                "warnings": self.model.warnings() + self.warnings}
        (folder / "summary.json").write_text(json.dumps(info, indent=1))
        if len(self.history["t"]) > 1:
            self.history_csv(folder / "history.csv")
        if self.log:
            (folder / "log.txt").write_text("\n".join(self.log.lines))
        return folder

    @classmethod
    def load(cls, folder, backend=None):
        from .backends import get_backend
        from .model import Model, load_spec
        folder = Path(folder)
        model = Model(load_spec(folder / "model.yaml"), check_units=False)     # what an older version ran can still be read
        data = np.load(folder / "states.npz")
        transient = len(data["a0"]) > 0
        system = get_backend(backend or model.spec.get("backend", "ngsolve"))(model, transient=transient)
        if not np.allclose(system.fingerprint(), data["mesh"], rtol=1e-9, atol=0):
            raise ExprError("the mesh cannot be rebuilt exactly as it was when this result was saved "
                            "(different version of the mesher?). Run the model again.")
        res = cls(model, system)
        res.times, res.states = [float(t) for t in data["times"]], list(data["states"])
        res.frequencies = [float(f) for f in data["frequencies"]]
        res.rates = [(float(a), h) for a, h in zip(data["a0"], data["hist"])] if transient else [None] * len(res.times)
        hist = folder / "history.csv"
        if hist.exists():
            with open(hist) as f:
                rows = list(csv.reader(f))
            names = ["t"] + rows[0][1:]
            res.history = {n: [float(r[i]) for r in rows[1:]] for i, n in enumerate(names)}
        info = folder / "summary.json"
        if info.exists():
            import json
            info = json.loads(info.read_text())
            known = model.warnings()
            res.warnings = [w for w in info.get("warnings") or [] if w not in known]
            res.stopped, res.seconds = bool(info.get("stopped", False)), float(info.get("seconds", 0.0))
        res.at(len(res.times) - 1)
        return res

    # ---- plots and exports
    def grid(self, exprs, region=None, n=None):
        return self.system.sample(list(exprs), region, n or (2 if self.model.dim < 3 else 1))

    def to_vtk(self, path, exprs=None):
        """Write files for ParaView with the solved fields (and any expressions): one .vtu for a steady
        result, or a .pvd time series with one .vtu per stored time."""
        import meshio
        exprs = list(exprs or (n for n, f in self.model.fields.items() if not f.follows))
        path = Path(path)
        kind = {1: "line", 2: "triangle", 3: "tetra"}[self.model.dim]

        def write(target):
            X, C, V, D = self.grid(exprs)
            X3 = np.zeros((len(X), 3))
            X3[:, : X.shape[1]] = X
            meshio.write_points_cells(str(target), X3, [(kind, C)], point_data={k: np.nan_to_num(v) for k, v in V.items()},
                                      cell_data={"domain": [D]})
        if len(self.times) <= 1:
            write(path.with_suffix(".vtu"))
            return path.with_suffix(".vtu")
        keep, rows = self.system.x.copy(), []
        for i, t in enumerate(self.times):
            self.at(i)
            name = f"{path.stem}_{i:04d}.vtu"
            write(path.with_name(name))
            rows.append(f'<DataSet timestep="{t:.9g}" file="{name}"/>')
        self.system.x[:] = keep
        path.with_suffix(".pvd").write_text('<?xml version="1.0"?>\n<VTKFile type="Collection" version="0.1">\n<Collection>\n'
                                            + "\n".join(rows) + "\n</Collection>\n</VTKFile>\n")
        return path.with_suffix(".pvd")

    def history_csv(self, path):
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["t (s)"] + [k for k in self.history if k != "t"])
            for i, t in enumerate(self.history["t"]):
                w.writerow([t] + [v[i] for k, v in self.history.items() if k != "t"])
        return Path(path)


def _only(ph, name, ctx, bc):
    """Boundary term of one field: other fields' test functions are switched off."""
    if getattr(ph, "conditions_carry_nothing", False):
        return 0.0
    targets = getattr(ph, "_targets", None)
    if targets and name not in targets(bc):
        return 0.0
    if targets:
        bc = {**bc, "species": name}
    return ph.boundary_residual(ctx, bc)


def _safe(system, fn, boundary, domain):
    from .physics.base import is_zero
    ctx = system.context("eval", domain, boundary)
    f = fn(ctx)
    if is_zero(f):
        return 0.0
    return system._boundary_integral(lambda c: fn(c), boundary, [domain])[0]


def _carried(vel, amount):
    """Inward flux carried by the flow: -amount * u.n"""
    from .physics.base import dot, mul

    def f(ctx):
        v = vel(ctx)
        return 0.0 if v is None else mul(-1.0, mul(amount(ctx), dot(v, ctx.n)))
    return f


def _heat(ph):
    from .physics.heat import resolve_velocity
    cap = lambda c: ph.ev(c, "rho") * ph.ev(c, "cp")
    rate = lambda c: cap(c) * c.dt("T") if not isinstance(c.dt("T"), float) else 0.0
    return [("T", _carried(lambda c: resolve_velocity(ph, c), lambda c: cap(c) * (c.val("T") - c.ev(ph.model.T_ref))),
             lambda c: ph.ev(c, "Q"), rate)]


def _species(ph):
    from .physics.heat import resolve_velocity
    if any(str(v.get("z", 0)) not in ("0", "0.0") for v in ph.species.values()):
        return []
    return [(s, _carried(lambda c: resolve_velocity(ph, c), lambda c, s=s: c.val(s)),
             lambda c, s=s: c.ev(ph._prop(c, s, "R", 0)), lambda c, s=s: c.dt(s)) for s in ph.species]


def _bed(ph):
    from .physics.base import add, mul
    from .physics.heat import resolve_velocity
    return [(ph.c, _carried(lambda c: resolve_velocity(ph, c), lambda c: c.val(ph.c)), lambda c: 0.0,
             lambda c: add(mul(ph.ev(c, "eps"), c.dt(ph.c)), mul(ph.ev(c, "rho_b"), c.dt(ph.q))))]


def _porous_bed(ph):
    from .physics.heat import resolve_velocity
    return [(ph.c, _carried(lambda c: resolve_velocity(ph, c), lambda c: c.val(ph.c)), lambda c: 0.0,
             lambda c: ph.stored(c, rate=True))]


def _potential(ph):
    return [("V", lambda c: 0.0, ph._source, lambda c: 0.0)]


def _beam(ph):
    """Light: what enters and leaves with the beam, and what is lost on the way. Unlike the other balances
    this one is not exact on a coarse mesh: a gap means the mesh does not resolve the absorption depth."""
    return [(ph.f, _carried(ph.direction, ph.irradiance), lambda c: -1.0 * ph.lost(c), lambda c: 0.0)]


def _diffuse(ph):
    from .physics.diffuse import balance
    return balance(ph)


BALANCES = {"heat": _heat, "species": _species, "packed_bed": _bed, "porous_bed": _porous_bed, "currents": _potential,
            "electrostatics": _potential, "beam": _beam, "diffuse_light": _diffuse}
