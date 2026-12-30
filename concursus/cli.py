"""Command line. Every command can print JSON (``--json``) so that scripts and AI agents can drive it.

    concursus guide                  how to use this from a script or an agent
    concursus list templates|physics|materials|examples|plots
    concursus describe heat          one physics module, geometry template or example in detail
    concursus new <example|template> -o model.yaml
    concursus check model.yaml       names of domains, boundaries and fields; warnings; mesh size
    concursus run model.yaml -o out/ --set D=0.05 --plot T
    concursus run model.yaml --keep --label "first try"      keep the run in the campaign beside the model file
    concursus query out/ --value T --at 0.1,0.02     (also --integral, --average, --max, --min, --inflow, --line)
    concursus plot out/ --expr T -o T.png            (--kind, --time, --animate, --streamlines u,v ...)
    concursus sweep model.yaml --param D=0.05:0.15:5 -o sweep/
    concursus sweep model.yaml --param D=1,2 --param U=3,4 --combine paired --save-as pairs
    concursus sweep model.yaml --name pairs          run a sweep saved in the model file
    concursus runs model.yaml        the campaign of kept runs (--table, --delete ID, --rename ID LABEL)
    concursus refine model.yaml      mesh-refinement study of the named outputs
    concursus isotherm data.csv      fit adsorption isotherms to measurements, with 95 % intervals and a ranking
    concursus relaxation data.csv    fit DMA or stress relaxation data, for the settings of a viscoelastic solid
    concursus verify                 run the verification suite
    concursus crosscheck             the same problems solved again with a second solver (scikit-fem)
    concursus gui                    open the desktop window
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import yaml

from .expr import ExprError
from .solver import SolveError

ERRORS = (ExprError, SolveError, FileNotFoundError, KeyError, yaml.YAMLError)


PROGRESS_HELP = ("print '@progress <fraction> <text>' lines for a program that runs this as a child, "
                 "and stop cleanly when a line 'stop' arrives on stdin")


def _json(obj):
    import numpy as np

    def default(o):
        if isinstance(o, (np.floating, np.integer)):
            return o.item()
        if isinstance(o, np.ndarray):
            return o.tolist()
        return str(o)
    print(json.dumps(obj, indent=1, default=default))


def _say(text=""):
    print(text, flush=True)


def _value(text):
    if str(text).lower() in ("true", "false"):
        return str(text).lower() == "true"
    try:
        return float(text)
    except ValueError:
        return text


def _sets(items):
    out = {}
    for it in items or []:
        if "=" not in it:
            raise ExprError(f"'{it}' should look like name=value")
        k, v = it.split("=", 1)
        out[k.strip()] = _value(v.strip())
    return out


def _spec(path, sets=None):
    from .examples import EXAMPLES, example
    from .model import load_spec, with_values
    spec = example(path) if path in EXAMPLES else load_spec(path)
    return with_values(spec, sets) if sets else spec


def _param_info(p, full=False):
    return {"name": p.name, "label": p.label, "default": p.default, "unit": p.unit, "help": p.help,
            **({"choices": list(p.choices)} if p.choices else {}),
            **({"kind": p.kind, "optional": bool(p.optional)} if full else {})}


def physics_info(cls, full=False):
    """``full`` adds what a form needs for every setting: its kind and whether it may be left out."""
    return {"type": cls.type, "label": cls.label, "equation": cls.equation,
            "settings": [_param_info(p, full) for p in cls.params],
            "boundary_conditions": [{"type": b.name, "label": b.label, "help": b.help,
                                     "settings": [_param_info(p, full) for p in b.params]} for b in cls.bcs],
            "verified_by": list(cls.verified_by)}


def _something_to_read(fd):
    """False while a pipe is empty on Windows. A read that waits there blocks the whole process as soon as
    another thread loads a library such as scipy's, so the watcher looks first. True on other systems."""
    if sys.platform != "win32":
        return True
    import ctypes
    import msvcrt
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetFileType.argtypes = [wintypes.HANDLE]
    k.PeekNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                                ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    handle, waiting = msvcrt.get_osfhandle(fd), wintypes.DWORD()
    if k.GetFileType(handle) != 3:              # not a pipe: a file or a console
        return True
    if not k.PeekNamedPipe(handle, None, 0, None, ctypes.byref(waiting), None):
        return True                             # the other end is closed: the read says so at once
    return waiting.value > 0


class _Stop:
    """Turns true when the run is asked to stop: Ctrl-C, a terminate signal, or a line ``stop`` on stdin
    (only with ``listen``, because that works on every system when a window runs this as a child process).
    A second signal ends the process at once."""

    def __init__(self, listen=False):
        import signal
        import threading
        self.flag, self.old = threading.Event(), {}

        def handler(sig, frame):
            self.flag.set()
            signal.signal(sig, signal.SIG_DFL)
        for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
            try:
                self.old[getattr(signal, name)] = signal.signal(getattr(signal, name), handler)
            except (AttributeError, ValueError, OSError):       # not on this system, or not the main thread
                pass
        if listen:
            threading.Thread(target=self._watch, daemon=True).start()

    def _watch(self):
        import os
        try:
            fd, rest = sys.stdin.fileno(), b""
            while not self.flag.is_set():
                if not _something_to_read(fd):
                    self.flag.wait(0.1)
                    continue
                data = os.read(fd, 1024)        # the raw stream: a waiting read must not hold up the exit
                if not data:
                    return
                *lines, rest = (rest + data).split(b"\n")
                if any(ln.strip().lower() == b"stop" for ln in lines):
                    self.flag.set()
        except (AttributeError, OSError, ValueError):
            pass

    def __call__(self):
        return self.flag.is_set()

    def close(self):
        import signal
        for sig, old in self.old.items():
            try:
                signal.signal(sig, old if old is not None else signal.SIG_DFL)
            except (ValueError, OSError):
                pass


