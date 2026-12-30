"""The model file as one document: comment-keeping edits, the tree, the problems list and the file pane."""
import copy
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6 import QtCore, QtWidgets
except Exception:                                               # noqa: BLE001
    pytest.skip("PySide6 is not usable here", allow_module_level=True)

from concursus import yamlio
from concursus.examples import EXAMPLES
from concursus.gui.document import Document, dotted
from concursus.gui.filepane import FilePane, TextEditor, cli_twin
from concursus.gui.runner import quote
from concursus.gui.tree import ModelTree, ProblemsPanel, where

SMALL = """\
# A plate with one warm side
name: Plate          # shown in the title
geometry:
  template: rectangle
  params: {W: "40[mm]", H: "10[mm]"}   # width and height
parameters:
  T_hot: 273.15 + 25
  h_air: "35[W/(m^2*K)]"
materials:
  domain: aluminum
physics:
  - type: heat
    boundaries:
      left: {type: temperature, T: T_hot}
      right: {type: convection, h: h_air, T_ext: 293.15}   # to the room
outputs:
  T_mean: {kind: average, expr: T}
plots:
  - {expr: T, levels: 10}
"""


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def doc(app):
    d = Document()
    d.new(SMALL)
    return d


def text_of(name):
    return EXAMPLES[name]["file"].read_text()


def leaves(data, path=()):
    for k, v in data.items() if isinstance(data, dict) else enumerate(data) if isinstance(data, list) else ():
        yield path + (k,), v
        yield from leaves(v, path + (k,))


def edited(spec, path, value=None, delete=False):
    out = copy.deepcopy(spec)
    cur = out
    for k, nxt in zip(path, path[1:]):
        if isinstance(cur, dict) and cur.get(k) is None:
            cur[k] = [] if isinstance(nxt, int) else {}
        cur = cur[k]
    if delete:
        del cur[path[-1]]
    elif isinstance(cur, list) and path[-1] == len(cur):
        cur.append(value)
    else:
        cur[path[-1]] = value
    return out


# ---- yamlio
@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_edits_of_every_example_read_back(name):
    text = text_of(name)
    spec = yamlio.load(text)
    sets = [(("name",), "Another name"), (("mesh", "h"), "2[mm]"), (("mesh", "h"), 0.002), (("order",), 3),
            (("physics", 0, "boundaries", "somewhere"), {"type": "wall", "u": ["0", "1e-3"]}),
            (("physics", len(spec["physics"])), {"type": "heat", "Q": "0", "stabilise": True}),
            (("plots", len(spec.get("plots") or [])), {"expr": "T", "levels": 5}),
            (("sweeps", "one", "parameters", "L"), "0.1:0.2:3"), (("outputs", "extra"), {"kind": "max", "expr": "T"})]
    picked = list(leaves(spec))[::7]
    sets += [(p, "x*2[mm]") for p, _ in picked] + [(p, 1.5e-7) for p, _ in picked[::2]]
    for path, value in sets:
        assert yamlio.load(yamlio.set_value(text, path, value)) == edited(spec, path, value), (path, value)
    for path, _ in picked:
        assert yamlio.load(yamlio.delete_value(text, path)) == edited(spec, path, delete=True), path
    comments = [line.split("#", 1)[1] for line in text.splitlines() if " #" in line]
    out = yamlio.set_value(yamlio.set_value(text, ("name",), "Another name"), ("plots", 0, "title"), "A title")
    assert all(c in out for c in comments)
    assert yamlio.delete_value(text, ("nothing", "here")) == text


def test_comments_survive_on_touched_and_untouched_lines():
    out = yamlio.set_value(SMALL, ("name",), "Warm plate")
    assert "name: Warm plate          # shown in the title" in out
    assert out.replace("Warm plate", "Plate") == SMALL                  # nothing else moved
    out = yamlio.set_value(SMALL, ("physics", 0, "boundaries", "right", "h"), 12.5)
    assert "right: {type: convection, h: 12.5, T_ext: 293.15}   # to the room" in out
    # a change of structure goes through the round trip and still keeps every comment
    out = yamlio.set_value(SMALL, ("physics", 0, "boundaries", "top"), {"type": "flux", "q": "100"})
    out = yamlio.set_value(out, ("geometry", "params"), {"W": "50[mm]", "H": "10[mm]"})
    for c in ("# A plate with one warm side", "# shown in the title", "# width and height", "# to the room"):
        assert c in out
    assert 'params: {W: "50[mm]", H: "10[mm]"}   # width and height' in out
    assert yamlio.load(out)["physics"][0]["boundaries"]["top"] == {"type": "flux", "q": "100"}


