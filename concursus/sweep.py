"""Run one model many times with changed dimensions or parameters."""
from __future__ import annotations

import csv
import itertools
import time
from pathlib import Path

import numpy as np

from .dimensions import refuse_sweep
from .expr import ExprError
from .model import Model, with_values
from .solver import Cancelled, SolveError, solve


def parse_range(text):
    """``0.05:0.15:5`` (first:last:count), ``log:1e-3:1:4`` or ``1,2,5``. Values may carry units."""
    from .expr import numeric
    if isinstance(text, (list, tuple)):
        return list(text)
    t = str(text)
    if ":" in t:
        parts = t.split(":")
        log = parts[0] == "log"
        a, b, n = parts[1:] if log else parts
        a, b, n = numeric(a), numeric(b), int(n)
        return list(np.geomspace(a, b, n) if log else np.linspace(a, b, n))
    return [v.strip() for v in t.split(",")]


def combinations(params: dict, combine="all"):
    """The runs of a sweep, as a list of ``{name: value}``. ``all`` is every combination of the listed
    values. ``paired`` takes the lists together row by row, so they must be equally long."""
    names = list(params or {})
    if not names:
        raise ExprError("a sweep needs at least one parameter with values, for example L=0.1,0.2")
    grids = [parse_range(params[n]) for n in names]
    if combine == "paired":
        if len({len(g) for g in grids}) > 1:
            raise ExprError("a paired sweep takes the values together row by row, so every parameter needs the same "
                            "number of values. Here " + ", ".join(f"{n} has {len(g)}" for n, g in zip(names, grids))
                            + ". Give lists of equal length or use combine all.")
        combos = zip(*grids)
    elif combine in ("all", None):
        combos = itertools.product(*grids)
    else:
        raise ExprError(f"combine is '{combine}', which should be all or paired")
    return [dict(zip(names, map(_plain, combo))) for combo in combos]


def _plain(v):
    """A value as a number where it is one, so that tables and maps can use it. Text with units stays text."""
    if not isinstance(v, str):
        return float(v)
    for kind in (int, float):
        try:
            return kind(v)
        except ValueError:
            pass
    return v


def saved(spec, name):
    """The settings of a sweep saved in the model file under ``sweeps``: parameters, combine and keep."""
    sweeps = spec.get("sweeps") or {}
    if not isinstance(sweeps, dict) or name not in sweeps:
        have = ", ".join(sweeps) if isinstance(sweeps, dict) and sweeps else None
        raise ExprError(f"there is no saved sweep '{name}' in this model. " + (f"It has {have}." if have else
                        "Save one with 'concursus sweep model.yaml --param L=0.1,0.2 --save-as NAME'."))
    s = sweeps[name] or {}
    params = s.get("parameters") if isinstance(s, dict) else None
    if not isinstance(params, dict) or not params:
        raise ExprError(f"the saved sweep '{name}' needs 'parameters', for example parameters: {{L: \"0.1,0.2\"}}")
    combine = s.get("combine", "all")
    if combine not in ("all", "paired"):
        raise ExprError(f"the saved sweep '{name}' has combine '{combine}', which should be all or paired")
    return {"parameters": dict(params), "combine": combine, "keep": s.get("keep", False) in (True, "true", "yes", 1)}


def _text(values):
    return ", ".join(f"{k} = {v:.6g}" if isinstance(v, float) else f"{k} = {v}" for k, v in values.items())