def _progress_lines():
    """Prints ``@progress <fraction> <text>``. The fraction never goes backwards, and a fast solver does
    not flood the reader: a line is printed for a visible step forward or a few times a second."""
    last = {"f": -1.0, "shown": -1.0, "t": 0.0}

    def say(fraction, text=""):
        f = max(last["f"], min(1.0, max(0.0, float(fraction))))
        now = time.time()
        if f - last["shown"] >= 0.005 or now - last["t"] >= 0.25 or (f >= 1.0 > last["shown"]):
            _say(f"@progress {f:.4f} {' '.join(str(text).split())}".rstrip())
            last["shown"], last["t"] = f, now
        last["f"] = f
    return say


def _message(exc):
    if isinstance(exc, yaml.YAMLError):
        mark = getattr(exc, "problem_mark", None)
        return "the model file is not valid YAML" + (f" at line {mark.line + 1}" if mark else "") + \
               f": {getattr(exc, 'problem', None) or exc}"
    if isinstance(exc, KeyError):
        return f"missing: {exc}"
    if isinstance(exc, FileNotFoundError) and exc.filename:
        return f"there is no file {exc.filename}"
    return str(exc) or type(exc).__name__


def _fail(a, exc):
    """Say what went wrong in plain words. Exit code 2."""
    msg = _message(exc)
    if getattr(a, "json", False):
        _json({"error": msg})
    else:
        print(f"Error: {msg}", file=sys.stderr, flush=True)
    return 2


def template_info(t):
    return {"template": t.name, "label": t.label, "group": t.group, "domains": t.domains, "boundaries": t.boundaries,
            "dimensions": {k: {"default": d, "meaning": h} for k, (d, h) in t.params.items()}}


def cmd_list(a):
    from .examples import EXAMPLES
    from .geometry import TEMPLATES
    from .materials import LIBRARY, SOURCES
    from .physics import PHYSICS
    from .plots import KINDS
    what = a.what
    if what == "templates":
        data = [template_info(t) for t in TEMPLATES.values()]
        text = [f"{t.name:18} {t.group:13} {t.label}  [{', '.join(t.params)}]" for t in TEMPLATES.values()]
    elif what == "physics":
        data = [physics_info(c, a.json) for c in PHYSICS.values()]
        text = [f"{c.type:15} {c.label}:  {c.equation}" for c in PHYSICS.values()]
    elif what == "materials":
        data = {"library": LIBRARY, "sources": SOURCES}
        text = [f"{n:22} {', '.join(p)}" for n, p in LIBRARY.items()]
    elif what == "examples":
        data = [{"name": n, "title": e["title"], "physics": e["physics"]} for n, e in EXAMPLES.items()]
        text = [f"{n:22} {e['title']}" for n, e in EXAMPLES.items()]
    else:
        data = list(KINDS)
        text = ["plot kinds: " + ", ".join(KINDS)]
    _json(data) if a.json else print("\n".join(text))


def cmd_describe(a):
    from .examples import EXAMPLES, example
    from .geometry import TEMPLATES
    from .physics import PHYSICS
    n = a.name
    if n in PHYSICS:
        info = physics_info(PHYSICS[n], a.json)
    elif n in TEMPLATES:
        info = template_info(TEMPLATES[n])
    elif n in EXAMPLES:
        info = {"example": n, **{k: v for k, v in EXAMPLES[n].items() if k != "file"}, "model": example(n)}
    else:
        raise ExprError(f"'{n}' is not a physics module, geometry template or example")
    if a.json:
        return _json(info)
    print(yaml.safe_dump(info, sort_keys=False, allow_unicode=True, width=110))


def cmd_new(a):
    from .examples import EXAMPLES, example
    from .geometry import TEMPLATES
    if a.source in EXAMPLES:
        spec = example(a.source)
    elif a.source in TEMPLATES:
        t = TEMPLATES[a.source]
        spec = {"name": t.label, "geometry": {"template": t.name, "params": {k: d for k, (d, _) in t.params.items()}},
                "materials": {}, "physics": [], "outputs": {}}
    else:
        raise ExprError(f"'{a.source}' is not an example or a geometry template (see 'concursus list examples')")
    text = yaml.safe_dump(spec, sort_keys=False, allow_unicode=True, width=110)
    if a.output:
        Path(a.output).write_text(text, encoding="utf-8")
        print(f"wrote {a.output}")
    else:
        print(text)


def check_info(spec):
    from .model import Model
    m = Model(spec)
    items = {p.name: p.boundary_items() for p in m.physics}
    info = {"name": m.name, "dimension": m.dim, "axisymmetric": m.axisymmetric, "axes": list(m.axes),
            "domains": m.geometry.domains(), "boundaries": m.geometry.boundaries(),
            "geometry_dimensions_m": m.geometry.params, "elements": m.mesh.ne,
            "fields": {f.name: f.label for f in m.fields.values() if not f.follows},
            "quantities": m.derived_names(),
            "outer_boundaries_without_a_condition": {
                p.name: [b for b in m.outer_boundaries(p.domains) if b not in items[p.name] and b != "axis"]
                for p in m.physics},
            "warnings": m.warnings()}
    # a module such as the light beam gives every boundary a condition by itself: say which
    given = {p.name: {b: "+".join(bc["type"] for bc in bcs) for b, bcs in items[p.name].items()
                      if b not in p.conditions and bcs[0]["type"] in {k.name for k in p.bcs}} for p in m.physics}
    if any(given.values()):
        info["conditions_applied_by_default"] = {k: v for k, v in given.items() if v}
    return m, info


