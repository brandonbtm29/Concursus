"""The manual in docs/ has to say what the program does. How it is kept that way is told in docs/README.md."""
import importlib.util
import re
import shlex
import subprocess
from pathlib import Path

import pytest

from concursus import Model, solve
from concursus.cli import build_parser
from concursus.examples import EXAMPLES
from concursus.geometry import TEMPLATES
from concursus.model import TOP_KEYS, load_spec
from concursus.physics import PHYSICS
from concursus.validate import validate
from concursus.verification import CASES, load

DOCS = Path(__file__).resolve().parent.parent / "docs"
_spec = importlib.util.spec_from_file_location("manual_generate", DOCS / "generate.py")
generate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(generate)

CHAPTERS = {f.name: f.read_text(encoding="utf-8") for f in sorted(DOCS.glob("*.md"))}
PAGES = {**CHAPTERS, **{f"reference/{f.name}": f.read_text(encoding="utf-8") for f in sorted((DOCS / "reference").glob("*.md"))}}
ALL = "\n".join(CHAPTERS.values())
COMMANDS = build_parser()._subparsers._group_actions[0].choices


def blocks():
    """(chapter, number in the chapter, language, text, the outputs printed before the next model) of everything set as code."""
    for name, text in CHAPTERS.items():
        found = re.findall(r"^```(\w+)\n(.*?)^```", text, re.S | re.M)
        for i, (lang, body) in enumerate(found):
            shown = ""
            for kind, later in found[i + 1:]:
                if kind == "yaml" or shown:
                    break
                shown = later if kind == "text" and "Outputs" in later else ""
            yield name, i, lang, body, shown


def models(complete):
    out = []
    for name, i, lang, body, shown in blocks():
        if lang != "yaml":
            continue
        if ("\nphysics:" in body and body.startswith("name:")) == complete:
            out.append(pytest.param(body, shown, id=f"{name[:-3]}-{i}"))
    return out


@pytest.mark.parametrize("text, shown", models(True))
def test_printed_models_give_the_printed_numbers(text, shown, tmp_path):
    (tmp_path / "model.yaml").write_text(text, encoding="utf-8")
    spec = load_spec(tmp_path / "model.yaml")
    bad = [p for p in validate(spec) if p.level == "error"]
    assert not bad, bad[0].message
    spec.pop("plots", None)
    res = solve(Model(spec))
    got = res.outputs()
    assert bool(got) == bool(shown), "a model with outputs needs them printed below it, copied from a run"
    printed = dict(re.findall(r"^  (\w+) = (\S+)$", shown, re.M))
    assert set(printed) == set(got)
    for k, v in printed.items():
        assert got[k] == pytest.approx(float(v), rel=2e-3), k
    for field, b in res.balance().items():
        assert abs(b["gap"]) < 0.01, f"balance of {field}"


@pytest.mark.parametrize("text, shown", models(False))
def test_fragments_use_real_settings(text, shown, tmp_path):
    (tmp_path / "part.yaml").write_text(text, encoding="utf-8")
    spec = load_spec(tmp_path / "part.yaml")
    assert set(spec) <= TOP_KEYS
    common = {"type", "name", "domains", "initial", "boundaries", "per_domain", "label", "tag"}
    for ph in spec.get("physics", []):
        cls = PHYSICS[ph["type"]]
        known = {p.name for p in cls.params}
        assert set(ph) <= known | common, f"{cls.type} has no setting {set(ph) - known - common}"
        solved = set(ph.get("species", {})) if ph["type"] == "species" else set()
        for own in ph.get("per_domain", {}).values():
            assert set(own) <= known | solved
        for bcs in ph.get("boundaries", {}).values():
            for bc in bcs if isinstance(bcs, list) else [bcs]:
                kinds = {b.name: {p.name for p in b.params} for b in cls.bcs}
                assert bc["type"] in kinds, f"{cls.type} has no condition {bc['type']}"
                assert set(bc) <= kinds[bc["type"]] | {"type", "species"}
    geo = spec.get("geometry", {})
    if "template" in geo:
        assert set(geo.get("params", {})) <= set(TEMPLATES[geo["template"]].params)
    elif "shapes" in geo:
        assert Model({"geometry": geo, "physics": []}).mesh.ne > 0


