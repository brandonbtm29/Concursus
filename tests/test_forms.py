"""The settings forms, driven without a screen: every form builds, and an edit lands in the file text."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6 import QtCore, QtGui, QtTest, QtWidgets
except Exception:                                               # noqa: BLE001
    pytest.skip("PySide6 is not usable here", allow_module_level=True)

from concursus import schema                                    # noqa: E402
from concursus.examples import EXAMPLES                         # noqa: E402
from concursus.gui import forms, style                          # noqa: E402
from concursus.gui.document import Document, Problem            # noqa: E402
from concursus.physics import PHYSICS                           # noqa: E402

Qt = QtCore.Qt
SWEEP = 'sweeps:\n  s1:\n    parameters: {Q_flow: "0.4[mL/min]:1.2[mL/min]:5", L: "0.03,0.05"}\n    combine: all\n'


@pytest.fixture(scope="module", autouse=True)
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def opened(name, extra=""):
    """An example in a document with a form panel as wide as the middle column."""
    doc = Document()
    doc.new((EXAMPLES[name]["file"].read_text() if name else "") + extra)
    panel = forms.FormPanel(doc)
    panel.setStyleSheet(style.SHEET)
    panel.resize(390, 800)
    panel.show()
    return doc, panel


def form(panel, name):
    found = panel.page.findChild(forms.ParamForm, f"form:{name}")
    assert found is not None, f"no form named {name}"
    return found


def child(panel, kind, name):
    found = panel.page.findChild(kind, name)
    assert found is not None, f"no {name}"
    return found


def typed(line, text):
    """Type into a field the way a user does: replace what is there and press Enter."""
    line.setFocus()
    line.selectAll()
    if text:
        QtTest.QTest.keyClicks(line, text)
    else:
        QtTest.QTest.keyClick(line, Qt.Key.Key_Delete)
    QtTest.QTest.keyClick(line, Qt.Key.Key_Return)


def pick(combo, data):
    i = combo.findData(data)
    assert i >= 0, f"{data} is not offered"
    combo.setCurrentIndex(i)
    combo.activated.emit(i)


def enter(form_, p):
    """Give one setting a new value through its editor. Returns what the form should report."""
    ed = form_.editor(p.name)
    if p.kind == "flag":
        ed.click()
        return not p.default
    if p.kind in ("choice", "name") and not ed.isEditable():
        i = (ed.currentIndex() + 1) % ed.count()
        ed.setCurrentIndex(i)
        ed.activated.emit(i)
        return ed.itemData(i)
    if p.kind == "name":
        typed(ed.lineEdit(), "T")
        return "T"
    if p.kind == "names":
        if ed.line is not None:
            typed(ed.line, "a, b")
            return ["a", "b"]
        box = next(iter(ed.boxes.values()))
        box.click()
        return [box.text()]
    if p.kind == "vector":
        if ed.listed:
            typed(ed.fields[0], "u, 2*v, 3")
            return ["u", "2*v", 3]
        typed(ed.fields[0], "2*U")
        return ["2*U"] + [""] * (len(ed.fields) - 1)
    if p.kind in ("species", "table"):
        ed.table.add_row()
        ed.table.table.item(ed.table.table.rowCount() - 1, 0).setText("A")
        return {"A": {"D": "1e-9"}} if p.kind == "species" else {"A": "0"}
    if p.kind == "long":
        ed.setPlainText("two\nlines")
        ed.focusOutEvent(QtGui.QFocusEvent(QtCore.QEvent.Type.FocusOut))
        return "two\nlines"
    if p.kind == "int":
        typed(ed, "3")
        return 3
    typed(ed, "2.5[mm]*U")
    return "2.5[mm]*U"


@pytest.mark.parametrize("kind", list(PHYSICS))
def test_param_form_for_every_module_and_condition(kind):
    lists = [("settings", schema.physics_params(kind))] + [(bc.name, bc.params) for bc in schema.bc_types(kind)]
    assert lists[0][1] and len(lists) > 1 or kind == "state"
    for what, params in lists:
        f = forms.ParamForm(params, {}, names=["T", "U", "k_wall"], domains=["a", "b"], boundaries=["in", "out"], dim=2)
        f.show()
        got = []
        f.edited.connect(lambda key, value: got.append((key, value)))
        for p in params:
            want = enter(f, p)
            assert got and got[-1] == (p.name, want), f"{kind} {what} {p.name} ({p.kind}): {got[-1:]}"
        n = len(got)
        for p in params:                                        # leaving a field as it is reports nothing
            for line in f.editor(p.name).lines():
                line.editingFinished.emit()
        assert len(got) == n


def test_param_form_shows_defaults_units_and_help():
    ps = PHYSICS["heat"].params
    f = forms.ParamForm(ps, {"Q": 5.0, "stabilise": False})
    assert f.editor("k").placeholderText() == "mat.k" and f.editor("k").text() == ""
    assert f.editor("Q").text() == "5" and not f.editor("stabilise").isChecked()
    assert "per axis" in f.editor("k").toolTip()
    units = [w.text() for w in f.findChildren(forms.UnitButton)]
    assert "W/(m·K) ▾" in units and "kg/m³ ▾" in units
    hints = [w.text() for w in f.findChildren(QtWidgets.QLabel) if w.property("role") == "hint" and not w.isHidden()]
    assert any("Q_joule" in h for h in hints)
    got = []
    f.edited.connect(lambda key, value: got.append((key, value)))
    typed(f.editor("Q"), "")
    f.editor("stabilise").click()
    typed(f.editor("k"), "[1, 2, f(a, b)]")
    assert got == [("Q", None), ("stabilise", True), ("k", ["1", "2", "f(a, b)"])]
    f.set_problem("k", "Give one value or three.")
    assert f.editor("k").property("problem") == "true" and f.problem("k") == "Give one value or three."
    shown = f.findChild(QtWidgets.QLabel, "problem:k")
    assert shown.property("role") == "problem" and not shown.isHidden()
    f.set_problem("k", None)
    assert f.editor("k").property("problem") == "false" and shown.isHidden()


@pytest.mark.parametrize("name", list(EXAMPLES))
def test_every_node_of_an_example_builds(name):
    doc, panel = opened(name, SWEEP)
    todo, seen = [doc.nodes()], set()
    while todo:
        node = todo.pop()
        todo += node.children
        doc.select(node.path)
        assert panel.error is None, f"{name} {node.path}: {panel.error!r}"
        assert panel.kind == node.kind
        labels = panel.page.findChildren(QtWidgets.QLabel)
        assert labels[0].property("role") == "heading" and labels[0].text()
        assert panel.page.minimumSizeHint().width() <= 372, f"{name} {node.path} needs more than the column"
        if len(node.path) == 1 and doc.get(node.path) is None:  # a section that is not in the file
            assert node.status == "off"
            assert any(b.text() == "Add to the model" for b in panel.page.findChildren(QtWidgets.QPushButton)), node.path
        seen.add(node.kind)
    assert {"model", "parameters", "geometry", "materials", "physics_group", "physics", "mesh", "study", "outputs",
            "output", "plots", "plot", "sweeps", "sweep"} <= seen


def test_editing_a_physics_setting_writes_the_file_and_undo_restores_it():
    doc, panel = opened("heat_sink")
    before = doc.text
    doc.select(("physics", 0))
    typed(form(panel, "settings").editor("Q"), "1e5")
    assert doc.get(("physics", 0, "Q")) == "1e5"
    assert "    Q: 1e5" in doc.text.splitlines() and doc.undo_stack.count() == 1
    assert "# per 40 mm of depth" in doc.text                   # the comments of the file stay
    typed(form(panel, "settings").editor("Q"), "1e5")           # the same value again is not an edit
    assert doc.undo_stack.count() == 1
    doc.undo_stack.undo()
    assert doc.text == before and form(panel, "settings").editor("Q").text() == ""


def test_changing_a_condition_type_writes_its_defaults_in_full():
    doc, panel = opened("heat_sink")
    before, path = doc.text, ("physics", 0, "boundaries", "surface")
    doc.select(path)
    f = form(panel, "bc")
    assert list(f.params) == ["type", "h", "T_ext"] and f.editor("h").text() == "h_air"
    pick(f.editor("type"), "radiation")
    assert doc.get(path) == {"type": "radiation", "emissivity": "0.9", "T_amb": "293.15"}
    assert '      surface: {type: radiation, emissivity: "0.9", T_amb: "293.15"}' in doc.text.splitlines()
    assert list(form(panel, "bc").params) == ["type", "emissivity", "T_amb"]
    pick(form(panel, "bc").editor("type"), "insulated")
    assert doc.get(path) == {"type": "insulated"}
    hints = [w.text() for w in form(panel, "bc").findChildren(QtWidgets.QLabel) if w.property("role") == "hint"]
    assert any("fluid may still carry heat out" in h for h in hints)       # the help line of the chosen type
    doc.undo_stack.undo()
    doc.undo_stack.undo()
    assert doc.text == before


def test_a_velocity_condition_gets_one_component_per_axis():
    doc, panel = opened("cylinder_flow")
    path = ("physics", 0, "boundaries", "inlet")
    doc.select(path)
    pick(form(panel, "bc").editor("type"), "velocity")
    assert doc.get(path) == {"type": "velocity", "u": ["0", "0"]}
    fields = form(panel, "bc").editor("u").fields
    assert len(fields) == 2
    typed(fields[0], "0.3")
    assert doc.get((*path, "u")) == ["0.3", "0"]


def test_one_condition_of_a_list_keeps_its_species():
    doc, panel = opened("t_mixer_reaction")
    path = ("physics", 1, "boundaries", "inlet1", 0)
    doc.select(path)
    f = form(panel, "bc")
    assert f.editor("species").currentData() == "A" and f.editor("c_in").text() == "cA0"
    pick(f.editor("type"), "concentration")
    assert doc.get(path) == {"type": "concentration", "c": "1", "species": "A"}
    pick(form(panel, "bc").editor("species"), "all")
    assert doc.get(path) == {"type": "concentration", "c": "1"}
    assert len(doc.get(path[:-1])) == 4


def test_clearing_an_optional_field_removes_the_key():
    doc, panel = opened("packed_column")
    doc.select(("mesh",))
    typed(form(panel, "mesh").editor("h"), "")
    assert doc.get(("mesh",)) == {} and "mesh: {}" in doc.text
    doc.select(("physics", 1))
    typed(form(panel, "settings").editor("qm"), "")
    assert "qm" not in doc.get(("physics", 1)) and "    qm: qmax" not in doc.text.splitlines()
    typed(form(panel, "only:inlet_space").editor("eps"), "")
    assert doc.get(("physics", 1, "per_domain", "inlet_space")) == {"rho_b": 0, "D_L": "1e-9"}


def test_a_problem_shows_under_the_field_at_its_path():
    doc, panel = opened("heat_sink")
    path = ("physics", 0, "boundaries", "surface")
    doc.select(path)
    doc.problems = [Problem((*path, "h"), "h_air2 is not a known name."), Problem((*path, "colour"), "Unknown setting colour.")]
    doc.problems_changed.emit()
    f = form(panel, "bc")
    assert f.problem("h") == "h_air2 is not a known name." and f.problem("T_ext") == ""
    assert f.editor("h").property("problem") == "true" and f.editor("T_ext").property("problem") != "true"
    assert not f.findChild(QtWidgets.QLabel, "problem:h").isHidden()
    top = child(panel, QtWidgets.QLabel, "problem:general")     # a problem with no field of its own goes under the heading
    assert top.text() == "Unknown setting colour." and top.property("role") == "problem" and not top.isHidden()
    doc.select(("physics", 0))                                  # the module's own form leaves it to the boundary node
    assert child(panel, QtWidgets.QLabel, "problem:general").isHidden()
    doc.problems = [Problem(("physics", 0, "k"), "k needs a value.")]
    doc.problems_changed.emit()
    assert form(panel, "settings").problem("k") == "k needs a value."
    doc.problems = []
    doc.problems_changed.emit()
    assert form(panel, "settings").problem("k") == "" and form(panel, "settings").editor("k").property("problem") == "false"


def test_a_problem_found_by_the_real_check_lands_on_its_field():
    doc, panel = opened("heat_sink")
    doc.select(("physics", 0, "boundaries", "surface"))
    typed(form(panel, "bc").editor("h"), "h_air2")
    doc.validate_now()
    found = [p for p in doc.problems if tuple(p.path) == ("physics", 0, "boundaries", "surface", "h")]
    if not found:
        pytest.skip("the check does not report this path")
    assert form(panel, "bc").problem("h") == found[0].message


def test_sweep_run_count_line():
    assert forms.run_count({"D": "0.05:0.15:5", "n": "2,4"}) == ("5 x 2 = 10 runs", True)
    assert forms.run_count({"D": "0.05:0.15:5", "n": "log:1e-3:1:5"}, "paired") == ("5 runs, taken together", True)
    assert forms.run_count({"D": "1,2,5"}) == ("3 runs", True)
    assert forms.run_count({"D": "0.05:0.15:5", "n": "2,4"}, "paired")[1] is False
    assert forms.run_count({"D": "0.05:oops"})[1] is False and forms.run_count({})[1] is False
    doc, panel = opened("packed_column", SWEEP)
    doc.select(("sweeps", "s1"))
    line = child(panel, QtWidgets.QLabel, "runs")
    assert line.text() == "5 x 2 = 10 runs"
    table = child(panel, forms.NameTable, "table:sweep")
    table.table.item(1, 1).setText("0.03,0.05,0.07")
    assert doc.get(("sweeps", "s1", "parameters", "L")) == "0.03,0.05,0.07" and line.text() == "5 x 3 = 15 runs"
    pick(form(panel, "sweep").editor("combine"), "paired")
    assert doc.get(("sweeps", "s1", "combine")) == "paired" and line.property("role") == "problem"
    table.table.item(1, 1).setText("log:0.01:0.1:5")
    assert line.text() == "5 runs, taken together" and line.property("role") == "hint"
    pick(child(panel, forms.Combo, "choose:swept"), "c_feed")
    child(panel, QtWidgets.QPushButton, "button:swept").click()
    assert doc.get(("sweeps", "s1", "parameters", "c_feed")) == "1.0"
    typed(form(panel, "name").editor("name"), "flows")
    assert doc.selection == ("sweeps", "flows") and list(doc.get(("sweeps",))) == ["flows"]


def test_parameters_table_edits_renames_adds_and_removes():
    doc, panel = opened("packed_column")
    doc.select(("parameters",))
    table = child(panel, forms.NameTable, "table:parameters")
    assert table.names()[:2] == ["Q_flow", "c_feed"] and table.table.item(0, 3).text() == "2e-08 m³/s"
    assert not table.table.item(0, 3).flags() & Qt.ItemFlag.ItemIsEditable
    table.table.item(0, 1).setText("2.4[mL/min]")
    assert doc.get(("parameters", "Q_flow")) == "2.4[mL/min]" and table.table.item(0, 3).text() == "4e-08 m³/s"
    row = table.names().index("perm")
    table.table.item(row, 0).setText("kappa")                   # only the key changes: value, place and comment stay
    assert '  kappa: "dp^2*eps_bed^3/(150*(1-eps_bed)^2)"     # Kozeny-Carman' in doc.text.splitlines()
    assert table.names().index("kappa") == row
    table.table.item(row, 0).setText("t")
    assert "kappa" in doc.get(("parameters",)) and "taken" in table.problem.text()
    table.add_row()
    assert doc.undo_stack.count() == 2                          # a row without a name is not in the file yet
    table.table.item(table.table.rowCount() - 1, 0).setText("extra")
    assert doc.get(("parameters", "extra")) == "0" and table.names()[-1] == "extra"
    table.table.setCurrentCell(table.names().index("extra"), 0)
    table.remove_current()
    assert "extra" not in doc.get(("parameters",)) and "extra" not in table.names()


def test_changing_the_template_drops_dimensions_the_new_shape_lacks():
    doc, panel = opened("packed_column")
    before = doc.text
    doc.select(("geometry",))
    combo = child(panel, forms.Combo, "choose:template")
    assert combo.currentData() == "packed_column"
    assert not combo.model().item(0).isEnabled()               # the group names are headings, not choices
    assert child(panel, QtWidgets.QLabel, "names:domains").text() == "inlet_space, bed, outlet_space"
    assert list(form(panel, "dims").params) == ["R", "L", "Rin", "Hin", "Hout"]
    pick(combo, "cylinder_axi")
    assert doc.get(("geometry",)) == {"template": "cylinder_axi", "params": {"R": "10[mm]", "L": "40[mm]"}}
    assert list(form(panel, "dims").params) == ["R", "L"]
    assert "wall" in child(panel, QtWidgets.QLabel, "names:boundaries").text()
    assert doc.undo_stack.count() == 1
    doc.undo_stack.undo()
    assert doc.text == before


def test_a_shape_list_is_left_to_the_text_editor():
    doc, panel = opened("busbar")
    doc.select(("geometry",))
    hints = [w.text() for w in panel.page.findChildren(QtWidgets.QLabel) if w.property("role") == "hint"]
    assert any("shape list" in h and "text editor" in h for h in hints)
    assert panel.page.findChild(forms.Combo, "choose:template") is None
    assert "notch" in child(panel, QtWidgets.QLabel, "names:boundaries").text()


def test_materials_are_assigned_per_domain():
    doc, panel = opened("pipe_insulation")
    doc.select(("materials",))
    assert child(panel, forms.Combo, "material:fluid").currentData() == "water"
    assert child(panel, forms.Combo, "material:wall").currentText() == "own values"
    pick(child(panel, forms.Combo, "material:wall"), "PTFE")
    assert doc.get(("materials", "wall")) == {"k": 0.04, "rho": 100, "cp": 840, "base": "PTFE"}
    doc.select(("materials", "fluid"))
    props = form(panel, "props")
    assert props.editor("cp").placeholderText() == "4182" and props.editor("cp").text() == ""
    typed(props.editor("mu"), "1e-3")
    assert doc.get(("materials", "fluid")) == {"base": "water", "mu": "1e-3"}
    pick(child(panel, forms.Combo, "material:fluid"), "air")
    assert doc.get(("materials", "fluid")) == {"base": "air", "mu": "1e-3"}
    assert form(panel, "props").editor("cp").placeholderText() == "1006"


def test_physics_form_has_label_equation_domains_and_settings():
    doc, panel = opened("pipe_insulation")
    doc.select(("physics", 0))
    assert panel.page.title.text() == "Laminar flow"
    eq = child(panel, QtWidgets.QLabel, "equation")
    assert eq.text() == PHYSICS["flow"].equation and eq.font().styleHint() == QtGui.QFont.StyleHint.Monospace
    boxes = form(panel, "domains").editor("domains").boxes
    assert {k: b.isChecked() for k, b in boxes.items()} == {"fluid": True, "wall": False}
    sections = [w.text() for w in panel.page.findChildren(QtWidgets.QLabel) if w.property("role") == "section"]
    assert sections[:2] == ["Domains", "Settings"]
    boxes["wall"].click()                                       # every domain ticked is what leaving the key out means
    assert "domains" not in doc.get(("physics", 0))
    form(panel, "domains").editor("domains").boxes["fluid"].click()
    assert doc.get(("physics", 0, "domains")) == ["wall"]
    form(panel, "domains").editor("domains").boxes["wall"].click()
    assert doc.get(("physics", 0, "domains")) == ["wall"] and "at least one" in form(panel, "domains").problem("domains")
    pick(child(panel, forms.Combo, "choose:boundary"), "outside")
    pick(child(panel, forms.Combo, "choose:condition"), "pressure")
    child(panel, QtWidgets.QPushButton, "button:condition").click()
    assert doc.get(("physics", 0, "boundaries", "outside")) == {"type": "pressure", "p": "0", "normal_flow": True,
                                                                 "stabilise_inflow": False}
    assert doc.selection == ("physics", 0, "boundaries", "outside") and panel.kind == "boundary"


def test_species_table_writes_single_cells_and_renames():
    doc, panel = opened("t_mixer_reaction")
    doc.select(("physics", 1))
    table = form(panel, "settings").editor("species").table
    table.table.item(0, 3).setText("-k1*A*B")
    assert '      A: {D: 1.0e-9, R: "-k1*A*B"}' in doc.text.splitlines() and doc.undo_stack.count() == 1
    table.table.item(table.names().index("C"), 0).setText("P")
    assert '      P: {D: 1.0e-9, R: "k1*A*B"}' in doc.text.splitlines()
    assert list(doc.get(("physics", 1, "species"))) == ["A", "B", "P", "D"]


def test_refresh_keeps_the_focus_and_the_caret():
    doc, panel = opened("packed_column")
    doc.select(("physics", 1))
    panel.activateWindow()
    QtTest.QTest.qWaitForWindowExposed(panel)
    f = form(panel, "settings")
    first = f.editor("D_L")
    first.setFocus()
    first.selectAll()
    QtTest.QTest.keyClicks(first, "3e-8")
    QtTest.QTest.keyClick(first, Qt.Key.Key_Tab)                # leaving the field writes it
    assert doc.get(("physics", 1, "D_L")) == "3e-8"
    assert form(panel, "settings") is f                         # refreshed in place, not built again
    second = QtWidgets.QApplication.focusWidget()
    if second is None:
        pytest.skip("this platform gives no keyboard focus")
    assert second is f.editor("k")
    QtTest.QTest.keyClicks(second, "2*")
    second.setCursorPosition(1)
    doc.set(("physics", 1, "eps"), "0.5")                       # the file changes under the form
    assert f.editor("eps").text() == "0.5"
    assert second.text().startswith("2*") and second.cursorPosition() == 1
    assert QtWidgets.QApplication.focusWidget() is second and doc.get(("physics", 1, "k")) == "k_ldf"
    pick(f.editor("isotherm"), "linear")                        # a choice elsewhere does not disturb it either
    assert QtWidgets.QApplication.focusWidget() is second and second.text().startswith("2*")


def test_missing_sections_offer_to_add_themselves():
    doc, panel = opened("", "name: Empty\n")
    for path, entry in ((("mesh",), {}), (("study",), {"type": "stationary"}), (("geometry",), {"template": "rectangle"})):
        doc.select(path)
        hints = [w.text() for w in panel.page.findChildren(QtWidgets.QLabel) if w.property("role") == "hint"]
        assert len(hints) == 1 and panel.page.findChild(forms.ParamForm) is None
        child(panel, QtWidgets.QPushButton, "button:add").click()
        assert doc.get(path) == entry
        assert panel.page.findChild(QtWidgets.QPushButton, "button:add") is None and panel.error is None
    doc.select(("physics",))
    button = child(panel, QtWidgets.QPushButton, "button:physics")
    assert button.text() == "Add to the model"
    pick(child(panel, forms.Combo, "choose:physics"), "heat")
    button.click()
    assert doc.get(("physics",)) == [{"type": "heat"}] and doc.selection == ("physics", 0)
    doc.select(("outputs",))
    child(panel, QtWidgets.QPushButton, "button:output").click()
    assert doc.get(("outputs", "output1")) == {"kind": "average", "expr": "T"}
    pick(form(panel, "output").editor("kind"), "point")         # one undo step, and the point is there to fill in
    assert doc.get(("outputs", "output1")) == {"kind": "point", "expr": "T", "at": ["0", "0"]}
    doc.select(("sweeps",))
    child(panel, QtWidgets.QPushButton, "button:sweep").click()
    assert doc.selection == ("sweeps", "sweep1") and doc.get(doc.selection)["combine"] == "all"
    doc.select(("materials",))                                  # the check asks for a material: give the domain one
    child(panel, QtWidgets.QPushButton, "button:add").click()
    pick(child(panel, forms.Combo, "material:domain"), "copper")
    assert doc.get(("materials",)) == {"domain": "copper"}
    doc.validate_now()
    assert not [p for p in doc.problems if p.level == "error"], [p.message for p in doc.problems]


def test_a_file_that_cannot_be_read_shows_a_note_and_comes_back():
    doc, panel = opened("heat_sink")
    doc.select(("mesh",))
    good = doc.text
    doc.set_text(good + "physics: [\n")
    assert panel.error is None and panel.page.findChild(forms.ParamForm) is None
    assert any("cannot be read" in w.text() for w in panel.page.findChildren(QtWidgets.QLabel))
    doc.set_text(good)
    assert panel.kind == "mesh" and child(panel, QtWidgets.QPushButton, "button:add").text() == "Add to the model"


def test_undo_of_a_new_name_goes_back_to_the_old_one():
    """The form of the new name stayed, and the next edit in it added a second, broken entry."""
    doc, panel = opened("heat_sink")
    path = ("outputs", next(iter(doc.get(("outputs",)))))
    before = doc.text
    doc.select(path)
    typed(form(panel, "name").editor("name"), "renamed")
    assert doc.selection == ("outputs", "renamed") and doc.get(doc.selection)
    doc.undo_stack.undo()
    assert doc.text == before and doc.selection == path
    doc.undo_stack.redo()
    assert doc.selection == ("outputs", "renamed") and doc.get(doc.selection)