def _problem(q):
    return {"path": list(q.path), "message": q.message, "level": q.level, **({} if q.line is None else {"line": q.line})}


def _where(q):
    return f"{q['level']} at {'.'.join(map(str, q['path'])) or 'the model'}: {q['message']}"


def cmd_check(a):
    """Everything ``validate`` finds comes back as 'problems', also when the model cannot be built at all."""
    from .model import read_text
    from .validate import validate, validate_text
    try:
        spec = _spec(a.model, _sets(a.set))
    except yaml.YAMLError as exc:
        if not a.json:
            raise
        _json({"error": _message(exc), "problems": [_problem(q) for q in validate_text(read_text(a.model))[1]]})
        return 2
    problems = [_problem(q) for q in validate(spec)]
    try:
        m, info = check_info(spec)
    except ExprError as exc:
        if a.json:
            _json({"error": str(exc), "problems": problems})
            return 2
        for q in problems:
            print(_where(q), file=sys.stderr)
        raise
    if a.picture:
        from . import plots
        import matplotlib
        matplotlib.use("Agg")
        fig = plots.geometry(m)
        fig.savefig(a.picture, dpi=130, bbox_inches="tight")
        info["picture"] = a.picture
    if a.json:
        return _json({**info, "problems": problems})
    for k, v in info.items():
        print(f"{k}: {v}")
    for q in problems:
        print(_where(q))


def _plot_spec(text):
    """``T`` or ``T,kind=slice,normal=x`` or ``speed,streamlines=u+v``"""
    parts = text.split(",")
    spec = {"expr": parts[0]} if "=" not in parts[0] else {}
    for p in parts[1 if "=" not in parts[0] else 0:]:
        k, v = p.split("=", 1)
        if k in ("streamlines", "arrows", "deform", "names", "start", "end"):
            spec[k] = [_value(x) for x in v.split("+")]
        elif k in ("mesh", "mirror", "animate", "normalise"):
            spec[k] = v.lower() in ("1", "true", "yes")
        else:
            spec[k] = _value(v) if k not in ("kind", "normal", "cmap", "region", "file") else v
            if k in ("levels", "time"):
                spec[k] = int(float(v))
    return spec


def _run_plots(res, specs, folder):
    import matplotlib
    matplotlib.use("Agg")
    from . import plots
    files = []
    for i, p in enumerate(specs):
        name = p.get("file") or f"{p.get('kind', 'plot') if 'expr' not in p else p['expr']}".replace("/", "_").replace("*", "x")
        try:
            if p.get("animate"):
                files.append(str(plots.animate(res, p, folder / f"{name}.gif")))
            else:
                files.append(str(plots.save_plot(res, p, folder / f"{name}.png")))
        except ExprError as exc:
            print(f"plot '{name}' skipped: {exc}", file=sys.stderr)
    return files


def _linear(a):
    """--linear overrides the model file and the environment for this run."""
    if getattr(a, "linear", None):
        import os

        from .linear import ENV
        os.environ[ENV] = a.linear


def cmd_run(a):
    """With --progress the last line printed is always ``@run <folder> <status>``, whatever happens. The folder
    is empty when nothing was saved."""
    end = {"folder": "", "status": "failed"}
    try:
        return _run(a, end)
    except Exception as exc:                                    # noqa: BLE001
        if not (a.keep or a.progress) and not isinstance(exc, ERRORS):
            raise
        return _fail(a, exc)
    finally:
        if a.progress:
            _say(f"@run {end['folder']} {end['status']}")


def _run(a, end):
    from . import campaign as C
    from .model import Model
    from .solver import Cancelled, Log, solve
    if a.keep and a.output:
        raise ExprError("--keep stores the run in the campaign folder beside the model file, so leave out -o")
    sets = _sets(a.set)
    spec = _spec(a.model, sets)
    _linear(a)
    model = Model(spec)
    log = Log(echo=None if (a.json or a.quiet) else _say)
    say = _progress_lines() if a.progress else None
    folder = C.new_run(a.model, a.label or "", sets) if a.keep else Path(a.output or (Path(a.model).stem + "_result"))
    if a.keep:
        end["folder"] = folder
    stop, t0, res, status = _Stop(listen=a.progress), time.time(), None, "done"
    try:
        if say:
            say(0.0, "Starting")
        res = solve(model, backend=a.backend, log=log, stop=stop, progress=say)
    except Cancelled as exc:
        res, status = exc.result, "stopped"
        if res is not None and not len(res.times):
            res = None
    except Exception as exc:                                    # noqa: BLE001
        if a.keep:
            C.finish_run(folder, None, "failed", str(exc) or type(exc).__name__, time.time() - t0, log=log)
        raise
    finally:
        stop.close()
    run = None
    if a.keep:
        run = C.finish_run(folder, res, status, seconds=time.time() - t0, log=log)
        if run.status == "failed":
            raise ExprError(run.error)
    elif res is not None:
        res.stopped = status == "stopped"
        res.save(folder)
        end["folder"] = folder
    end["status"] = status
    if res is None:
        if a.json:
            _json({"status": status, "folder": str(folder) if a.keep else None, **({"run": run.id} if run else {})})
        else:
            _say("Stopped before anything was stored." + (f" Kept as run {run.id} in {folder}/" if run else ""))
        return 3
    # pictures: a kept run is drawn later by whoever looks at it, so only what --plot asks for is written now
    specs = ([] if a.keep or status == "stopped" else list(spec.get("plots") or [])) + [_plot_spec(q) for q in a.plot or []]
    if not specs and not a.no_plots and not a.keep and status == "done":
        specs = [{"expr": f} for f in model.shown_fields()[:6]]
        if len(res.history["t"]) > 1 and len(res.history) > 1:
            specs.append({"kind": "history", "file": "history"})
    files = _run_plots(res, specs, folder)
    if a.vtk:
        files.append(str(res.to_vtk(folder / "fields")))
    summary = json.loads((folder / "summary.json").read_text())
    summary.update(folder=str(folder), files=files, status=status, **({"run": run.id} if run else {}))
    if summary["outputs"]:
        summary["outputs_last"] = {k: v[-1] for k, v in summary["outputs"].items()}
    if say and status == "done":
        say(1.0, "Done")
    if a.json:
        _json(summary)
        return 3 if status == "stopped" else 0
    if status == "stopped":
        _say(f"Stopped at t = {res.times[-1]:.6g} s. What was stored up to then is saved.")
    if summary["outputs"]:
        print("Outputs" + (" at the last time" if len(res.times) > 1 else "") + ":")
        for k, v in summary["outputs_last"].items():
            print(f"  {k} = {v:.8g}")
    for name, b in summary["balance"].items():
        print(f"Balance of {name}: gap {b['gap']:.1e} of the largest term")
    for w in res.warnings:
        print(f"Warning: {w}")
    _say(f"Kept as run {run.id} in {folder}/" if run else f"Saved to {folder}/")
    return 3 if status == "stopped" else 0


