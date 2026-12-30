"""Keeps the manual in step with the code.

The chapters in this folder are written by hand. Everything in ``docs/reference/`` is written by this
script from the same descriptions the program itself uses, so nobody has to copy a setting by hand.

    python docs/generate.py              write the reference pages again (after changing a setting, a shape, ...)
    python docs/generate.py --check      only say which pages are out of date, exit code 1 if any
    python docs/generate.py --behind     commits that changed the program since the chapters were last read through
    python docs/generate.py --pictures   draw the pictures of the shape templates again (about a minute)

``tests/test_manual.py`` runs the check, solves the models printed in the chapters and follows the links.
"""
from __future__ import annotations

import argparse
import io
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "reference"
NOTE = "<!-- Written by docs/generate.py from the program itself. Do not edit by hand. -->\n\n"

# A small shape on which each module can be set up, and the least it needs, to ask it for its field and quantity
# names. A module that is not listed here is tried with its type alone on a rectangle.
ASK = {
    "beam": ("rectangle", {"direction": [0, -1], "wavelength": "365[nm]"}),
    "diffuse_light": ("rectangle", {"wavelength": "633[nm]"}),
    "electrostatics": ("rectangle", {"frequency": "27.12[MHz]"}),
    "surface_radiation": ("rectangle", {"T_amb": 298, "boundaries": {"left": {"type": "surface"}}}),
    "waves": ("line", {"frequency": "2.45[GHz]", "boundaries": {"left": {"type": "incident"}}}),
}
GAS = {"k": 1, "rho": 1, "cp": 1, "mu": 1, "sigma": 1, "eps_r": 1, "eps_loss": 0, "mu_r": 1, "E": 1, "nu": 0.3,
       "mu_a": 1, "mu_s": 1}


def cell(text):
    """Text that is safe inside a table."""
    return " ".join(str(text).split()).replace("|", "\\|")


def code(text):
    text = cell(text)
    return f"`{text}`" if text else ""


def value(v):
    """A default as it would be typed into a model file."""
    if v is None or v == "" or v == {} or v == []:
        return ""
    if isinstance(v, bool):
        return code(str(v).lower())
    if isinstance(v, (list, tuple)):
        return code("[" + ", ".join(str(x) if x != "" else "blank" for x in v) + "]")
    if isinstance(v, dict):
        return code("{" + ", ".join(f"{k}: {value(x).strip('`')}" for k, x in v.items()) + "}")
    return code(v)


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                     + ["| " + " | ".join(r) + " |" for r in rows]) + "\n"


def settings(params):
    rows = []
    for p in params:
        help = cell(p.help)
        if p.choices and len(p.choices) <= 10:
            help = (help + ". " if help else "") + "One of " + ", ".join(code(c) for c in p.choices)
        rows.append([code(p.name), cell(p.label), value(p.default), cell(p.unit), help])
    return table(["Setting", "Meaning", "Default", "Unit", "Notes"], rows)