def test_style_of_the_file_survives():
    text = SMALL + "on: yes\n"
    out = yamlio.set_value(text, ("mesh", "h"), "1[mm]")
    assert out.startswith(text) and out.endswith('mesh:\n  h: "1[mm]"\n')        # order kept, new key last
    spec = yamlio.load(out)
    assert spec["on"] == "yes" and list(spec)[-2:] == ["on", "mesh"]             # on and yes stay text
    assert "left: {type: temperature, T: T_hot}" in out and "T_hot: 273.15 + 25\n" in out
    # text with units needs no quotes, text that YAML would read as a number or a flag gets them
    out = yamlio.set_value(SMALL, ("parameters", "T_hot"), "30 degC")
    assert "T_hot: 30 degC\n" in out
    for value, written in (("300", 'T_cold: "300"'), (300, "T_cold: 300"), (1e-5, "T_cold: 1.0e-05"),
                           ("true", 'T_cold: "true"'), (True, "T_cold: true"), ("yes", "T_cold: yes"),
                           ("20[degC]", 'T_cold: "20[degC]"'), ([1, 2.5], "T_cold: [1, 2.5]")):
        out = yamlio.set_value(SMALL, ("parameters", "T_cold"), value)
        assert written + "\n" in out
        got = yamlio.load(out)["parameters"]["T_cold"]
        assert got == value and type(got) is type(value)
    # a quoted value stays quoted, a new entry among entries in braces is written in braces too
    assert 'h_air: "40"' in yamlio.set_value(SMALL, ("parameters", "h_air"), "40")
    out = yamlio.set_value(SMALL, ("outputs", "T_max"), {"kind": "max", "expr": "T"})
    assert "  T_max: {kind: max, expr: T}\n" in out
    # a long line is not wrapped, and a file with its own indentation keeps it
    wide = "notes: " + "word " * 80 + "end\nphysics:\n- type: heat\n  boundaries:\n      left: {type: insulated}\n"
    out = yamlio.set_value(wide, ("physics", 1), {"type": "flow", "inertia": False})
    assert out == wide + "- type: flow\n  inertia: false\n"
    out = yamlio.set_value(wide, ("physics", 0, "boundaries", "right"), {"type": "flux", "q": 1})
    assert out.startswith(wide.splitlines()[0] + "\n") and "\n      right: {type: flux, q: 1}\n" in out


def test_dump_and_insert_and_copy():
    data = {"name": "x", "on": "yes", "flag": True, "word": "true", "physics": [{"type": "heat", "k": [1, 2.0]}],
            "geometry": {"template": "rectangle", "params": {"w": "1[mm]"}}}
    text = yamlio.dump(data)
    assert yamlio.load(text) == data
    assert "geometry:\n  template: rectangle\n  params:\n    w: \"1[mm]\"\n" in text and "k: [1, 2.0]" in text
    out = yamlio.insert_value(SMALL, ("plots", 0), {"expr": "qx"})
    assert [p["expr"] for p in yamlio.load(out)["plots"]] == ["qx", "T"]
    out = yamlio.insert_value(SMALL, ("parameters", "T_mid"), 300, after="T_hot")
    assert list(yamlio.load(out)["parameters"]) == ["T_hot", "T_mid", "h_air"]
    out = yamlio.copy_value(SMALL, ("physics", 0), ("physics", 1))
    assert out.count("left: {type: temperature, T: T_hot}") == 2 and len(yamlio.load(out)["physics"]) == 2
    assert yamlio.set_value("", ("mesh", "h"), 0.1) == "mesh:\n  h: 0.1\n"
    assert yamlio.set_value("# notes\n", ("name",), "x") == "# notes\nname: x\n"