def cmd_query(a):
    from .results import Result
    res = Result.load(a.result)
    num = res.model.number
    times = range(len(res.times)) if a.all_times else [a.time % len(res.times)]
    out = []
    for i in times:
        res.at(i)
        row = {"time": res.times[i]} if not res.frequencies else {"mode": i + 1, "frequency_Hz": res.frequencies[i]}
        if a.value:
            if not a.at:
                raise ExprError("--value needs --at x,y[,z]")
            row["value"] = res.value(a.value, [num(v) for v in a.at.split(",")])
        for kind in ("integral", "average", "max", "min"):
            expr = getattr(a, kind)
            if expr:
                row[kind] = (res.integral(expr, a.on) if kind == "integral" else res.average(expr, a.on) if kind == "average"
                             else res.extreme(expr, a.on, kind))
        if a.inflow:
            if not a.on:
                raise ExprError("--inflow needs --on <boundary>")
            row["inflow"] = res.inflow(a.inflow, a.on)
        if a.line:
            if not (a.start and a.end):
                raise ExprError("--line needs --start and --end")
            s, v = res.line(a.line, [num(x) for x in a.start.split(",")], [num(x) for x in a.end.split(",")], a.n)
            row["distance"], row["line"] = s.tolist(), v.tolist()
        if a.outputs:
            row["outputs"] = res.outputs()
        if a.balance:
            row["balance"] = res.balance()
        if a.json and res.warnings:
            row["warnings"] = res.warnings
        out.append(row)
    if a.json:
        return _json(out if a.all_times else out[0])
    for row in out:
        print(", ".join(f"{k} = {v:.8g}" if isinstance(v, float) else f"{k} = {v}" for k, v in row.items()))
    for w in res.warnings:
        print(f"Warning: {w}")


def cmd_plot(a):
    import matplotlib
    matplotlib.use("Agg")
    from . import plots
    from .results import Result
    res = Result.load(a.result)
    spec = _plot_spec(",".join(a.option)) if a.option else {}
    if a.expr:
        spec["expr"] = a.expr
    if a.kind:
        spec["kind"] = a.kind
    if a.time is not None:
        spec["time"] = a.time
    out = Path(a.output or (Path(a.result) / f"{a.expr or a.kind or 'plot'}.{'gif' if a.animate else 'png'}"))
    path = plots.animate(res, spec, out, fps=a.fps) if a.animate else plots.save_plot(res, spec, out)
    _json({"file": str(path)}) if a.json else print(f"wrote {path}")


def _sweep_value(text):
    """A value as it is written into the model file: a plain number stays a number, the rest stays text."""
    try:
        return int(text)
    except ValueError:
        return _value(text)


def _save_sweep(model, name, params, combine, keep):
    """Write a sweep into the model file under ``sweeps``, leaving comments and the order of keys alone."""
    path = Path(model)
    if not path.is_file():
        raise ExprError(f"--save-as writes into a model file. Copy the example first: concursus new {model} -o model.yaml")
    value = {"parameters": dict(params), "combine": combine, "keep": bool(keep)}
    from .yamlio import set_value
    path.write_text(set_value(path.read_text(encoding="utf-8"), ("sweeps", name), value), encoding="utf-8")