def slug(title):
    """The anchor GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")


def names_of(type):
    """[(name, meaning)] of what a module solves for, and of what it offers besides, in a small model."""
    from concursus.model import Model
    shape, extra = ASK.get(type, ("rectangle", {}))
    m = Model({"geometry": {"template": shape}, "materials": {"all": GAS}, "physics": [{"type": type, **extra}]})
    fields = {f.name: f"{f.label} ({f.unit})" if f.unit else f.label for f in m.fields.values()}
    return list(fields.items()), [(k, v) for k, v in m.derived_names().items() if k not in fields]


def physics():
    from concursus import schema
    from concursus.physics import PHYSICS
    from concursus.verification import CASES, load
    load()
    out = ["# Physics modules\n",
           "Every setting and boundary condition of every module, as `concursus describe <module>` prints them. A default "
           "such as `mat.k` means the property `k` of the domain's material. The chapters explain what the modules "
           "are for and where they stop being right.\n",
           "\n".join(f"- [`{c.type}`](#{slug(c.type)}) {c.label}" for c in PHYSICS.values()) + "\n",
           "## Settings every module has\n", settings(schema.PHYSICS_COMMON)]
    for c in PHYSICS.values():
        fields, more = names_of(c.type)
        out += [f"## {c.type}\n", f"{c.label}.\n", f"```text\n{c.equation}\n```\n"]
        if fields:
            out.append("Solves for " + ", ".join(f"{code(n)} {cell(d[:1].lower() + d[1:])}" for n, d in fields) + ".\n")
        out += ["### Settings\n".replace("Settings", f"Settings of {c.type}"), settings(c.params)]
        if c.bcs:
            rows = []
            for b in c.bcs:
                needs = "<br>".join(f"{code(p.name)} {cell(p.label)}" + (f", {cell(p.unit)}" if p.unit else "")
                                    + (f", default {value(p.default)}" if value(p.default) else "")
                                    + (f". {cell(p.help)}" if p.help else "") for p in b.params)
                rows.append([code(b.name), cell(b.label) + (f". {cell(b.help[:1].upper() + b.help[1:])}" if b.help else ""), needs])
            out += [f"### Boundary conditions of {c.type}\n", table(["Type", "Meaning", "Settings"], rows)]
        if more:
            out += [f"### Quantities from {c.type}\n",
                    "Names that work in any expression, next to the solved fields. Shown for a "
                    + ("1D model in x.\n" if ASK.get(c.type, ("",))[0] == "line" else "2D model in x and y. Names that end in an axis "
                       "follow the axes of the model.\n"),
                    table(["Name", "Meaning"], [[code(n), cell(d)] for n, d in more])]
        out.append("Checked by " + ", ".join(code(n) for n in c.verified_by) + ". See [verification cases](verification.md).\n")
        lost = [n for n in c.verified_by if n not in CASES]
        if lost:
            raise SystemExit(f"{c.type} names verification cases that do not exist: {', '.join(lost)}")
    return "\n".join(out)


def shapes():
    from concursus import schema
    from concursus.geometry import PRIMITIVES, TEMPLATES
    groups = {}
    for t in TEMPLATES.values():
        groups.setdefault(t.group, []).append(t)
    out = ["# Shapes\n", f"The {len(TEMPLATES)} shape templates with their dimensions and the names of their domains and "
           "boundaries, then the pieces a shape list is made of. `concursus describe <template>` prints the same.\n"]
    for g, ts in groups.items():
        out += [f"## {g} templates\n"]
        pic = f"templates-{slug(g)}.png"
        if g != "1D":
            out.append(f"![The {g} templates at their default dimensions](../images/{pic})\n")
        for t in ts:
            out += [f"### {t.name}\n", f"{t.label}.\n", f"- Domains: {cell(t.domains)}\n- Boundaries: {cell(t.boundaries)}\n",
                    table(["Dimension", "Default", "Meaning"], [[code(k), value(d), cell(h)] for k, (d, h) in t.params.items()])]
    out.append("## Pieces of a shape list\n")
    for dim, kinds in PRIMITIVES.items():
        out += [f"### In {dim}D\n", table(["Kind", "Sizes and their defaults"], [
            [code(k), ", ".join(f"{code(n)} {value(d)}".strip() for n, d in sizes.items())] for k, sizes in kinds.items()])]
    common = [p for p in schema.shape_params("rectangle", 2) if p.name in ("op", "domain", "boundary", "repeat")]
    out += ["### Settings every piece has\n", settings(common)]
    return "\n".join(out)


def model_file():
    from concursus import schema
    from concursus.linear import MODES
    from concursus.model import TOP_KEYS
    out = ["# Model file settings\n", "Every section of a model file apart from the physics modules, which have "
           "[their own page](physics.md). The chapter [The model file](../model-file.md) explains how they fit together.\n",
           "Sections: " + ", ".join(code(k) for k in sorted(TOP_KEYS)) + ".\n",
           "## Top level\n", settings(schema.TOP), "## geometry\n", settings(schema.GEOMETRY), "## mesh\n", settings(schema.MESH),
           "## materials\n", settings(schema.MATERIAL)]
    for kind, label in schema.STUDY_TYPES.items():
        out += [f"## study: {kind}\n", f"{label}.\n", settings(schema.study_params(kind))]
    out += ["## solver\n", f"`linear` is one of {', '.join(code(m) for m in MODES)}. `tol`, `maxit` and `memory` belong to the "
            "iterative solver. See [Studies and solvers](../solving.md).\n"]
    for kind, label in schema.OUTPUT_KINDS.items():
        out += [f"## output: {kind}\n", f"{label}.\n", settings(schema.output_params(kind))]
    for kind, label in schema.PLOT_KINDS.items():
        out += [f"## plot: {kind}\n", f"{label}.\n", settings(schema.plot_params(kind))]
    out += ["## sweeps\n", "Each entry has a name of its own, a table `parameters` and these settings.\n", settings(schema.SWEEP)]
    return "\n".join(out)


def expressions():
    from concursus import expr, units
    one = [(u, f, *units.measure(d, u if u in units.BASE else "")[:2]) for u, (f, d) in units.UNITS.items()
           if u not in units.OFFSET_UNITS]
    out = ["# Units, constants and functions\n", "What an expression may use. The chapter "
           "[Expressions and units](../expressions.md) has the rules and the traps.\n", "## Units\n",
           "Written in square brackets, also combined as in `[W/(m^2*K)]`.\n",
           table(["Unit", "Measures", "In SI units"], [[code(u), what, f"{f:.10g} {si}".strip()] for u, f, what, si in one]),
           "`degC` and `degF` work only straight after a plain number, as in `25[degC]`.\n", "## Units offered in the window\n",
           "The list beside a field holds these for its measure. Any other unit that fits can be typed.\n",
           table(["Measure", "SI unit", "Other units"], [[what[what.index(" ") + 1:], code(si), ", ".join(map(code, other.split()))]
                                                         for what, si, other in units.MEASURES]), "## Constants\n",
           table(["Name", "Value"], [[code(k), f"{v:.12g}"] for k, v in expr.CONSTANTS.items()]), "## Functions\n",
           table(["Function", "Arguments"], [[code("if" if k == "where" else k), str(n)] for k, n in expr.FUNCTIONS.items()]),
           "Besides these there are `pw(x, x0,y0, x1,y1, ...)` for a table of points joined by straight lines, `d(f, x)` for a "
           "derivative in space and `dt(f)` for a rate of change.\n"]
    return "\n".join(out)


def materials():
    from concursus.materials import LIBRARY, SOURCES
    from concursus.schema import MATERIAL
    label = {p.name: (p.label, p.unit) for p in MATERIAL}
    keys = [k for k in label if any(k in p for p in LIBRARY.values())]
    out = ["# Material library\n", f"{len(LIBRARY)} materials. Solids carry {SOURCES['other']}, which vary with the grade, so check "
           "the ones your answer depends on.\n",
           table(["Property", "Meaning", "Unit"], [[code(k), label[k][0], label[k][1]] for k in keys]), "## Values\n",
           table(["Material"] + [code(k) for k in keys], [
               [cell(n)] + [("varies with T" if isinstance(p.get(k), str) else f"{p[k]:g}") if k in p else "" for k in keys]
               for n, p in LIBRARY.items()]), "## Sources of the temperature-dependent ones\n",
           "\n".join(f"- {n}: {cell(s)}" for n, s in SOURCES.items() if n != "other") + "\n"]
    absent = [k for k in label if k not in keys and k != "base"]
    out.append("No library material has " + ", ".join(f"{code(k)} ({label[k][0].lower()})" for k in absent)
               + ", because these depend on the wavelength or the grade. Give your own.\n")
    return "\n".join(out)


def commands():
    from concursus.cli import build_parser
    sub = next(a for a in build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    helps = {a.dest: a.help for a in sub._choices_actions}
    out = ["# Commands\n", "Every command takes `--json` for output that a program can read. Errors go to stderr. The exit code is "
           "0 when all went well, 1 when a verification case failed, 2 for an error and 3 when a run was stopped early.\n"]
    for name, p in sub.choices.items():
        out += [f"## concursus {name}\n", f"{helps[name][:1].upper()}{helps[name][1:]}.\n"]
        rows = []
        for a in p._actions:
            if a.help == argparse.SUPPRESS or a.dest in ("help", "json"):
                continue
            label = ", ".join(a.option_strings) or a.dest
            takes = "" if a.nargs == 0 else ("one of " + ", ".join(code(c) for c in a.choices)) if a.choices else \
                " ".join(a.metavar) if isinstance(a.metavar, tuple) else (a.metavar or a.dest.upper()) if a.option_strings else ""
            again = isinstance(a, argparse._AppendAction) and "repeatable" not in (a.help or "")
            notes = cell(a.help or "") + ((" " if a.help else "") + "(repeatable)" if again else "")
            default = "" if a.default in (None, False) or a.default == argparse.SUPPRESS else code(a.default)
            rows.append([code(label), takes, default, notes])
        if rows:
            out.append(table(["Argument", "Takes", "Default", "Notes"], rows))
    return "\n".join(out)


def examples():
    from concursus.examples import EXAMPLES, example
    rows = []
    for n, e in EXAMPLES.items():
        spec = example(n)
        geo = spec.get("geometry") or {}
        study = spec.get("study") or {}
        kinds = [s.get("type", "stationary") for s in study.get("steps", [study])]
        rows.append([code(n), cell(e["title"]), ", ".join(code(p) for p in dict.fromkeys(e["physics"])),
                     code(geo["template"]) if geo.get("template") else "shape list", " then ".join(kinds)])
    out = ["# Example models\n", f"{len(rows)} complete models that come with the program. Run one by its name with "
           "`concursus run <name> -o out/`, or copy it with `concursus new <name> -o model.yaml` and change it.\n",
           "An example shows how a model is written. It is not a check of the numbers. What has been checked is in "
           "[verification cases](verification.md).\n", table(["Name", "Title", "Physics", "Shape", "Study"], rows), "## Notes\n"]
    for n, e in EXAMPLES.items():
        out.append(f"**{n}**: {cell(e['notes'])}\n")
    return "\n".join(out)


def verification():
    from concursus import verification as V
    from concursus.verification import references as R
    V.load()
    number = {}                                     # works are numbered in the order the table names them
    for n in V.CASES:
        for k in R.keys(n):
            number.setdefault(k, len(number) + 1)
    count = {k: sum(c.kind == k for c in V.CASES.values()) for k in R.KINDS}
    out = ["# Verification cases\n", f"The {len(V.CASES)} cases of `concursus verify`, each a model solved and compared with a "
           "known answer. A case marked slow is left out by `--fast`. `concursus verify <name> --detail` prints every number "
           "of one case. What none of them covers is in the chapter [What has been checked](../verification.md).\n",
           "None of these answers is a measurement. There are three kinds:\n",
           *[f"- **{k}** ({count[k]} cases): {text}" for k, text in R.KINDS.items()],
           "\nThe numbers in the last column are the [sources](#sources) below the table.\n",
           table(["Name", "What is solved", "Physics", "Kind", "Compared with", "Sources"], [
               [code(c.name) + (" slow" if c.slow else ""), cell(c.title), ", ".join(code(p) for p in c.physics), c.kind,
                cell(c.reference), ", ".join(str(number[k]) for k in R.keys(c.name))] for c in V.CASES.values()]),
           "## Sources\n",
           "The record of each work was checked against Crossref or a library catalogue in December 2026. That shows that the work "
           "exists and is cited correctly. The formulas were derived or checked by numbers for this project, and not every book was "
           "opened.\n",
           *[f"{i}. {link(R.SOURCES[k])}" for k, i in number.items()]]
    return "\n".join(out)


def link(text):
    """The DOI of a citation as a link."""
    return re.sub(r"doi:(\S+)", lambda m: "[doi:%s](https://doi.org/%s)" % (m[1], m[1].replace("(", "%28").replace(")", "%29")), text)


def isotherms():
    from concursus.isotherms import FORMS
    return "\n".join(["# Isotherms\n", "The forms that `packed_bed`, `porous_bed` and `concursus isotherm` share. `c` is the "
                      "concentration in the liquid and `q` the loading in equilibrium with it. The bed modules also take `custom` with a "
                      "formula of your own in `q_star`.\n",
                      table(["Name", "Isotherm", "Formula", "Constants", "Notes"], [
                          [code(f.name), f.label, code(f.formula), ", ".join(code(p) for p in f.params), cell(f.note)]
                          for f in FORMS.values()])])


PAGES = {"physics.md": physics, "shapes.md": shapes, "model-file.md": model_file, "expressions.md": expressions,
         "materials.md": materials, "isotherms.md": isotherms, "commands.md": commands, "examples.md": examples,
         "verification.md": verification}


def pages():
    """{file name: text} of every reference page, from the program as it is now."""
    return {n: re.sub(r"\n{3,}", "\n\n", NOTE + f().rstrip() + "\n") for n, f in PAGES.items()}


def outdated():
    """Names of the reference pages that no longer say what the program says."""
    have = {f.name for f in OUT.glob("*.md")}
    return sorted([n for n, text in pages().items() if n not in have or (OUT / n).read_text(encoding="utf-8") != text]
                  + list(have - set(PAGES)))


def covered():
    """The commit up to which the chapters were last read through, from the index page."""
    return re.search(r"covers-commit: ([0-9a-f]{7,40})", (HERE / "README.md").read_text(encoding="utf-8")).group(1)


def behind(since=None):
    """What changed in the program since then, for whoever brings the chapters up to date."""
    since = since or covered()
    span = [f"{since}..HEAD", "--", "concursus", "pyproject.toml"]
    log = subprocess.run(["git", "log", "--oneline", *span], cwd=HERE.parent, capture_output=True, text=True)
    if log.returncode:
        raise SystemExit(f"git does not know commit {since}: {log.stderr.strip()}")
    if not log.stdout.strip():
        return print(f"The program has not changed since {since}.")
    print(f"Changes to the program since {since}:\n{log.stdout}", flush=True)
    subprocess.run(["git", "--no-pager", "diff", "--stat", span[0], *span[1:]], cwd=HERE.parent)


def pictures():
    """One sheet per group of templates, each shape at its default dimensions."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from PIL import Image
    from concursus import plots
    from concursus.geometry import TEMPLATES
    from concursus.model import Model
    groups = {}
    for t in TEMPLATES.values():
        groups.setdefault(t.group, []).append(t)
    for g, ts in groups.items():
        if g == "1D":
            continue
        cols = 3 if len(ts) > 4 else len(ts)
        rows = -(-len(ts) // cols)
        fig, axes = plt.subplots(rows, cols, figsize=(4.2 * cols, 3.0 * rows), squeeze=False)
        for ax in axes.flat:
            ax.axis("off")
        for ax, t in zip(axes.flat, ts):
            one = plots.geometry(Model({"geometry": {"template": t.name}, "physics": []}))
            shot = io.BytesIO()
            one.savefig(shot, format="png", dpi=110, bbox_inches="tight")
            shot.seek(0)
            ax.imshow(plt.imread(shot))
            ax.set_title(t.name, fontsize=11, family="monospace")
            plt.close(one)
        fig.tight_layout()
        whole = io.BytesIO()
        fig.savefig(whole, format="png", dpi=110)
        plt.close(fig)
        whole.seek(0)       # 192 colours are plenty for line drawings and make the file a third of the size
        Image.open(whole).convert("RGB").quantize(192, dither=Image.Dither.NONE).save(HERE / "images" / f"templates-{slug(g)}.png")
        print(f"drew templates-{slug(g)}.png")


def main():
    p = argparse.ArgumentParser(description="Write the reference pages of the manual, or see whether they are up to date.")
    p.add_argument("--check", action="store_true")
    p.add_argument("--behind", action="store_true")
    p.add_argument("--pictures", action="store_true")
    a = p.parse_args()
    if a.behind:
        return behind()
    if a.check:
        old = outdated()
        print("Out of date: " + ", ".join(old) + ". Run python docs/generate.py" if old else "The reference pages are up to date.")
        return int(bool(old))
    if a.pictures:
        pictures()
    OUT.mkdir(exist_ok=True)
    for name, text in pages().items():
        (OUT / name).write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {len(PAGES)} pages in docs/reference/")


if __name__ == "__main__":
    sys.exit(main())