def test_line_spans():
    spans = yamlio.line_spans(SMALL)
    lines = SMALL.splitlines()
    assert spans[("name",)] == (1, 1) and lines[1].startswith("name:")
    assert spans[("geometry",)] == (2, 4)
    assert spans[("geometry", "params", "W")] == (4, 4)                         # a key inside braces
    first = lines.index("physics:")
    assert spans[("physics",)] == (first, first + 4)
    assert spans[("physics", 0)] == (first + 1, first + 4)                      # a list item
    assert spans[("physics", 0, "boundaries")] == (first + 2, first + 4)        # a nested key
    assert spans[("physics", 0, "boundaries", "right")] == (first + 4, first + 4)
    assert spans[("plots", 0)] == (len(lines) - 1, len(lines) - 1)
    folded = yamlio.line_spans("notes: >\n  two\n  lines\n\nmesh:\n  h: 1\n")
    assert folded[("notes",)] == (0, 2) and folded[("mesh",)] == (4, 5)
    packed = yamlio.line_spans(text_of("packed_column"))
    rows = text_of("packed_column").splitlines()
    a, b = packed[("physics", 1, "boundaries", "inlet")]
    assert a == b and rows[a].strip().startswith("inlet: {type: inflow")
    a, b = packed[("study", "steps", 1)]
    assert a == b and "transient" in rows[a]
    assert yamlio.line_spans("a: [1,\n") == {}


# ---- the document
def test_set_then_undo_restores_the_exact_text(doc):
    seen = []
    doc.changed.connect(lambda: seen.append(doc.text))
    assert not doc.dirty and doc.get(("physics", 0, "boundaries", "left", "T")) == "T_hot"
    assert doc.set(("physics", 0, "boundaries", "left", "T"), "310")
    assert doc.set(("mesh", "h"), "2[mm]") and doc.set(("mesh", "h"), "2[mm]")       # the second changes nothing
    assert doc.get(("mesh", "h")) == "2[mm]" and doc.dirty and doc.undo_stack.count() == 2 and len(seen) == 2
    at = doc.text.splitlines().index("materials:") - 1                   # a new section goes where it usually is
    assert doc.span(("mesh",)) == (at - 1, at) and doc.span(("mesh", "h")) == (at, at)
    assert doc.text.splitlines()[at - 1:at + 1] == ["mesh:", '  h: "2[mm]"']
    assert doc.insert(("plots", 0), {"expr": "qx"}) and doc.get(("plots", 0, "expr")) == "qx"
    assert doc.remove(("plots", 0)) and doc.set(("mesh",), None) and doc.get(("mesh",)) is None
    assert doc.undo_stack.count() == 5
    while doc.undo_stack.canUndo():
        doc.undo_stack.undo()
    assert doc.text == SMALL and not doc.dirty
    doc.undo_stack.redo()
    assert doc.get(("physics", 0, "boundaries", "left", "T")) == "310" and "# to the room" in doc.text


def test_a_step_back_keeps_the_same_entry_selected(doc):
    """Another view stood in its place, and the next edit went into that one."""
    views = [{"expr": "T", "title": "A"}, {"expr": "T", "title": "B"}]
    doc.set(("plots",), views)
    doc.select(("plots", 0))
    doc.insert(("plots", 1), dict(views[0]))
    doc.select(("plots", 1))
    doc.undo_stack.undo()                                                # the copy goes away
    assert doc.selection == ("plots", 0) and doc.get((*doc.selection, "title")) == "A"
    doc.remove(("plots", 0))
    doc.select(("plots", 0))
    assert doc.get((*doc.selection, "title")) == "B"
    doc.undo_stack.undo()                                                # A comes back before B
    assert doc.selection == ("plots", 1) and doc.get((*doc.selection, "title")) == "B"
    doc.undo_stack.redo()
    assert doc.selection == ("plots", 0) and doc.get((*doc.selection, "title")) == "B"


def test_a_new_name_is_followed(doc):
    """Undo, Redo and an edit of the text left the form of a name that was gone, and an edit there made a second entry."""
    doc.select(("outputs", "T_mean"))
    text = doc.text
    doc.set_text(text.replace("T_mean", "T_avg"))
    assert doc.selection == ("outputs", "T_avg")
    doc.select(("mesh",))
    doc.undo_stack.undo()
    assert doc.selection == ("mesh",) and doc.text == text
    doc.select(("outputs", "T_mean"))
    doc.undo_stack.redo()
    assert doc.selection == ("outputs", "T_avg")
    row = "{kind: average, expr: T}\n"
    doc.set_text(text.replace("  T_mean: " + row, "  other: " + row + "  more: " + row))
    assert doc.node(doc.selection) is not None                           # gone for good: what is nearest