def cmd_sweep(a):
    from . import campaign as C
    from . import sweep as S
    spec = _spec(a.model, _sets(a.set))
    if a.name and a.param:
        raise ExprError("give --name to run a saved sweep or --param to describe a new one, not both")
    if a.name and a.save_as:
        raise ExprError("--save-as goes with --param. A sweep run with --name is already in the model file.")
    if a.name:
        s = S.saved(spec, a.name)
        params, combine, keep, name = s["parameters"], a.combine or s["combine"], a.keep or s["keep"], a.name
    elif a.param:
        params, combine, keep, name = _sets(a.param), a.combine or "all", a.keep, a.save_as
    else:
        raise ExprError("a sweep needs --param name=values, or --name with a sweep saved in the model file")
    combos = S.combinations(params, combine)                # faults in the lists show before anything is written
    if a.save_as:
        raw = {k.strip(): _sweep_value(v.strip()) for k, v in (it.split("=", 1) for it in a.param)}
        _save_sweep(a.model, a.save_as, raw, combine, keep)
        if not a.json:
            _say(f"Saved the sweep '{a.save_as}' in {a.model}")
    if a.dry_run:
        if a.json:
            return _json({"count": len(combos), "combine": combine, "keep": bool(keep), "runs": combos})
        for i, values in enumerate(combos, 1):
            print(f"Run {i} of {len(combos)}: " + S._text(values))
        return
    plots = [_plot_spec(q) for q in a.plot or []]
    # kept runs with no -o and no pictures leave nothing outside the campaign folder
    folder = None if (keep and not a.output and not plots) else Path(a.output or (Path(a.model).stem + "_sweep"))
    import matplotlib
    matplotlib.use("Agg")
    stop = _Stop(listen=a.progress)
    try:
        rows = S.sweep(spec, params, folder, log=None if a.json else _say, stop=stop, plots=plots, combine=combine,
                       progress=_progress_lines() if a.progress else None, campaign=a.model if keep else None, name=name,
                       on_run=None if (a.json and not a.progress) else lambda r: _say(f"@run {r.folder} {r.status}"))
    finally:
        stop.close()
    table = folder / "sweep.csv" if folder else C.runs_dir(a.model) / (f"sweep_{C._slug(name)}.csv" if name else "sweep.csv")
    if not folder:
        S.write_table(rows, table)
    stopped = stop() and len(rows) < len(combos) or any(r.get("error") == "stopped" for r in rows)
    if a.json:
        _json({"table": str(table), "rows": rows, **({"stopped": True} if stopped else {})})
        return 3 if stopped else 0
    cols = list(dict.fromkeys(k for r in rows for k in r))
    print("  ".join(f"{c:>14}" for c in cols))
    for r in rows:
        print("  ".join(f"{r.get(c, ''):>14.6g}" if isinstance(r.get(c), float) else f"{str(r.get(c, '')):>14}" for c in cols))
    if stopped:
        print(f"Stopped after {sum(r.get('error') != 'stopped' for r in rows)} of {len(combos)} runs.")
    _say(f"Table saved to {table}")
    return 3 if stopped else 0


def cmd_refine(a):
    from .sweep import refine_study
    spec = _spec(a.model, _sets(a.set))
    stop = _Stop(listen=a.progress)
    try:
        rows, summary = refine_study(spec, a.levels, log=None if a.json else _say, stop=stop,
                                     progress=_progress_lines() if a.progress else None)
    finally:
        stop.close()
    st = spec.get("study") or {}
    if not a.json and (st.get("type") == "transient" or any(x.get("type") == "transient" for x in st.get("steps", []))):
        print("Note: this refines the mesh only. In a time-dependent run the time step error can be the larger "
              "one: also lower study.tol (default 1e-4) and compare.")
    if a.json:
        return _json({"levels": rows, "summary": summary})
    for name, s in summary.items():
        line = f"{name}: " + " -> ".join(f"{v:.8g}" for v in s["values"]) + (f"   last change {s['last_change']:.1e}" if s["last_change"] is not None else "")
        if "extrapolated" in s:
            line += f", observed order {s['order']:.2f}, extrapolated {s['extrapolated']:.8g}"
        print(line)


def _num(v):
    return f"{v:.6g}" if isinstance(v, float) else str(v)


def cmd_runs(a):
    from . import campaign as C
    for run_id in a.delete or []:
        C.delete_run(C.run_folder(a.model, run_id))
        if not a.json:
            print(f"Deleted run {run_id}")
    if a.rename:
        new = C.rename_run(C.run_folder(a.model, a.rename[0]), a.rename[1])
        if not a.json:
            print(f"Run {a.rename[0]} is now {new.name}")
    if a.table or a.output:
        rows = C.table(a.model, a.sweep)
        if a.output:
            C.write_table(a.model, a.output, a.sweep)
        if a.json:
            return _json({"rows": rows, **({"table": a.output} if a.output else {})})
        cols = list(dict.fromkeys(k for r in rows for k in r))
        print("  ".join(f"{c:>12}" for c in cols))
        for r in rows:
            print("  ".join(f"{_num('' if r.get(c) is None else r[c]):>12}" for c in cols))
        if a.output:
            print(f"Table saved to {a.output}")
        return
    runs = [r for r in C.list_runs(a.model) if a.sweep is None or r.sweep == a.sweep]
    if a.json:
        return _json([r.info() for r in runs])
    if not runs:
        return print(f"No runs are kept in {C.runs_dir(a.model)}/ yet. Keep one with: concursus run {a.model} --keep")
    edited = C.edits(C.list_runs(a.model))
    for r in runs:
        line = f"{r.id:>4}  {r.status:8} {r.seconds:>8.1f} s  {r.label}"
        if r.sweep:
            line += f"  [sweep {r.sweep}" + (f", run {r.sweep_index}]" if r.sweep_index else "]")
        if r.values and r.sweep is None:
            line += "  [" + ", ".join(f"{k} = {_num(v)}" for k, v in r.values.items()) + "]"
        if r.id in edited:
            line += f"  [{C.edits_text(edited[r.id])}]"
        if r.outputs:
            line += "   " + ", ".join(f"{k} = {_num(v)}" for k, v in r.outputs.items())
        if r.error:
            line += f"   error: {r.error}"
        if r.warnings:
            line += f"   warning: {' '.join(r.warnings)}"
        print(line)
    print(f"{len(runs)} run{'s' if len(runs) != 1 else ''} in {C.runs_dir(a.model)}/")


