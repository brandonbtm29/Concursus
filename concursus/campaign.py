"""The campaign: runs kept beside a model file, in ``<model stem>.runs/``.

Each run has its own folder, ``0007-label/``, holding a normal result folder (see ``Result.save``) and a
small ``run.json`` that says what was run: the changed values, the sweep it belongs to, how it ended and
the last value of every named output. The desktop window and ``concursus runs`` both read these."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from .expr import ExprError

STATUSES = ("running", "done", "stopped", "failed")
_FOLDER = re.compile(r"^(\d{4,})(?:-(.*))?$")


@dataclass
class Run:
    id: int
    folder: Path
    label: str = ""
    started: str = ""           # ISO time, local with its offset
    seconds: float = 0.0
    status: str = "running"     # running, done, stopped, failed
    values: dict = field(default_factory=dict)      # the --set overrides of this run
    sweep: str | None = None
    outputs: dict = field(default_factory=dict)     # last value of each named output
    error: str | None = None
    sweep_index: int | None = None                  # place in its sweep, counted from 1
    model_hash: str | None = None                   # short hash of the model text that was run
    warnings: list = field(default_factory=list)    # doubts the solver has about the answer

    def info(self):
        """A plain dict, as it is written to run.json and printed by ``concursus runs --json``."""
        return {**asdict(self), "folder": str(self.folder)}


def runs_dir(model_path) -> Path:
    p = Path(model_path)
    return p.with_name(p.stem + ".runs")


def text_hash(text) -> str:
    """The short hash stored with a run, so that a run of an older version of the file can be told apart."""
    return hashlib.sha256(str(text).replace("\r\n", "\n").encode("utf-8")).hexdigest()[:12]


def _model_text(model_path):
    p = Path(model_path)
    if p.is_file():
        return p.read_text(encoding="utf-8")
    from .examples import EXAMPLES
    return EXAMPLES[str(model_path)]["file"].read_text(encoding="utf-8") if str(model_path) in EXAMPLES else None


def _slug(label):
    """A label made safe as part of a folder name on every system."""
    return re.sub(r"[^\w.]+", "-", str(label or ""), flags=re.UNICODE).strip("-._")[:40].rstrip("-._")


def _write(folder, info):
    """Write run.json in one move, so that a reader never sees half of it."""
    tmp = Path(folder) / "run.json.tmp"
    tmp.write_text(json.dumps(info, indent=1, default=_plain), encoding="utf-8")
    os.replace(tmp, Path(folder) / "run.json")


def _plain(o):
    return o.item() if hasattr(o, "item") else str(o)


def _alive(pid):
    """Is the process that wrote 'running' still there?"""
    if not isinstance(pid, int) or pid <= 0:
        return True
    if pid == os.getpid():
        return True
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)           # query limited information
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259           # still active
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _read(folder):
    """The Run of one folder, or None when its run.json is missing, half-written or not a run at all."""
    m = _FOLDER.match(folder.name)
    try:
        d = json.loads((folder / "run.json").read_text(encoding="utf-8"))
        if not m or not isinstance(d, dict):
            return None
        status = d.get("status") if d.get("status") in STATUSES else "failed"
        error = d.get("error")
        if status == "running" and not _alive(d.get("pid")):
            status, error = "failed", "the run ended without finishing"
        return Run(id=int(m.group(1)), folder=folder, label=str(d.get("label") or ""), started=str(d.get("started") or ""),
                   seconds=float(d.get("seconds") or 0.0), status=status, values=dict(d.get("values") or {}),
                   sweep=d.get("sweep"), outputs=dict(d.get("outputs") or {}), error=error,
                   sweep_index=d.get("sweep_index"), model_hash=d.get("model_hash"), warnings=list(d.get("warnings") or []))
    except (OSError, ValueError, TypeError):
        return None


def _folders(model_path):
    d = runs_dir(model_path)
    found = [(int(m.group(1)), f) for f in (d.iterdir() if d.is_dir() else []) if f.is_dir() and (m := _FOLDER.match(f.name))]
    return [f for _, f in sorted(found, key=lambda x: (x[0], x[1].name))]


def list_runs(model_path) -> list[Run]:
    """Every run that can be read, oldest first. A folder with a broken run.json is left out."""
    return [r for r in map(_read, _folders(model_path)) if r is not None]


def run_folder(model_path, run_id) -> Path:
    """The folder of run number ``run_id``, also when its run.json cannot be read."""
    try:
        n = int(str(run_id).split("-")[0])
    except ValueError:
        raise ExprError(f"'{run_id}' is not a run number. See the numbers with 'concursus runs'.")
    for f in _folders(model_path):
        if int(_FOLDER.match(f.name).group(1)) == n:
            return f
    raise ExprError(f"there is no run {n} in {runs_dir(model_path)}")


class _locked:
    """Hold the campaign folder for the moment it takes to pick the next run number."""
    def __init__(self, d):
        self.file = Path(d) / ".lock"

    def __enter__(self):
        for _ in range(400):
            try:
                os.close(os.open(self.file, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return self
            except FileExistsError:
                try:
                    if time.time() - self.file.stat().st_mtime > 2:     # left behind by a process that died
                        self.file.unlink()
                except OSError:
                    pass
                time.sleep(0.01)
            except PermissionError:                                     # Windows, while another process removes it
                time.sleep(0.01)
        raise ExprError(f"the campaign folder {self.file.parent} is locked. Delete the file .lock in it and try again.")

    def __exit__(self, *exc):
        try:
            self.file.unlink()
        except OSError:
            pass


def new_run(model_path, label="", values=None, sweep=None, sweep_index=None, model_text=None) -> Path:
    """Make the next run folder and write its run.json with status running."""
    d = runs_dir(model_path)
    d.mkdir(parents=True, exist_ok=True)
    slug = _slug(label)
    with _locked(d):                    # two processes may ask at the same moment
        n = max([int(_FOLDER.match(f.name).group(1)) for f in _folders(model_path)], default=0) + 1
        folder = d / (f"{n:04d}-{slug}" if slug else f"{n:04d}")
        folder.mkdir()
    text = model_text if model_text is not None else _model_text(model_path)
    _write(folder, {"id": n, "label": str(label or ""), "started": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "seconds": 0.0, "status": "running", "values": dict(values or {}), "sweep": sweep,
                    "sweep_index": sweep_index, "outputs": {}, "error": None,
                    "model_hash": text_hash(text) if text is not None else None, "pid": os.getpid()})
    return folder


def finish_run(folder, result=None, status="done", error=None, seconds=None, log=None):
    """Save the result into the run folder and close run.json. A result that cannot be saved turns the run
    into a failed one. ``log`` (lines of text) is kept as log.txt when there is no result to carry it."""
    folder = Path(folder)
    if status not in STATUSES:
        raise ExprError(f"a run ends as done, stopped or failed, not '{status}'")
    try:
        info = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        m = _FOLDER.match(folder.name)
        info = {"id": int(m.group(1)) if m else 0, "label": (m.group(2) or "") if m else "", "started": "", "values": {},
                "sweep": None, "sweep_index": None, "model_hash": None}
    outputs = {}
    if result is not None:
        try:
            if status == "stopped":
                result.stopped = True
            result.save(folder)
            summary = json.loads((folder / "summary.json").read_text())
            outputs = {k: v[-1] for k, v in (summary.get("outputs") or {}).items() if v}
        except (ExprError, RuntimeError, OSError, ValueError, IndexError) as exc:
            status, error = "failed", error or f"the result could not be saved: {exc}"
    elif log:
        (folder / "log.txt").write_text("\n".join(getattr(log, "lines", log)), encoding="utf-8")
    if seconds is None:
        seconds = getattr(result, "seconds", 0.0) or _since(info.get("started"))
    info.update(status=status, error=str(error) if error else None, seconds=round(float(seconds), 2), outputs=outputs,
                warnings=list(getattr(result, "warnings", None) or []))
    info.pop("pid", None)
    _write(folder, info)
    return _read(folder)


def _since(started):
    try:
        return max(0.0, time.time() - datetime.fromisoformat(started).timestamp())
    except (TypeError, ValueError):
        return 0.0


def _folder(run_or_folder):
    return Path(run_or_folder.folder if isinstance(run_or_folder, Run) else run_or_folder)


def _is_run(folder):
    return bool(_FOLDER.match(folder.name)) and folder.parent.name.endswith(".runs")


def rename_run(folder, label):
    """Give a run another label. The folder is renamed with it, and the new folder is returned."""
    folder = _folder(folder)
    m = _FOLDER.match(folder.name)
    if not m or not folder.is_dir():
        raise ExprError(f"{folder} is not a run folder")
    slug = _slug(label)
    target = folder.with_name(f"{m.group(1)}-{slug}" if slug else m.group(1))
    try:
        info = json.loads((folder / "run.json").read_text(encoding="utf-8"))
        info["label"] = str(label or "")
        _write(folder, info)
    except (OSError, ValueError):
        pass
    if target != folder:
        try:
            folder.rename(target)
        except OSError as exc:
            raise ExprError(f"the run folder could not be renamed (is it open in another program?): {exc}")
    return target


def delete_run(folder):
    """Remove one run folder for good."""
    folder = _folder(folder)
    if not _is_run(folder) or not folder.is_dir():
        raise ExprError(f"{folder} is not a run folder of a campaign, so it is left alone")
    shutil.rmtree(folder)
    if not any(folder.parent.iterdir()):
        folder.parent.rmdir()


NOT_THE_ANSWER = ("name", "notes", "plots", "sweeps")          # sections that do not change what is solved
_leaves_read = {}


def _leaves(value, path=()):
    """{path: value} of every single setting in a model file."""
    items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else None
    if items is None:
        return {path: value}
    out = {}
    for k, v in items:
        out.update(_leaves(v, (*path, k)))
    return out


def _model_leaves(folder):
    """The settings of the model saved with a run, or None when nothing was saved."""
    from .yamlio import load as read
    file = Path(folder) / "model.yaml"
    try:
        key = (str(file), file.stat().st_mtime_ns)
        if key not in _leaves_read:
            spec = read(file.read_text(encoding="utf-8"))
            _leaves_read[key] = _leaves({k: v for k, v in spec.items() if k not in NOT_THE_ANSWER})
        return _leaves_read[key]
    except Exception:                                           # noqa: BLE001  (no result, or an odd file)
        return None


def _dotted(path):
    return "".join(f"[{k}]" if isinstance(k, int) else f".{k}" for k in path).lstrip(".")


def edits(runs) -> dict:
    """{run id: {setting: value}}: how the model file of each run differs from the run before it, None for a
    setting that is gone. Runs of a sweep are left out, their values say it already, and so are values that were
    given with the run. A setting goes by its last name, or by its whole path where that would be unclear."""
    out, before = {}, None
    for r in sorted(runs, key=lambda r: r.id):
        now = None if r.sweep else _model_leaves(r.folder)
        if now is None:
            continue
        if before is not None:
            paths = [p for p in dict.fromkeys([*now, *before]) if now.get(p) != before.get(p) or (p in now) != (p in before)]
            names = [next((str(k) for k in reversed(p) if not isinstance(k, int)), _dotted(p)) for p in paths]
            changed = {n if names.count(n) == 1 else _dotted(p): now.get(p) for n, p in zip(names, paths) if n not in r.values}
            if changed:
                out[r.id] = changed
        before = now
    return out


def edits_text(changed, most=4) -> str:
    """The edits of one run in a line: n = 12, h = 2[mm], and 3 more"""
    parts = [f"{k} removed" if v is None else f"{k} = {v:.6g}" if isinstance(v, float) else f"{k} = {v}" for k, v in changed.items()]
    return ", ".join(parts[:most]) + (f" and {len(parts) - most} more" if len(parts) > most else "")


def table(model_path, sweep=None) -> list[dict]:
    """One flat row per run: id, label, status, then 'changed' when the model file was edited between runs, the
    changed values, the outputs, and 'warning' and 'error' when a run has one. Every row has the same keys (None where a run has no such value), which is what a CSV
    file or a sweep map needs. With ``sweep`` only the runs of that saved sweep, in sweep order."""
    runs = [r for r in list_runs(model_path) if sweep is None or r.sweep == sweep]
    if sweep is not None:
        runs.sort(key=lambda r: (r.sweep_index or 0, r.id))
    fixed, edited = ("id", "label", "status", "changed", "warning", "error"), edits(runs)
    names = list(dict.fromkeys([k for r in runs for k in r.values if k not in fixed]
                               + [k for r in runs for k in r.outputs if k not in fixed]))
    rows = []
    for r in runs:
        row = {"id": r.id, "label": r.label, "status": r.status}
        if edited:
            row["changed"] = edits_text(edited[r.id]) if r.id in edited else None
        row.update({k: r.values.get(k, r.outputs.get(k)) for k in names})
        if any(x.warnings for x in runs):
            row["warning"] = " ".join(r.warnings) or None
        if any(x.error for x in runs):
            row["error"] = r.error
        rows.append(row)
    return rows


def write_table(model_path, path, sweep=None):
    """The table as a CSV file."""
    rows = table(model_path, sweep)
    Path(path).absolute().parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["id", "label", "status"])
        w.writeheader()
        w.writerows(rows)
    return Path(path)


def load(run_or_folder):
    """The saved Result of a run."""
    from .results import Result
    folder = _folder(run_or_folder)
    if not (folder / "states.npz").exists():
        raise ExprError(f"run {folder.name} has no saved result. It failed or was stopped before anything was stored.")
    return Result.load(folder)