def test_load_and_save(app, tmp_path):
    f = tmp_path / "plate.yaml"
    f.write_text(SMALL)
    d = Document()
    d.load(f)
    assert d.path == f and d.text == SMALL and not d.dirty and d.nodes().label == "Plate"
    d.set(("name",), None)
    assert d.dirty and d.nodes().label == "plate.yaml"
    d.save()
    assert not d.dirty and "name" not in yamlio.load(f.read_text())
    d.save(tmp_path / "copy.yaml")
    assert d.path.name == "copy.yaml" and (tmp_path / "copy.yaml").read_text() == d.text


@pytest.mark.parametrize("name", ["packed_column", "busbar"])
def test_node_tree_of_an_example(app, name):
    d = Document()
    d.load(EXAMPLES[name]["file"])
    root = d.nodes()
    assert (root.path, root.kind, root.label) == ((), "model", EXAMPLES[name]["title"])
    assert [(n.kind, n.path) for n in root.children] == [
        ("parameters", ("parameters",)), ("geometry", ("geometry",)), ("materials", ("materials",)),
        ("physics_group", ("physics",)), ("mesh", ("mesh",)), ("study", ("study",)), ("outputs", ("outputs",)),
        ("plots", ("plots",)), ("sweeps", ("sweeps",))]
    todo, kinds = [root], {}
    while todo:
        n = todo.pop()
        kinds.setdefault(n.kind, []).append(n)
        todo += n.children
        assert (d.get(n.path) is None) == (n.status == "off"), n          # every node is one key of the file
        assert n.status in ("ok", "off") and d.node(n.path) == n
        if n.path and n.status != "off":
            assert d.span(n.path) is not None
    assert kinds["sweeps"][0].status == "off" and not kinds["sweeps"][0].children
    by_path = {n.path: n for nodes in kinds.values() for n in nodes}
    if name == "packed_column":
        assert by_path[("geometry",)].hint == "Packed column with end spaces"
        assert [n.label for n in kinds["physics"]][::-1] == ["Laminar flow", "Packed bed with adsorption"]
        assert by_path[("physics", 0, "boundaries", "inlet")].label == "inlet: Developed inlet"
        assert by_path[("physics", 1, "boundaries", "inlet")].kind == "boundary"
        assert sorted(n.path for n in kinds["step"]) == [("study", "steps", 0), ("study", "steps", 1)]
        assert by_path[("study", "steps", 1)].label == "Step 2: Time-dependent"
        assert sorted(n.path[1] for n in kinds["output"]) == ["c_out", "held_mol", "leaving_mol_s", "pressure_drop_Pa"]
        assert [by_path[("plots", k)].label for k in range(3)] == ["c_out, history", "c, heat map", "speed, heat map"]
        assert by_path[("materials", "all")].kind == "material"
        assert d.domains() == ["inlet_space", "bed", "outlet_space"] and "outlet" in d.boundaries()
        assert {"Q_flow", "Rin", "c", "p", "speed"} <= set(d.names()) and d.quantities()[0] == "u"
    else:
        assert by_path[("geometry",)].hint == "Shape list" and by_path[("study",)].status == "off"
        assert len(kinds["physics"]) == 3 and len(kinds["boundary"]) == 6
        assert by_path[("physics", 1, "boundaries", "left")].label == "left: Temperature"
        assert by_path[("materials", "bar")].hint == "copper"
        assert d.domains() == ["bar"] and set(d.boundaries()) == {"top", "notch", "right", "bottom", "left"}