def cmd_verify(a):
    from . import verification as V
    V.load()
    _linear(a)
    names = a.names or None
    unknown = set(names or []) - set(V.CASES)
    if unknown:
        raise ExprError(f"no verification case {', '.join(unknown)}")

    def echo(c):
        if a.json:
            return
        print(f"{'PASS' if c.ok else 'FAIL'}  {c.title}  ({c.seconds:.1f} s)" + (f"  {c.error}" if c.error else ""))
        if a.detail:
            print(f"        compared with: {c.reference}")
            for x in c.sources:
                print(f"        source: {x}")
        if a.detail or not c.ok:
            for k in c.checks:
                print(f"        {'ok  ' if k.ok else 'BAD '}{k.label}: {k.got:.8g}, reference {k.ref:.8g}, "
                      f"error {k.error:.1e} (allowed {k.tol:g})")
    cases = V.run_all(names, slow=not a.fast, echo=echo)
    if a.json:
        _json([{"name": c.name, "title": c.title, "physics": c.physics, "reference": c.reference, "kind": c.kind,
                "sources": c.sources, "passed": c.ok,
                "seconds": round(c.seconds, 2), "error": c.error,
                "checks": [{"label": k.label, "computed": k.got, "reference": k.ref, "error": k.error,
                            "allowed": k.tol, "passed": k.ok, "identity": k.identity} for k in c.checks]} for c in cases])
    else:
        n = sum(c.ok for c in cases)
        ks = [k for c in cases for k in c.checks]
        idn = sum(k.identity for k in ks)
        print(f"{n} of {len(cases)} cases pass: {len(ks) - idn} comparisons with outside answers and "
              f"{idn} conservation identities")
    if a.report:
        from .verification.report import write_report
        write_report(cases, a.report)
    return 0 if all(c.ok for c in cases) else 1


def cmd_isotherm(a):
    from . import isofit as I
    only = {k: str(v) for k, v in ((it.split("=", 1) + [""])[:2] for it in a.only or [])}
    data = I.read(a.data, only)
    rep = I.fit(data, a.forms.split(",") if a.forms else None, a.errors)
    info = I.as_dict(rep, a.molar_mass)
    chosen = next((f for f in info["fits"] if f["isotherm"] == (a.use or rep.best.name)), None)
    if chosen is None:
        raise ExprError(f"there is no fit of '{a.use}'")
    if a.output:
        out = Path(a.output)
        out.mkdir(parents=True, exist_ok=True)
        (out / "isotherms.json").write_text(json.dumps(info, indent=1, allow_nan=False))
        I.write_table(rep, out / "isotherms.csv")
        info["files"] = [str(out / "isotherms.json"), str(out / "isotherms.csv"), str(I.plot(rep, out / "isotherms.png"))]
    if a.into:
        if "model" not in chosen:
            raise ExprError("the data need units, such as Ce [mg/L] and q [mg/g], before a fit can go into a model")
        info["written"] = _isotherm_into(a.into, chosen["model"])
    if a.json:
        return _json(info)
    print(I.as_text(rep))
    if "model" in chosen:
        amount = info["model_units"]["amount"]
        print(f"\nIn a model file, with amounts in {amount} ({amount}/m3 and {amount}/kg): "
              + ", ".join(f"{k}: {v:.5g}" if isinstance(v, float) else f"{k}: {v}" for k, v in chosen["model"].items()))
        if amount == "g":
            print("Give --molar-mass to have them in mol, or write every concentration of the model in g/m3 (the same as mg/L).")
    if a.into:
        print(f"Written into {a.into}, {info['written']}")
    if a.output:
        print(f"Saved to {a.output}/")


def _isotherm_into(path, values):
    """Set the isotherm of the one adsorption physics in a model file, leaving the rest of the file alone."""
    from .isotherms import FORMS
    from .yamlio import load, delete_value, set_value
    if not Path(path).is_file():
        raise ExprError(f"there is no model file {path}")
    text = Path(path).read_text(encoding="utf-8")
    beds = [i for i, p in enumerate((load(text) or {}).get("physics") or []) if p.get("type") in ("packed_bed", "porous_bed")]
    if len(beds) != 1:
        raise ExprError(f"{path} has {len(beds)} adsorption physics, so copy the values over by hand")
    old = load(text)["physics"][beds[0]]
    for k in {p for f in FORMS.values() for p in f.params} | {"q_star"}:
        if k in old and k not in values:
            text = delete_value(text, ("physics", beds[0], k))
    for k, v in values.items():
        text = set_value(text, ("physics", beds[0], k), float(f"{v:.8g}") if isinstance(v, float) else v)
    Path(path).write_text(text, encoding="utf-8")
    return f"physics.{beds[0]}"


def cmd_relaxation(a):
    from . import relaxfit as R
    rep = R.fit(R.read(a.data), a.terms, None if a.ref is None else R.temperature(a.ref), a.use)
    info = R.as_dict(rep, a.nu)
    if a.output:
        out = Path(a.output)
        out.mkdir(parents=True, exist_ok=True)
        (out / "relaxation.json").write_text(json.dumps(info, indent=1, allow_nan=False))
        info["files"] = [str(p) for p in (out / "relaxation.json", *R.write_table(rep, out / "relaxation.csv"),
                                          R.plot(rep, out / "relaxation.png"))]
    if a.into:
        if a.nu is None:
            raise ExprError("--into needs --nu, Poisson's ratio under a sudden load, such as --nu 0.35")
        info["written"] = _relaxation_into(a.into, info["model"], a.domain)
    if a.json:
        return _json(info)
    print(R.as_text(rep))
    if "model" in info:
        print("\nIn a model file, under the physics solid:")
        for k, v in info["model"].items():
            print(f"  {k}: " + ("[" + ", ".join(f"{x:.5g}" for x in v) + "]" if isinstance(v, list)
                               else f"{v:.6g}" if isinstance(v, float) else f'"{v}"' if k == "aT" else str(v)))
    else:
        print("\nGive --nu, Poisson's ratio under a sudden load, to have the settings for a model file.")
    if a.into:
        print(f"Written into {a.into}, {info['written']}")
    if a.output:
        print(f"Saved to {a.output}/")