def test_commands_are_read_by_the_program(capsys):
    load()
    lines = [(n, line) for n, _, lang, body, _ in blocks() if lang == "sh" for line in body.splitlines()
             if line.startswith("concursus ")]
    assert len(lines) > 30
    for name, line in lines:
        try:
            a = build_parser().parse_args(shlex.split(line)[1:])
        except SystemExit:
            pytest.fail(f"{name}: {line}\n{capsys.readouterr().err}")
        if a.cmd == "new":
            assert a.source in {**EXAMPLES, **TEMPLATES}, line
        if a.cmd == "verify":
            assert set(re.findall(r"^concursus verify (\w+)", line)) <= set(CASES), line
    for name, text in CHAPTERS.items():
        for cmd, rest in re.findall(r"`concursus (\w+)([^`\n]*)`", text):
            assert cmd in COMMANDS, f"{name}: concursus {cmd}"
            flags = set(re.findall(r"(?<!\S)--[\w-]+", rest))
            assert flags <= set(COMMANDS[cmd]._option_string_actions), f"{name}: concursus {cmd}{rest}"
        known = {o for c in COMMANDS.values() for o in c._option_string_actions} | {"--check", "--behind", "--pictures"}
        for code in re.findall(r"`([^`\n]*)`", re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)):
            assert set(re.findall(r"(?<!\S)--[a-z][\w-]*", code)) <= known, f"{name}: {code}"


def anchors(page):
    text = re.sub(r"^```.*?^```", "", PAGES[page], flags=re.S | re.M)
    return {generate.slug(h) for h in re.findall(r"^#+ (.+?)\s*$", text, re.M)}


@pytest.mark.parametrize("page", list(PAGES))
def test_links_lead_somewhere(page):
    text = re.sub(r"^```.*?^```", "", PAGES[page], flags=re.S | re.M)
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if re.match(r"https?:|mailto:", target):
            continue
        path, _, anchor = target.partition("#")
        there = ((DOCS / page).parent / path).resolve() if path else DOCS / page
        assert there.exists(), f"{page} links to {target}"
        if anchor:
            assert anchor in anchors(there.relative_to(DOCS).as_posix()), f"{page} links to {target}"


def test_no_page_or_picture_is_orphaned():
    linked = {((DOCS / name).parent / p).resolve() for name, text in PAGES.items() for p in re.findall(r"\]\(([^)#\s]+)", text)}
    files = {f.resolve() for f in [*DOCS.rglob("*.md"), *(DOCS / "images").iterdir()]} - {DOCS / "README.md"}
    assert not {f.name for f in files - linked}


@pytest.mark.parametrize("what, names", [("physics module", PHYSICS), ("example", EXAMPLES), ("command", COMMANDS)],
                         ids=["physics", "examples", "commands"])
def test_everything_is_mentioned_in_a_chapter(what, names):
    prose = re.sub(r"^```.*?^```", "", ALL, flags=re.S | re.M)
    code = "\n".join(re.findall(r"`([^`\n]+)`", prose) + [b for _, _, lang, b, _ in blocks() if lang == "sh"])
    missing = [n for n in names if not re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", code)]
    assert not missing, f"no chapter mentions the {what} {', '.join(missing)}"


def test_reference_pages_are_up_to_date():
    assert not generate.outdated(), "run python docs/generate.py"


def test_the_manual_names_the_commit_it_covers():
    assert f"`{generate.covered()}`" in CHAPTERS["README.md"]


def test_the_list_of_changes_finds_changes(capsys):
    old = "f868b6f"         # followed by commits that changed the program
    if subprocess.run(["git", "cat-file", "-e", old], cwd=DOCS, capture_output=True).returncode:
        pytest.skip("this copy does not hold the history")
    generate.behind(old)
    assert "Steep isotherms in a jar" in capsys.readouterr().out


def test_plain_punctuation():
    for name, text in PAGES.items():
        assert not re.search("[\u2013\u2014]", text), f"{name} has a long dash"