def test_nodes_for_other_layouts(doc):
    doc.set(("physics", 0, "boundaries", "top"), [{"type": "convection", "h": "5", "T_ext": "300"},
                                                  {"type": "radiation", "emissivity": "0.9", "T_amb": "300"}])
    doc.set(("sweeps", "widths"), {"parameters": {"h_air": "10,20"}, "combine": "all", "keep": True})
    doc.set(("materials",), "copper")
    paths = {n.path: n for n in doc.nodes().children[3].children[0].children}
    assert paths[("physics", 0, "boundaries", "top", 1)].label == "top: Radiation to surroundings"
    assert doc.node(("sweeps", "widths")).hint == "h_air" and doc.node(("materials",)).hint == "copper everywhere"
    assert doc.nearest(("physics", 0, "boundaries", "top", 1, "T_amb")) == ("physics", 0, "boundaries", "top", 1)
    assert doc.nearest(("mesh", "h")) == ("mesh",) and doc.nearest(("order",)) == ()
    doc.set(("geometry", "template"), "no_such_shape")
    assert doc.domains() == [] and doc.boundaries() == [] and "T_hot" in doc.names()


def test_a_wrong_boundary_name_marks_the_node_and_its_parents(doc):
    doc.validate_now()
    assert doc.nodes().status == "ok", [p.message for p in doc.problems]
    doc.set(("physics", 0, "boundaries", "nowhere"), {"type": "insulated"})
    doc.validate_now()
    assert doc.problems_at(("physics", 0, "boundaries", "nowhere")) and not doc.problems_at(("materials",))
    root = doc.nodes()
    physics = root.children[3]
    assert root.status == physics.status == physics.children[0].status == "error"
    assert {n.label: n.status for n in physics.children[0].children} == {
        "left: Temperature": "ok", "right: Convective cooling": "ok", "nowhere: Insulated or outflow": "error"}
    others = [n.status for n in root.children if n.kind != "physics_group"]
    assert others == ["ok"] * 3 + ["off"] * 2 + ["ok"] * 2 + ["off"]


def test_checking_waits_for_a_pause(doc):
    from PySide6 import QtTest
    heard = []
    doc.problems_changed.connect(lambda: heard.append(len(doc.problems)))
    doc.set(("geometry", "template"), "no_such_shape")
    doc.set(("geometry", "template"), "no_such_shape_either")
    assert not heard and not doc.problems
    QtTest.QTest.qWait(500)
    assert len(heard) == 1 and doc.problems and doc.nodes().status == "error"


def test_a_syntax_error_keeps_the_last_good_tree(doc):
    before = doc.nodes()
    doc.set_text(SMALL.replace("params: {W", "params: {{W"))
    doc.validate_now()
    assert doc.spec is None and doc.span(("name",)) is None
    assert any(p.line in (4, 5) for p in doc.problems) and all(tuple(p.path) == () for p in doc.problems)
    after = doc.nodes()
    assert after.status == "error" and after.label == before.label
    assert [(n.kind, n.path, n.label) for n in after.children[3].children[0].children] == \
        [(n.kind, n.path, n.label) for n in before.children[3].children[0].children]
    assert doc.get(("name",)) == "Plate"                                 # the last value that could be read
    text = doc.text
    assert doc.set(("name",), "Other") is False and doc.remove(("name",)) is False and doc.text == text
    assert any("Fix it in the text editor first" in p.message and tuple(p.path) == () for p in doc.problems)
    doc.undo_stack.undo()
    doc.validate_now()
    assert doc.spec is not None and doc.text == SMALL and doc.set(("name",), "Other")
    doc.set_text("- just\n- a list\n")
    doc.validate_now()
    assert doc.spec is None and doc.problems and doc.nodes().label == "Other"


# ---- the file pane and the editor
def test_cli_twin():
    assert cli_twin(("mesh", "h"), 0.002) == "concursus run model.yaml --set mesh.h=0.002"
    q = quote                                                   # single quotes, or double ones on Windows
    assert cli_twin(("parameters", "L"), "3[mm]", "my model.yaml") == \
        f"concursus run {q('my model.yaml')} --set {q('L=3[mm]')}"
    assert q("my model.yaml") == ('"my model.yaml"' if os.name == "nt" else "'my model.yaml'") and q("T") == "T"
    assert cli_twin(("physics", 0, "boundaries", "inlet", "T"), "25 degC") == \
        f"concursus run model.yaml --set {q('physics.0.boundaries.inlet.T=25 degC')}"
    assert cli_twin(("geometry", "params", "W"), 1e-05) == "concursus run model.yaml --set geometry.params.W=1e-05"
    assert cli_twin(("physics", 1, "stabilise"), False) == "concursus run model.yaml --set physics.1.stabilise=false"
    assert cli_twin(("physics", 0, "boundaries", "inlet"), {"type": "wall"}) == "concursus check model.yaml"
    assert cli_twin(("physics", 0), None) == cli_twin((), None) == cli_twin(("order",), 3) == "concursus check model.yaml"
    from concursus.model import with_values
    spec = with_values(yamlio.load(SMALL), {"physics.0.boundaries.right.h": 12.0, "T_hot": "30 degC"})
    assert spec["physics"][0]["boundaries"]["right"]["h"] == 12.0 and spec["parameters"]["T_hot"] == "30 degC"
    assert dotted(("physics", 0, "boundaries", "inlet")) == "physics[0].boundaries.inlet"