def _relaxation_into(path, values, domain=None):
    """Set the viscoelastic material of the one solid in a model file, leaving the rest of the file alone."""
    from .yamlio import load, delete_value, set_value
    if not Path(path).is_file():
        raise ExprError(f"there is no model file {path}")
    text = Path(path).read_text(encoding="utf-8")
    solids = [i for i, p in enumerate((load(text) or {}).get("physics") or []) if p.get("type") == "solid"]
    if len(solids) != 1:
        raise ExprError(f"{path} has {len(solids)} solid physics, so copy the values over by hand")
    at = ("physics", solids[0]) + (("per_domain", domain) if domain else ())
    old = load(text)["physics"][solids[0]]
    if domain:
        old = (old.get("per_domain") or {}).get(domain) or {}
    for k in ("aT", "C1", "C2", "Ea", "T_shift", "shift"):
        if "shift" in values and k in old and k not in values:
            text = delete_value(text, (*at, k))
    for k, v in values.items():
        short = [float(f"{x:.8g}") for x in v] if isinstance(v, list) else float(f"{v:.8g}") if isinstance(v, float) else v
        text = set_value(text, (*at, k), short)
    Path(path).write_text(text, encoding="utf-8")
    return ".".join(map(str, at))


def cmd_crosscheck(a):
    try:
        import skfem  # noqa: F401
    except ImportError:
        raise ExprError("the cross-check needs scikit-fem: pip install scikit-fem")
    from . import crosscheck as X

    def echo(o):
        name, title, checks, err = o
        if a.json:
            return
        ok = bool(checks) and all(c.ok for c in checks)
        print(f"{'PASS' if ok else 'FAIL'}  {title}" + (f"  {err}" if err else ""))
        for c in checks:
            print(f"        {c.label}: {c.got:.7g}, scikit-fem {c.ref:.7g}, difference {c.error:.1e}")
    out = X.run(a.names or None, echo)
    good = all(cs and all(c.ok for c in cs) for _, _, cs, _ in out)
    if a.json:
        _json([{"name": n, "title": t, "error": e, "passed": bool(cs) and all(c.ok for c in cs),
                "checks": [{"label": c.label, "concursus": c.got, "scikit_fem": c.ref, "difference": c.error} for c in cs]}
               for n, t, cs, e in out])
    else:
        n = sum(len(cs) for _, _, cs, _ in out)
        worst = max((c.error for _, _, cs, _ in out for c in cs), default=0)
        print(f"{sum(bool(cs) and all(c.ok for c in cs) for _, _, cs, _ in out)} of {len(out)} problems agree "
              f"({n} numbers, largest difference {worst:.1e}, allowed {X.TOL:g})")
    return 0 if good else 1


def cmd_guide(a):
    from .guide import GUIDE
    print(GUIDE)


def cmd_gui(a):
    try:
        import PySide6  # noqa: F401
    except ImportError:
        raise ExprError("the desktop window needs PySide6: pip install 'concursus[gui]'")
    if a.shortcut:
        from .gui import shortcuts
        print(shortcuts.ensure(force=True))
        return 0
    from .gui.app import main as gui_main
    return gui_main([a.model] if a.model else [])