def sweep(spec, params: dict, folder=None, log=None, stop=None, plots=(), keep_results=False, combine="all",
          progress=None, campaign=None, name=None, on_run=None):
    """Run the model once for every row of ``combinations(params, combine)``. Each run rebuilds the shape
    and mesh, so dimensions can be swept as easily as material properties. Returns a list of rows: the
    values, the named outputs, 'warning' where the solver doubts the answer, and 'error' for a run that
    failed (the sweep carries on).

    With ``campaign`` (the path of the model file) every run is kept as a campaign run, a failed one with
    its error text, and ``on_run(run)`` is called after each. ``progress(fraction, text)`` covers the whole
    sweep. When ``stop()`` turns true the run in hand is closed as stopped and the sweep ends there."""
    from . import campaign as C
    combos = combinations(params, combine)
    refuse_sweep(spec, params)
    rows, n, last = [], len(combos), [0.0]
    folder = Path(folder) if folder else None
    if folder:
        folder.mkdir(parents=True, exist_ok=True)

    def tell(i, f, text):
        last[0] = max(last[0], min(1.0, (i - 1 + min(max(float(f), 0.0), 1.0)) / n))
        if progress:
            progress(last[0], f"Run {i} of {n}" + (f": {text}" if text else ""))

    for i, values in enumerate(combos, 1):
        if stop and stop():
            break
        row = dict(values)
        if log:
            log(f"Run {i} of {n}: " + _text(values))
        tell(i, 0.0, _text(values))
        kept = C.new_run(campaign, _text(values).replace(" = ", "="), values, name, i) if campaign else None
        res, status, error, t0 = None, "done", None, time.time()
        try:
            res = solve(Model(with_values(spec, values)), stop=stop, progress=lambda f, text="", i=i: tell(i, f, text))
            row.update(res.outputs())
            row["elements"] = res.system.mesh_size()
            if res.warnings:
                row["warning"] = " ".join(res.warnings)
                if log:
                    log(f"  Warning: {row['warning']}")
            if folder and keep_results and not campaign:
                res.save(folder / f"run{i:03d}")
            if folder and plots:
                from . import plots as P
                try:
                    for p in plots:
                        P.save_plot(res, p, folder / f"run{i:03d}_{p.get('file') or p.get('expr', 'plot')}.png".replace("/", "_"))
                except ExprError as exc:                    # the run itself is good: keep it, name the fault
                    row["error"] = f"picture skipped: {exc}"
        except Cancelled as exc:
            res, status, error = exc.result, "stopped", None
            row["error"] = "stopped"
        except (SolveError, ExprError, RuntimeError) as exc:
            status, error = "failed", str(exc) or type(exc).__name__
            row["error"] = error
            if log:
                log(f"  failed: {error}")
        if kept:
            run = C.finish_run(kept, res if status != "failed" else None, status, error, time.time() - t0)
            if run.status == "failed" and status == "done":         # the result could not be saved
                row["error"] = run.error
            row = {"run": run.id, **row}
            if on_run:
                on_run(run)
        rows.append(row)
        if status == "stopped":
            if log:
                log("  stopped")
            break
        tell(i, 1.0, "done" if status == "done" else "failed")
    if folder:
        write_table(rows, folder / "sweep.csv")
    return rows


def write_table(rows, path):
    cols = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    return Path(path)


def refine_study(spec, levels=3, log=None, progress=None, stop=None):
    """Solve on successively finer meshes and report how much each named output still changes. The
    extrapolated value and the observed order come from Richardson's method when three levels behave."""
    base = Model(spec)
    h0 = (spec.get("mesh") or {}).get("h")
    if h0:
        h0 = base.number(h0)
    else:               # no size given: start from the size the automatic mesh actually has
        import ngsolve as ng
        d, m = base.dim, base.mesh
        cell = ng.Integrate(ng.CF(1.0), m) / m.ne
        h0 = {1: 1.0, 2: 1.52, 3: 2.04}[d] * cell ** (1.0 / d) * base.geometry.unit
    scale = {k: base.number(v) for k, v in ((spec.get("mesh") or {}).get("refine") or {}).items()}
    # each level has about 2^dim times the elements of the one before, so the last one is most of the work
    cost = [float(2 ** (base.dim * k)) for k in range(levels)]
    done, out = 0.0, []
    for k in range(levels):
        f = 0.5 ** k
        values = {"mesh.h": h0 * f, **{f"mesh.refine.{n}": v * f for n, v in scale.items()}}

        def tell(frac, text="", k=k, done=done):
            if progress:
                progress(min(1.0, (done + cost[k] * min(max(float(frac), 0.0), 1.0)) / sum(cost)),
                         f"Level {k + 1} of {levels}" + (f": {text}" if text else ""))
        tell(0.0)
        res = solve(Model(with_values(spec, values)), stop=stop, progress=tell)
        done += cost[k]
        out.append({"h": h0 * f, "elements": res.system.mesh_size(), **res.outputs()})
        if res.warnings:
            out[-1]["warning"] = " ".join(res.warnings)
        if log:
            log(f"h = {h0 * f:.4g}: {res.system.mesh_size()} elements")
            for w in res.warnings:
                log(f"  Warning: {w}")
    if progress:
        progress(1.0, "Done")
    summary = {}
    for name in [k for k in out[0] if k not in ("h", "elements", "warning")]:
        v = [r[name] for r in out]
        item = {"values": v, "last_change": abs(v[-1] - v[-2]) / max(abs(v[-1]), 1e-300) if len(v) > 1 else None}
        if len(v) >= 3 and (v[-3] - v[-2]) * (v[-2] - v[-1]) > 0:
            p = np.log(abs((v[-3] - v[-2]) / (v[-2] - v[-1]))) / np.log(2)
            item["order"] = float(p)
            item["extrapolated"] = float(v[-1] + (v[-1] - v[-2]) / (2 ** p - 1))
        summary[name] = item
    return out, summary