def test_file_pane_marks_the_selected_lines(doc):
    pane = FilePane(doc)
    assert pane.view.isReadOnly() and pane.view.text() == SMALL and pane.command() == "concursus check model.yaml"
    doc.select(("physics", 0, "boundaries", "right"))
    row = SMALL.splitlines().index("physics:") + 4
    assert pane.view.soft == (row, row) and len(pane.view.extraSelections()) == 1
    assert pane.caption.text().startswith("physics[0].boundaries.right") and f"line {row + 1}" in pane.caption.text()
    doc.set(("physics", 0, "boundaries", "right", "h"), "12")
    assert pane.view.text() == doc.text and 'h: "12"' in pane.view.text()
    assert pane.command() == "concursus run model.yaml --set physics.0.boundaries.right.h=12"
    doc.select(("physics", 0))
    assert pane.view.soft == (row - 3, row) and pane.command() == "concursus check model.yaml"
    doc.select(("mesh",))
    assert pane.view.soft is None and "not in the file yet" in pane.caption.text()
    pane.show_path(("parameters", "T_hot"))
    assert pane.view.soft == (6, 6) and pane.command() == f"concursus run model.yaml --set {quote('T_hot=273.15 + 25')}"
    doc.path = "/models/plate one.yaml"
    pane.show_path(None)
    doc.set(("mesh", "h"), 0.5)
    assert pane.command() == f"concursus run {quote('/models/plate one.yaml')} --set mesh.h=0.5"


def test_text_editor_and_document_follow_each_other(doc):
    ed = TextEditor(doc)
    assert ed.edit.text() == SMALL
    cur = ed.edit.textCursor()
    at = SMALL.index("T_hot:") + 5
    cur.setPosition(at)
    ed.edit.setTextCursor(cur)
    doc.set(("outputs", "T_mean", "kind"), "max")                       # a change from elsewhere, below the cursor
    assert ed.edit.text() == doc.text and ed.edit.textCursor().position() == at
    assert doc.undo_stack.count() == 1 and not ed._timer.isActive()     # pulling in is not an edit of ours
    ed.edit.insertPlainText("2")                                        # typing: T_hot becomes T_hot2
    assert ed._timer.isActive() and "T_hot2" not in doc.text
    ed.flush()
    assert doc.get(("parameters", "T_hot2")) == "273.15 + 25" and doc.undo_stack.count() == 2
    assert ed.edit.text() == doc.text
    ed.flush()
    assert doc.undo_stack.count() == 2
    doc.undo_stack.undo()
    assert ed.edit.text() == doc.text and "T_hot2" not in doc.text
    assert ed.edit.textCursor().position() == at and not ed._timer.isActive()
    ed.edit.setPlainText(SMALL.replace("params: {W", "params: {{W"))
    ed.flush()
    doc.validate_now()
    assert ed.edit.fault in (4, 5) and not ed.fault.isHidden() and ed.fault.text()
    assert any(s.format.underlineStyle() == s.format.UnderlineStyle.WaveUnderline for s in ed.edit.extraSelections())
    ed.edit.setPlainText(SMALL)
    ed.flush()
    doc.validate_now()
    assert ed.edit.fault is None and ed.fault.isHidden() and doc.spec is not None