def build_parser():
    p = argparse.ArgumentParser(prog="concursus", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help):
        s = sub.add_parser(name, help=help)
        s.set_defaults(fn=fn)
        s.add_argument("--json", action="store_true", help="print machine-readable JSON")
        return s
    s = add("list", cmd_list, "list templates, physics, materials, examples or plot kinds")
    s.add_argument("what", choices=["templates", "physics", "materials", "examples", "plots"])
    s = add("describe", cmd_describe, "details of one physics module, template or example")
    s.add_argument("name")
    s = add("new", cmd_new, "write a starting model file from an example or a geometry template")
    s.add_argument("source"); s.add_argument("-o", "--output")
    s = add("check", cmd_check, "build the shape and mesh, list names and warnings, solve nothing")
    s.add_argument("model"); s.add_argument("--set", action="append"); s.add_argument("--picture", help="save a labelled picture of the shape")
    s = add("run", cmd_run, "solve a model and save the result folder, or keep the run in the campaign")
    s.add_argument("model"); s.add_argument("-o", "--output"); s.add_argument("--set", action="append", help="name=value, repeatable")
    s.add_argument("--plot", action="append", help="e.g. T  or  speed,streamlines=u+v  or  T,animate=1")
    s.add_argument("--no-plots", action="store_true"); s.add_argument("--vtk", action="store_true", help="also write ParaView files")
    s.add_argument("--backend", choices=["ngsolve"], help=argparse.SUPPRESS); s.add_argument("--quiet", action="store_true")
    s.add_argument("--linear", choices=["auto", "direct", "iterative"], help="linear solver, overrides the model file")
    s.add_argument("--keep", action="store_true", help="keep the run in the campaign folder beside the model file")
    s.add_argument("--label", help="a few words that name the kept run")
    s.add_argument("--progress", action="store_true", help=PROGRESS_HELP)
    s = add("query", cmd_query, "numbers from a saved result")
    s.add_argument("result"); s.add_argument("--value"); s.add_argument("--at")
    for k in ("integral", "average", "max", "min", "inflow", "line"):
        s.add_argument(f"--{k}")
    s.add_argument("--on", help="domain or boundary"); s.add_argument("--start"); s.add_argument("--end"); s.add_argument("-n", type=int, default=101)
    s.add_argument("--time", type=int, default=-1, help="index of the stored time (default: last)")
    s.add_argument("--all-times", action="store_true"); s.add_argument("--outputs", action="store_true"); s.add_argument("--balance", action="store_true")
    s = add("plot", cmd_plot, "a picture or animation from a saved result")
    s.add_argument("result"); s.add_argument("--expr"); s.add_argument("--kind"); s.add_argument("-o", "--output")
    s.add_argument("--time", type=int, default=None); s.add_argument("--animate", action="store_true"); s.add_argument("--fps", type=int, default=8)
    s.add_argument("--option", action="append", help="key=value, e.g. streamlines=u+v, levels=10, normal=x, position=0.01")
    s = add("sweep", cmd_sweep, "run the model for every combination of values, or for values taken together row by row")
    s.add_argument("model"); s.add_argument("--param", action="append", help="D=0.05:0.15:5 | k=log:1e-3:1:4 | n=2,4,6")
    s.add_argument("--name", help="run the sweep saved under this name in the model file")
    s.add_argument("--combine", choices=["all", "paired"], help="all: every combination (default). "
                   "paired: the lists taken together row by row, so they must be equally long")
    s.add_argument("--save-as", metavar="NAME", help="write the sweep given with --param into the model file, then run it")
    s.add_argument("--dry-run", action="store_true", help="list the runs and solve nothing")
    s.add_argument("--set", action="append"); s.add_argument("-o", "--output"); s.add_argument("--plot", action="append")
    s.add_argument("--keep", action="store_true", help="keep every run's full result in the campaign folder")
    s.add_argument("--progress", action="store_true", help=PROGRESS_HELP)
    s = add("refine", cmd_refine, "mesh-refinement study of the named outputs")
    s.add_argument("model"); s.add_argument("--levels", type=int, default=3); s.add_argument("--set", action="append")
    s.add_argument("--progress", action="store_true", help=PROGRESS_HELP)
    s = add("runs", cmd_runs, "the campaign: the runs kept beside a model file")
    s.add_argument("model"); s.add_argument("--table", action="store_true", help="one flat row per run: values and outputs")
    s.add_argument("-o", "--output", help="write that table as a CSV file")
    s.add_argument("--sweep", help="only the runs of this saved sweep")
    s.add_argument("--delete", action="append", metavar="ID", help="remove a run for good, repeatable")
    s.add_argument("--rename", nargs=2, metavar=("ID", "LABEL"), help="give a run another label")
    s = add("isotherm", cmd_isotherm, "fit adsorption isotherms to measured data and say which ones the data can tell apart")
    s.add_argument("data", help="CSV with the columns Ce and q, or C0, Ce, V and m, with units such as Ce [mg/L]")
    s.add_argument("--only", action="append", metavar="COLUMN=TEXT", help="keep only these rows, e.g. solute=PFOA")
    s.add_argument("--forms", help="comma list, default all: linear,langmuir,freundlich,sips,toth,redlich_peterson,dual_langmuir")
    s.add_argument("--errors", choices=["relative", "absolute", "given"], help="how the measuring error runs: the same "
                   "percentage on every sample (default), the same amount, or the column sd")
    s.add_argument("--molar-mass", type=float, metavar="G_PER_MOL", help="to give the parameters for a model in mol")
    s.add_argument("--into", metavar="MODEL.yaml", help="write the isotherm into this model file")
    s.add_argument("--use", help="the isotherm to write there (default: the one ranked first)")
    s.add_argument("-o", "--output", help="folder for a table, a picture and the JSON")
    s = add("relaxation", cmd_relaxation, "fit DMA or stress relaxation data with a sum of exponentials, for a viscoelastic solid")
    s.add_argument("data", help="CSV with t [s] and E [MPa], or f [Hz], E' [MPa] and E'' [MPa]; G for shear; T [degC] for "
                   "several temperatures")
    s.add_argument("--nu", type=float, help="Poisson's ratio under a sudden load, to have the settings for a model file")
    s.add_argument("--ref", metavar="T", help="reference temperature, such as 20[degC] (default: the middle one measured)")
    s.add_argument("--terms", type=int, help="number of exponentials to try with (default: as few as follow the data)")
    s.add_argument("--use", choices=["both", "storage", "loss"], default="both", help="the DMA curve to follow (default both)")
    s.add_argument("--into", metavar="MODEL.yaml", help="write the material into the solid of this model file")
    s.add_argument("--domain", help="with --into: for this domain only")
    s.add_argument("-o", "--output", help="folder for the tables, a picture and the JSON")
    s = add("verify", cmd_verify, "run the verification suite")
    s.add_argument("names", nargs="*"); s.add_argument("--fast", action="store_true", help="skip the slow cases")
    s.add_argument("--detail", action="store_true"); s.add_argument("--report", help="write a Markdown report here")
    s.add_argument("--linear", choices=["auto", "direct", "iterative"], help="run every case with this linear solver")
    s = add("crosscheck", cmd_crosscheck, "solve 11 problems a second time with scikit-fem and compare")
    s.add_argument("names", nargs="*")
    s = add("guide", cmd_guide, "how to drive this tool from a script or an AI agent")
    s = add("gui", cmd_gui, "open the desktop window")
    s.add_argument("model", nargs="?")
    s.add_argument("--shortcut", action="store_true", help="make the app icon (macOS app or Windows shortcut) and exit")
    return p


def main(argv=None):
    a = build_parser().parse_args(argv)
    from .solver import Cancelled
    try:
        sys.stdout.reconfigure(line_buffering=True)             # a reader on a pipe sees every line at once
    except (AttributeError, ValueError, OSError):
        pass
    try:
        return a.fn(a) or 0
    except Cancelled:
        print("Stopped.", file=sys.stderr, flush=True)
        return 3
    except ERRORS as exc:
        return _fail(a, exc)


if __name__ == "__main__":
    sys.exit(main())