def test_typing_reaches_the_document_after_a_pause(doc):
    from PySide6 import QtTest
    ed = TextEditor(doc)
    ed.edit.moveCursor(ed.edit.textCursor().MoveOperation.End)
    QtTest.QTest.keyClicks(ed.edit, "mesh:")
    QtTest.QTest.keyClick(ed.edit, QtCore.Qt.Key.Key_Return)
    QtTest.QTest.keyClick(ed.edit, QtCore.Qt.Key.Key_Tab)
    QtTest.QTest.keyClicks(ed.edit, "h: 0.5")
    assert doc.text == SMALL
    QtTest.QTest.qWait(600)
    assert doc.text == SMALL + "mesh:\n  h: 0.5" and doc.get(("mesh", "h")) == 0.5 and doc.undo_stack.count() == 1


# ---- the tree and the problems list
def test_tree_follows_the_selection(doc):
    tree = ModelTree(doc)
    labels = [tree.topLevelItem(0).child(k).text(0) for k in range(tree.topLevelItem(0).childCount())]
    assert tree.topLevelItem(0).text(0) == "Plate"
    assert labels == ["Parameters", "Shape", "Materials", "Physics", "Mesh", "Study", "Outputs", "Views", "Sweeps"]
    doc.select(("physics", 0, "boundaries", "right"))
    assert tree.currentItem().text(0) == "right: Convective cooling" and tree.selected_path() == doc.selection
    doc.select(("physics", 0, "boundaries", "right", "h"))               # a setting inside: its node stays shown
    assert tree.currentItem().text(0) == "right: Convective cooling"
    assert doc.selection == ("physics", 0, "boundaries", "right", "h")
    heard = []
    doc.selected.connect(heard.append)
    tree.setCurrentItem(tree._items[("outputs", "T_mean")])              # a click in the tree
    assert doc.selection == ("outputs", "T_mean") and heard == [("outputs", "T_mean")]
    tree._items[("physics",)].setExpanded(False)
    doc.set(("name",), "Renamed")
    assert tree.topLevelItem(0).text(0) == "Renamed" and not tree._items[("physics",)].isExpanded()
    assert tree.selected_path() == ("outputs", "T_mean") and heard == [("outputs", "T_mean")]
    assert not tree._items[("mesh",)].icon(0).isNull()


def test_tree_adds_duplicates_and_deletes(doc):
    from concursus.physics import PHYSICS
    tree = ModelTree(doc)
    assert tree.add_boundary(0, "top", "convection")
    assert doc.selection == ("physics", 0, "boundaries", "top")
    assert doc.get(doc.selection) == {"type": "convection", "h": "10", "T_ext": "293.15"}        # defaults in full
    assert '      top: {type: convection, h: "10", T_ext: "293.15"}\n' in doc.text
    assert tree.add_boundary(0, "top", "radiation") and doc.selection == ("physics", 0, "boundaries", "top", 1)
    assert [bc["type"] for bc in doc.get(("physics", 0, "boundaries", "top"))] == ["convection", "radiation"]
    assert tree.add_physics("solid") and doc.selection == ("physics", 1)
    solid = doc.get(("physics", 1))
    assert solid["type"] == "solid" and solid["domains"] == ["domain"]
    assert solid["E"] == "mat.E" and solid["large"] is False
    assert tree.add_parameter() and doc.get(("parameters", "p1")) == 1 and doc.selection == ("parameters",)
    assert tree.add_material("all", "copper") and doc.get(("materials", "all")) == "copper"
    assert tree.add_output() and doc.get(("outputs", "output1")) == {"kind": "average", "expr": "T"}
    assert tree.add_plot() and doc.get(("plots", 1)) == {"expr": "T"} and doc.selection == ("plots", 1)
    assert tree.add_sweep()
    assert doc.get(("sweeps", "sweep1")) == {"parameters": {"T_hot": "273.15 + 25"}, "combine": "all", "keep": True}
    assert tree.add_step() and tree.add_step() and [s["type"] for s in doc.get(("study", "steps"))] == ["stationary"] * 2
    doc.validate_now()
    assert not [p for p in doc.problems if p.level == "error"], [p.message for p in doc.problems]
    assert tree.currentItem().text(0).startswith("Step 2") and "# to the room" in doc.text
    # every module can be added with its defaults and none of them is refused as a setting
    for kind in PHYSICS:
        d = Document()
        d.new("geometry: {template: rectangle}\nmaterials: {domain: water}\n")
        assert ModelTree(d).add_physics(kind)
        d.validate_now()
        assert not [p for p in d.problems if "unknown setting" in p.message], (kind, [p.message for p in d.problems])
    # duplicate
    assert tree.duplicate(("outputs", "T_mean")) and doc.selection == ("outputs", "T_mean_copy")
    assert list(doc.get(("outputs",))) == ["T_mean", "T_mean_copy", "output1"]
    assert "  T_mean_copy: {kind: average, expr: T}\n" in doc.text
    assert tree.duplicate(("plots", 0)) and doc.get(("plots", 1)) == doc.get(("plots", 0))
    assert len(doc.get(("plots",))) == 3
    assert tree.duplicate(("physics", 0, "boundaries", "left"))
    assert doc.selection == ("physics", 0, "boundaries", "bottom")
    assert not tree.duplicate(("mesh",)) and not tree.duplicate(())
    # delete, with the selection moving to what is left
    before = doc.text
    doc.select(("physics", 0, "boundaries", "bottom"))
    assert tree.delete_selected() and doc.get(("physics", 0, "boundaries", "bottom")) is None
    assert doc.selection == ("physics", 0) and tree.currentItem().text(0) == "Heat transfer"
    assert tree.delete(("plots", 1)) and len(doc.get(("plots",))) == 2
    assert tree.delete(("sweeps",)) and doc.node(("sweeps",)).status == "off"
    assert not tree.delete(("mesh",)) and not tree.delete(())
    for _ in range(3):
        doc.undo_stack.undo()
    assert doc.text == before
    # the menus offer what fits the node
    menu = QtWidgets.QMenu()

    def offers(path, **how):
        return [a.text() for a in tree.fill_menu(menu, path, **how).actions() if a.text()]

    assert offers(("physics", 0)) == ["Add a boundary condition", "Add a physics module", "Duplicate", "Delete"]
    assert offers(("outputs", "T_mean"), adds_only=True) == ["Add an output"]
    assert offers(()) == ["Add a parameter", "Add a material", "Add a physics module", "Add an output", "Add a view",
                          "Add a sweep", "Duplicate", "Delete"]
    assert not menu.actions()[-1].isEnabled()                            # the model itself cannot be deleted
    sub = tree.fill_menu(menu, ("physics", 0)).actions()[0].menu()
    assert [a.text() for a in sub.actions()] == doc.boundaries()
    assert "Convective cooling" in [a.text() for a in sub.actions()[0].menu().actions()]
    sub.actions()[0].menu().actions()[0].trigger()                       # a second condition on the first boundary
    assert doc.get(("physics", 0, "boundaries", doc.boundaries()[0], 1, "type")) == "temperature"
    doc.set_text("a: [1,\n")
    assert offers(("physics", 0)) == ["Fix the file text first"]


def test_problems_panel(doc):
    panel = ProblemsPanel(doc)
    heard = []
    panel.counts_changed.connect(lambda errors, warnings: heard.append((errors, warnings)))
    doc.validate_now()
    assert panel.count() == 0 and panel.counts() == (0, 0) and heard == [(0, 0)] and not panel.empty.isHidden()
    doc.set(("physics", 0, "boundaries", "nowhere"), {"type": "temperature", "T": "300"})
    doc.set(("outputs", "T_mean", "on"), "no_such_place")
    doc.validate_now()
    assert panel.count() == len(doc.problems) == panel.list.topLevelItemCount() >= 2
    assert heard[-1] == panel.counts() and panel.counts()[0] >= 2 and panel.empty.isHidden()
    rows = [panel.list.topLevelItem(k) for k in range(panel.count())]
    row = next(r for r in rows if "nowhere" in r.text(0))
    assert row.text(1).startswith("Physics 1 > nowhere") and not row.icon(0).isNull()
    panel.list.itemClicked.emit(row, 0)
    assert doc.selection == ("physics", 0, "boundaries", "nowhere")
    assert where(("physics", 0, "boundaries", "inlet", "T")) == "Physics 1 > inlet > T"
    assert where(("study", "steps", 1, "t_end")) == "Study > Step 2 > t_end" and where(("mesh", "h")) == "Mesh > h"
    assert where(("plots", 2, "expr")) == "View 3 > expr" and where(("geometry", "params", "W")) == "Shape > W"
    assert where((), 11) == "Line 12 of the file" and where(()) == "The model file"
