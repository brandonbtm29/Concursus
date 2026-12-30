"""Numbers with units in the window: what a typed text means, the list of units beside a field, and what the file gets."""
import os
import warnings

import pytest

from concursus import units
from concursus.gui import entry

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6 import QtCore, QtGui, QtTest, QtWidgets
except Exception:                                               # noqa: BLE001
    pytest.skip("PySide6 is not usable here", allow_module_level=True)

from concursus.gui import forms, style                          # noqa: E402
from concursus.gui.document import Document                     # noqa: E402

Qt = QtCore.Qt
MODEL = '''parameters:
  W_plate: 40[mm]
  T_in: 20[degC]
  n: 4
  area: W_plate*10[mm]
geometry:
  template: rectangle
  params: {W: W_plate, H: "10[mm]"}
materials: {all: water}
mesh: {h: "1[mm]", refine: {left: "0.2[mm]"}}
physics:
- type: heat
  velocity: ["5[mm/s]", 0]
  Q: 2*n
  initial: {T: "25[degC]"}
  boundaries:
    left: {type: temperature, T: "20[degC]"}
    right: {type: convection, h: 50, T_ext: "25[degC]"}
    top: {type: flux, q: "25[kg]"}
- type: species
  species: {A: {D: 1e-9, R: "-0.1*A"}, B: {D: "2e-5[cm^2/s]"}}
sweeps:
  s1:
    parameters: {W_plate: "20[mm]:40[mm]:5", n: "2,4"}
'''


# ---- what a text means
@pytest.mark.parametrize("text, si, beside, means", [
    ("25", "m", "", "25"), ("25", "m", "mm", "25[mm]"), ("-2.5e-3", "m", "mm", "-2.5e-3[mm]"),
    ("25 mm", "m", "", "25[mm]"), ("25mm", "m", "cm", "25[mm]"), ("25[mm]", "m", "cm", "25[mm]"),
    ("25 [ mm ]", "m", "", "25[mm]"), ("25 \u00b5m", "m", "", "25[um]"), ("5 W/(m K)", "W/(m K)", "", "5[W/(m*K)]"),
    ("5 W/m\u00b2", "W/m2", "", "5[W/m^2]"), ("3 1/min", "1/s", "", "3[1/min]"), ("10%", "1", "", "10[percent]"),
    ("25 C", "K", "", "25[degC]"), ("25 \u00b0C", "K", "", "25[degC]"), ("77 F", "K", "", "77[degF]"),
    ("25", "K", "degC", "25[degC]"), ("-5", "K", "degC", "-5[degC]"), ("2 C", "C", "", "2[C]"),
    ("2*25", "m", "mm", "(2*25)[mm]"), ("1/3", "m", "mm", "(1/3)[mm]"), ("2*25", "m", "", "2*25"),
    ("20+5", "K", "degC", "25[degC]"),
    ("W/2", "m", "mm", "W/2"), ("2*W+3[mm]", "m", "cm", "2*W+3[mm]"), ("", "m", "mm", ""),
    ("5 W / m^2", "W/m2", "", "5[W/m^2]"), ("5 W / (m^2 K)", "W/(m2 K)", "", "5[W/(m^2*K)]"), ("(-2)^0.5", "m", "mm", "(-2)^0.5"),
    ("5 m/0", "m", "", "5 m/0"),
    ("0.1/s", "1/s", "", "0.1/s"), ("101/h", "1/s", "", "101/h"), ("1e-11/s", None, "", "1e-11/s"), ("21/K", "1/K", "", "21/K"),
    ("0.1 1/s", "1/s", "", "0.1[1/s]"), ("11 1/s", "1/s", "", "11[1/s]"), ("0.11/min", None, "", "0.11/min"),
    ("25 kg", "m", "", "25[kg]"), ("25 bananas", "m", "", "25[bananas]"), ("1e-3 m", "m", "", "1e-3[m]"),
])
def test_what_a_typed_text_means(text, si, beside, means):
    assert entry.typed(text, si, beside) == means


@pytest.mark.parametrize("texts, si, shown", [
    (["25[mm]"], "m", (["25"], "mm")), (["0.025"], "m", (["0.025"], "")), ([""], "m", ([""], "")),
    (["5[mm/s]", "0"], "m/s", (["5", "0"], "mm/s")), (["0", "0"], "m/s", (["0", "0"], "")),
    (["5[mm]", "5[cm]"], "m", None), (["5[mm]", "5"], "m", None), (["25[kg]"], "m", None), (["W/2"], "m", None),
    (["20[degC]", "0"], "K", None), (["(1)+(2)"], "m", (["(1)+(2)"], "")), (["(1+2)[mm]"], "m", (["1+2"], "mm")),
    (["2[mg/L]"], "mol/m3", (["2"], "mg/L")), (["2[cm/s]", "0[mm/s]"], "m/s", (["2", "0"], "cm/s")),
    (["20[degC]", "0[K]"], "K", None), (["0[mm]", "0"], "m", (["0", "0"], "mm")), (["5[mm]", "0[kg]"], "m", None),
])
def test_the_number_and_the_unit_shown_for_a_text(texts, si, shown):
    assert entry.shared(texts, si) == shown


@pytest.mark.parametrize("texts, si, beside, to, convert, become", [
    (["25"], "m", "", "mm", False, ["25[mm]"]), (["0.025"], "m", "", "mm", True, ["25[mm]"]),
    (["25"], "m", "mm", "", False, ["25"]), (["25"], "m", "mm", "", True, ["0.025"]),
    (["20"], "K", "degC", "", True, ["293.15"]), (["293.15"], "K", "", "degC", True, ["20[degC]"]),
    (["5", "0"], "m/s", "mm/s", "cm/s", True, ["0.5[cm/s]", "0"]), (["5[mm]", "5[cm]"], "m", "", "mm", False, ["5[mm]", "5[mm]"]),
    (["25[kg]"], "m", "", "mm", False, ["25[mm]"]), (["W/2"], "m", "", "mm", False, None),
    (["2*4"], "kg/m3", "", "g/cm^3", False, ["(2*4)[g/cm^3]"]), (["25*2"], "m", "", "cm", True, ["5000[cm]"]),
    (["12"], "m", "kg", "cm", True, ["12[cm]"]),
])
def test_picking_a_unit_keeps_the_number_and_converting_keeps_the_size(texts, si, beside, to, convert, become):
    assert entry.repick(texts, si, beside, to, convert) == become


@pytest.mark.parametrize("texts, beside, means", [
    (["20", "30", "40 mm"], "", ["20[mm]", "30[mm]", "40[mm]"]), (["20", "30", "40 cm"], "mm", ["20[cm]", "30[cm]", "40[cm]"]),
    (["20", "30[mm]"], "", ["20", "30[mm]"]), (["20 mm", "3 cm", "4"], "", ["20[mm]", "3[cm]", "4"]),
    (["W", "30 mm"], "", ["W", "30[mm]"]), (["20", "30"], "mm", ["20[mm]", "30[mm]"]),
])
def test_a_unit_after_a_list_stands_for_all_of_it(texts, beside, means):
    assert entry.typed_together(texts, "m", beside) == means


@pytest.mark.parametrize("text", ["1[mm]:5[mm]:9", "log:1e-3:1:4", "1:5:3"])
def test_the_values_of_a_sweep_come_apart_and_together(text):
    ends, build = entry.swept(text)
    assert build(ends) == text


@pytest.mark.parametrize("text, by_hand, ends", [
    ("5:15:5 mm", True, ["5[mm]", "15[mm]"]), ("5:15:5[mm]", True, ["5[mm]", "15[mm]"]), ("log:1:100:3 mm", True, ["1[mm]", "100[mm]"]),
    ("5:15:5", True, ["5", "15"]), ("5 cm:15:5 mm", True, ["5 cm", "15"]), ("5:15:5 mm", False, ["5", "15"]),
])
def test_a_unit_after_the_count_of_a_range_is_for_its_ends(text, by_hand, ends):
    assert entry.swept(text, by_hand)[0] == ends


def test_a_unit_after_a_range_of_temperatures_is_read_as_in_a_field():
    assert entry.swept("20:40:5 C", True, "K")[0] == ["20[degC]", "40[degC]"]
    assert entry.swept("20:40:5[C]", True, "K")[0] == ["20[C]", "40[C]"]


def test_a_unit_typed_in_one_of_three_fields_is_for_that_number():
    texts = ["5 cm/s", "2", "3"]
    assert entry.standing(texts, "m/s", "mm/s", False) == (["5", "2", "3"], None)
    assert entry.repick(texts, "m/s", "mm/s", "mm/s", True, False) == ["5[mm/s]", "2[mm/s]", "3[mm/s]"]
    assert entry.repick(["1", "2", "3 h"], "s", "min", "min", True) == ["60[min]", "120[min]", "180[min]"]


def test_every_unit_offered_can_be_picked_and_converted_back():
    for _, si, _ in units.MEASURES:
        for u in units.offered(si):
            assert entry.fits(u, si), (u, si)
            if entry.convertible(si, u):
                there = entry.change(["2.5"], si, u, True)
                assert float(entry.change(there, u, si, True)[0]) == pytest.approx(2.5, rel=1e-9), (u, si)


# ---- the window
@pytest.fixture(scope="module", autouse=True)
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def window():
    doc = Document()
    doc.new(MODEL)
    panel = forms.FormPanel(doc)
    panel.setStyleSheet(style.SHEET)
    panel.resize(390, 800)
    panel.show()
    yield doc, panel
    panel.close()


def settle():
    """Let the window finish. A cell is closed, stored and shown again in steps, and each needs its own turn on a slow computer."""
    for _ in range(6):
        QtTest.QTest.qWait(5)


def at(window, path, name):
    window[0].select(path)
    window[1].activateWindow()
    settle()
    return window[1].page.findChild(forms.UnitButton, f"unit:{name}")


def line(window, name):
    return window[1].page.findChild(forms.ExprEdit, f"field:{name}")


def table(window, name):
    return window[1].page.findChild(forms.NameTable, f"table:{name}")


def write(w, text):
    w.setFocus()
    w.selectAll()
    QtTest.QTest.keyClicks(w, text) if text else QtTest.QTest.keyClick(w, Qt.Key.Key_Delete)


def enter(w, text):
    write(w, text)
    QtTest.QTest.keyClick(w, Qt.Key.Key_Return)


def listed(menu):
    return [a.text() for a in menu.actions() if a.text() and not a.menu()]


def pick(button, text, convert=False):
    menu = button.choices()
    if convert:
        menu = next(a.menu() for a in menu.actions() if a.menu() and a.text().startswith("Convert"))
    next(a for a in menu.actions() if a.text() == text).trigger()


LEFT, RIGHT, TOP = [("physics", 0, "boundaries", side) for side in ("left", "right", "top")]


def test_a_field_shows_its_number_and_its_unit_apart(window):
    b = at(window, LEFT, "T")
    assert line(window, "T").text() == "20" and b.text() == "\u00b0C \u25be"
    assert listed(b.choices()) == ["20 K", "20 \u00b0C", "20 \u00b0F"]
    assert at(window, RIGHT, "h").text() == "W/(m\u00b2\u00b7K) \u25be"               # a plain number is in SI units


def test_a_number_takes_the_unit_beside_it_and_a_typed_unit_wins(window):
    doc = window[0]
    at(window, LEFT, "T")
    enter(line(window, "T"), "30")
    assert doc.get((*LEFT, "T")) == "30[degC]"
    enter(line(window, "T"), "300 K")
    assert doc.get((*LEFT, "T")) == "300[K]"
    assert line(window, "T").text() == "300" and at(window, LEFT, "T").text() == "K \u25be"
    enter(line(window, "T"), "T_in+5[K]")                       # a formula: units are written inside it
    b = at(window, LEFT, "T")
    assert doc.get((*LEFT, "T")) == "T_in+5[K]" and not b.isEnabled() and b.text() == "K"


def test_picking_a_unit_is_one_step_that_undo_takes_back(window):
    doc = window[0]
    before = doc.text
    pick(at(window, LEFT, "T"), "20 K")
    assert str(doc.get((*LEFT, "T"))) == "20" and doc.undo_stack.count() == 1
    doc.undo_stack.undo()
    assert doc.text == before and at(window, LEFT, "T").text() == "\u00b0C \u25be"
    pick(at(window, LEFT, "T"), "293.15 K", convert=True)
    assert str(doc.get((*LEFT, "T"))) == "293.15"


def test_a_number_still_being_typed_goes_into_the_file_with_the_unit_picked(window):
    doc = window[0]
    b = at(window, RIGHT, "h")
    write(line(window, "h"), "0.7")
    assert listed(b.choices())[1].startswith("0.7 ")            # the list shows the number that stands there now
    pick(b, listed(b.choices())[1])
    assert doc.undo_stack.count() == 1 and line(window, "h").text() == "0.7"
    assert doc.get((*RIGHT, "h")).startswith("0.7[")


def test_a_unit_picked_for_a_blank_field_waits_for_the_number(window):
    doc = window[0]
    before = doc.text
    b = at(window, ("physics", 0), "rho")
    assert b.text() == "kg/m\u00b3 \u25be"
    pick(b, "g/cm\u00b3")
    assert doc.text == before and b.text() == "g/cm\u00b3 \u25be"
    enter(line(window, "rho"), "7.8")
    assert doc.get(("physics", 0, "rho")) == "7.8[g/cm^3]"


def test_a_vector_has_one_unit(window):
    doc = window[0]
    b = at(window, ("physics", 0), "velocity")
    assert b.text() == "mm/s \u25be"
    pick(b, "0.5, 0 cm/s", convert=True)
    assert [str(v) for v in doc.get(("physics", 0, "velocity"))] == ["0.5[cm/s]", "0"]


def test_a_unit_that_does_not_fit_is_shown_as_it_is_and_marked(window):
    doc, panel = window
    b = at(window, TOP, "q")
    assert line(window, "q").text() == "25[kg]" and b.text() == "W/m\u00b2 \u25be"
    pick(b, "25 W/cm\u00b2")                                    # nothing sensible to convert: the number is kept
    assert doc.get((*TOP, "q")) == "25[W/cm^2]"


def test_parameters_have_a_unit_of_any_kind(window):
    doc = window[0]
    b = at(window, ("parameters",), "n")
    assert b.text() == "none \u25be" and at(window, ("parameters",), "W_plate").text() == "mm \u25be"
    assert not at(window, ("parameters",), "area").isEnabled()
    menu = b.choices()
    pressure = next(a.menu() for a in menu.actions() if a.menu() and a.text() == "Pressure or stress")
    next(a for a in pressure.actions() if a.text() == "4 bar").trigger()
    assert doc.get(("parameters", "n")) == "4[bar]"
    t = table(window, "parameters")
    row = t.names().index("n")
    assert t.table.item(row, 1).text() == "4" and t.table.item(row, 3).text() == "400000 Pa"
    t.table.item(row, 1).setText("5")
    assert doc.get(("parameters", "n")) == "5[bar]"
    t.table.item(row, 1).setText("6 kPa")
    assert doc.get(("parameters", "n")) == "6[kPa]" and t.table.item(row, 1).text() == "6"
    pick(at(window, ("parameters",), "n"), "6, no unit")
    assert str(doc.get(("parameters", "n"))) == "6"


def test_swept_values_share_a_unit(window):
    doc, where = window[0], ("sweeps", "s1", "parameters", "W_plate")
    b = at(window, ("sweeps", "s1"), "W_plate")
    t = table(window, "sweep")
    assert t.table.item(0, 1).text() == "20:40:5" and b.text() == "mm \u25be"
    t.table.item(0, 1).setText("10:30:3")
    assert doc.get(where) == "10[mm]:30[mm]:3"
    pick(at(window, ("sweeps", "s1"), "W_plate"), "1, 3 cm", convert=True)
    assert doc.get(where) == "1[cm]:3[cm]:3"


def test_starting_values_and_mesh_sizes_have_units(window):
    doc = window[0]
    assert at(window, ("physics", 0), "T").text() == "\u00b0C \u25be"
    pick(at(window, ("mesh",), "left"), "200 \u00b5m", convert=True)
    assert doc.get(("mesh", "refine", "left")) == "200[um]"


def test_the_species_table_has_a_unit_for_the_diffusivity(window):
    doc, where = window[0], ("physics", 1, "species")
    b = at(window, ("physics", 1), "B")
    assert b.text() == "cm\u00b2/s \u25be" and at(window, ("physics", 1), "A").text() == "m\u00b2/s \u25be"
    pick(b, "2e-09 m\u00b2/s", convert=True)
    assert float(doc.get((*where, "B", "D"))) == 2e-9
    t = window[1].page.findChild(forms.SpeciesEdit).table
    t.table.item(0, 1).setText("3e-5 cm2/s")
    assert doc.get((*where, "A", "D")) == "3e-5[cm^2/s]" and doc.get((*where, "A", "R")) == "-0.1*A"
    assert t.table.item(0, 1).text() == "3e-5"


@pytest.mark.parametrize("path", [("parameters",), ("sweeps", "s1"), ("mesh",), ("physics", 0), ("physics", 1)])
def test_the_last_row_of_a_table_is_not_cut_off(window, app, path):
    window[0].select(path)
    app.processEvents()
    tables = window[1].page.findChildren(forms.NameTable)
    assert tables
    for t in tables:
        if t.table.rowCount():
            assert t.table.viewport().height() >= t.table.verticalHeader().length()
            assert t.table.rowHeight(0) >= t.table.item(0, 1).font().pixelSize() + 8


def test_a_page_with_units_fits_the_column(window, app):
    for path in [("parameters",), ("geometry",), ("mesh",), ("physics", 0), ("physics", 1), LEFT, RIGHT, ("sweeps", "s1")]:
        window[0].select(path)
        app.processEvents()
        assert window[1].page.minimumSizeHint().width() <= 372, path


# ---- with the mouse and the keyboard
def click(w):
    QtTest.QTest.mouseClick(w, Qt.MouseButton.LeftButton)
    settle()
    return QtWidgets.QApplication.activePopupWidget()


def choose(menu, text):
    a = next(a for a in menu.actions() if a.text() == text)
    QtTest.QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(a).center())
    settle()


def open_cell(t, row, text, col=1):
    """Start typing in a cell. Returns its editor."""
    t.table.setFocus()
    t.table.setCurrentCell(row, col)
    t.table.editItem(t.table.item(row, col))
    settle()
    write(t._editor(), text)
    return t._editor()


def test_the_list_opens_on_the_first_click_while_a_field_is_typed_in(window, app):
    doc, panel = window
    b = at(window, ("geometry",), "H")
    write(line(window, "H"), "12")
    menu = click(b)
    assert menu is not None and doc.get(("geometry", "params", "H")) == "10[mm]"
    choose(menu, "12 cm")
    assert doc.get(("geometry", "params", "H")) == "12[cm]" and doc.undo_stack.count() == 1


@pytest.mark.parametrize("path, name, row, file", [
    (("parameters",), "W_plate", 0, ("parameters", "W_plate")), (("mesh",), "left", 0, ("mesh", "refine", "left")),
    (("physics", 0), "T", 0, ("physics", 0, "initial", "T")), (("physics", 1), "A", 0, ("physics", 1, "species", "A", "D")),
])
def test_the_list_opens_on_the_first_click_while_a_cell_is_typed_in(window, path, name, row, file):
    doc, panel = window
    b = at(window, path, name)
    before = doc.get(file)
    t = next(t for t in panel.page.findChildren(forms.NameTable) if t.isAncestorOf(b))
    open_cell(t, row, "55")
    menu = click(b)
    assert menu is not None and doc.get(file) == before
    choose(menu, listed(menu)[1])
    assert str(doc.get(file)).startswith("55[") and doc.undo_stack.count() == 1


def test_looking_at_the_list_changes_nothing(window):
    doc, panel = window
    b = at(window, ("geometry",), "H")
    write(line(window, "H"), "3 cm")
    menu = click(b)
    assert "3 cm" in listed(menu)
    QtTest.QTest.keyClick(menu, Qt.Key.Key_Escape)
    enter(line(window, "H"), "12")
    assert doc.get(("geometry", "params", "H")) == "12[mm]"


@pytest.mark.parametrize("by", ["pick", "convert", "escape"])
def test_a_list_that_becomes_the_active_window_changes_nothing_else(window, by):
    """As Qt does on macOS without a screen. The line lost the focus when the list closed, and stored its number by itself."""
    doc = window[0]
    b = at(window, ("geometry",), "H")
    write(line(window, "H"), "3 cm")
    menu = click(b)
    for m in (menu, *([next(a.menu() for a in menu.actions() if a.menu())] if by == "convert" else [])):
        if m is not menu:
            m.popup(menu.pos())
        with warnings.catch_warnings():                         # Qt has no newer call that does this at once
            warnings.simplefilter("ignore", DeprecationWarning)
            QtWidgets.QApplication.setActiveWindow(m)
    settle()
    assert doc.get(("geometry", "params", "H")) == "10[mm]"
    if by == "escape":
        QtTest.QTest.keyClick(menu, Qt.Key.Key_Escape)
        settle()
        assert doc.get(("geometry", "params", "H")) == "10[mm]" and line(window, "H").hasFocus()
    else:
        choose(m, "30 mm" if by == "convert" else "3 m")
        assert doc.get(("geometry", "params", "H")) == ("30[mm]" if by == "convert" else "3") and doc.undo_stack.count() == 1


def undo_keys(window):
    """Undo and Redo of the main window."""
    doc, panel = window
    for action, keys in ((doc.undo_stack.createUndoAction(panel), QtGui.QKeySequence.StandardKey.Undo),
                         (doc.undo_stack.createRedoAction(panel), QtGui.QKeySequence.StandardKey.Redo)):
        action.setShortcut(keys)
        panel.addAction(action)
    return (lambda w: (QtTest.QTest.keySequence(w, QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.Undo)), settle()),
            lambda w: (QtTest.QTest.keySequence(w, QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.Redo)), settle()))


@pytest.mark.parametrize("how", ["pick", "enter", "typed unit"])
def test_undo_in_a_field_brings_back_the_number_with_its_unit(window, how):
    """The field took its own older text back and kept the new unit. Enter then made 0.1 m into 0.1 mm."""
    doc = window[0]
    undo, redo = undo_keys(window)
    H = ("geometry", "params", "H")
    doc.set(H, 0.1)
    b = at(window, ("geometry",), "H")
    field, steps = line(window, "H"), doc.undo_stack.count()
    write(field, "12 mm" if how == "typed unit" else "12")
    if how == "pick":
        choose(click(b), "12 mm")
    else:
        QtTest.QTest.keyClick(field, Qt.Key.Key_Return)
        settle()
    now = doc.get(H)
    assert now == ("12" if how == "enter" else "12[mm]") and doc.undo_stack.count() == steps + 1
    field = line(window, "H")
    assert field.hasFocus() and field.text() == "12"
    undo(field)
    assert (doc.get(H), field.text(), at(window, ("geometry",), "H").text()) == (0.1, "0.1", "m \u25be")
    field.setFocus()
    QtTest.QTest.keyClick(field, Qt.Key.Key_Return)
    settle()
    assert doc.get(H) == 0.1
    redo(field)
    assert doc.get(H) == now and field.text() == "12"


def test_undo_while_typing_takes_back_what_was_typed(window):
    doc = window[0]
    undo, redo = undo_keys(window)
    at(window, ("geometry",), "H")
    doc.set(("geometry", "params", "H"), "20[mm]")
    field, steps = line(window, "H"), doc.undo_stack.index()
    write(field, "33")
    undo(field)
    assert field.text() == "20" and doc.get(("geometry", "params", "H")) == "20[mm]" and doc.undo_stack.index() == steps
    redo(field)
    assert field.text() == "33" and doc.undo_stack.index() == steps


def test_redo_brings_back_the_last_step_and_not_digits_typed_before_it(window):
    """Two steps back and one forward showed the typed 59, and leaving the field wrote it into the file."""
    doc, H = window[0], ("geometry", "params", "H")
    undo, redo = undo_keys(window)
    at(window, ("geometry",), "H")
    doc.set(H, "5[cm]")
    doc.set(H, "5[mm]")
    settle()
    field = line(window, "H")
    field.setFocus()
    field.end(False)
    QtTest.QTest.keyClicks(field, "9")
    assert field.text() == "59"
    undo(field)
    assert (doc.get(H), field.text()) == ("5[mm]", "5")
    undo(field)
    assert (doc.get(H), field.text(), at(window, ("geometry",), "H").text()) == ("5[cm]", "5", "cm \u25be")
    field = line(window, "H")
    field.setFocus()
    redo(field)
    assert (doc.get(H), field.text(), at(window, ("geometry",), "H").text()) == ("5[mm]", "5", "mm \u25be")


def test_digits_taken_back_do_not_wait_in_a_field_that_was_left(window):
    doc = window[0]
    undo, _ = undo_keys(window)
    at(window, ("geometry",), "H")
    field, other, now = line(window, "H"), line(window, "W"), doc.text
    field.setFocus()
    QtTest.QTest.keyClicks(field, "9")
    undo(field)
    other.setFocus()
    settle()
    assert not field.isRedoAvailable() and doc.text == now


def test_redo_in_an_open_cell_forgets_digits_typed_before_a_step_of_the_file(window):
    doc, W = window[0], ("parameters", "W_plate")
    at(window, ("parameters",), "W_plate")
    doc.set(W, "40[cm]")
    settle()
    t = table(window, "parameters")
    t.table.setFocus()
    t.table.setCurrentCell(0, 1)
    t.table.editItem(t.table.item(0, 1))
    settle()
    cell = t._editor()
    QtTest.QTest.keyClicks(cell, "9")
    cell.undo()
    assert cell.text() == "40" and cell.isRedoAvailable()
    doc.undo_stack.undo()
    settle()
    assert doc.get(W) == "40[mm]" and t._editor().text() == "40" and not t._editor().isRedoAvailable()


def test_undo_takes_back_a_name_that_was_completed(window):
    doc = window[0]
    undo, redo = undo_keys(window)
    at(window, ("geometry",), "H")
    doc.set(("geometry", "params", "H"), "20[mm]")
    settle()
    field, now = line(window, "H"), doc.text
    field.setFocus()
    field.selectAll()
    QtTest.QTest.keyClicks(field, "2*W_p")
    field._insert("W_plate")
    assert field.text() == "2*W_plate" and field.cursorPosition() == 9 and field.isModified()
    assert not field._completer.popup().isVisible()
    undo(field)
    assert field.text() != "2*W_plate" and doc.text == now
    redo(field)
    assert field.text() == "2*W_plate" and doc.text == now


def test_undo_under_an_open_cell_changes_its_number_too(window):
    """Undo from the menu changed the unit beside an open cell but not the number in it."""
    doc = window[0]
    b = at(window, ("parameters",), "W_plate")
    menu = b.choices()
    pick(b, next(a.text() for a in next(a.menu() for a in menu.actions() if a.menu()).actions() if a.text().endswith(" cm")), convert=True)
    settle()
    assert doc.get(("parameters", "W_plate")) == "4[cm]"
    t = table(window, "parameters")
    t.table.setFocus()
    t.table.setCurrentCell(0, 1)
    t.table.editItem(t.table.item(0, 1))
    settle()
    assert t._editor().text() == "4"
    doc.undo_stack.undo()
    settle()
    QtTest.QTest.keyClick(t._editor(), Qt.Key.Key_Return)
    settle()
    assert doc.get(("parameters", "W_plate")) == "40[mm]" and t.table.item(0, 1).text() == "40"


def test_a_cleared_cell_keeps_the_number_in_the_file(window):
    doc = window[0]
    b = at(window, ("parameters",), "W_plate")
    t = table(window, "parameters")
    QtTest.QTest.keyClick(open_cell(t, 0, ""), Qt.Key.Key_Return)
    settle()
    assert "needs a value" in t.problem.text() and t.table.item(0, 1).text() == "40"
    open_cell(t, 0, "")
    pick(b, next(x for x in listed(b.choices()) if x.endswith("cm")))
    assert doc.get(("parameters", "W_plate")) == "40[mm]"


def test_a_list_typed_with_one_unit_is_shown_as_it_was_stored(window):
    doc = window[0]
    at(window, ("sweeps", "s1"), "W_plate")
    t = table(window, "sweep")
    for text, stored, shown in (("20, 30, 40 cm", "20[cm], 30[cm], 40[cm]", "20, 30, 40"), ("20:40 mm:3", "20[mm]:40[mm]:3", "20:40:3")):
        QtTest.QTest.keyClick(open_cell(t, 0, text), Qt.Key.Key_Return)
        settle()
        assert doc.get(("sweeps", "s1", "parameters", "W_plate")) == stored and t.table.item(0, 1).text() == shown


def test_a_fault_elsewhere_does_not_change_what_a_starting_value_means(window):
    doc = window[0]
    doc.set(("materials", "all"), "watr")
    b = at(window, ("physics", 0), "T")
    assert b.text() == "\u00b0C \u25be" and listed(b.choices()) == ["25 K", "25 \u00b0C", "25 \u00b0F"]
    t = next(t for t in window[1].page.findChildren(forms.NameTable) if t.isAncestorOf(b))
    QtTest.QTest.keyClick(open_cell(t, 0, "30"), Qt.Key.Key_Return)
    settle()
    assert doc.get(("physics", 0, "initial", "T")) == "30[degC]"


def test_a_button_that_can_be_clicked_has_a_list(window):
    doc = window[0]
    doc.set(("parameters", "W_plate"), "0.04")
    doc.set(("sweeps", "s1", "parameters"), {"W_plate": "1:2:3", "H": "1:2:3", "mesh.h": "1:2:3", "n": "2,4", "physics.0.Q": "1,2"})
    for name in ("W_plate", "H", "mesh.h", "n", "physics.0.Q"):
        b = at(window, ("sweeps", "s1"), name)
        assert b.isEnabled() == bool(listed(b.choices())), name
    assert at(window, ("sweeps", "s1"), "mesh.h").text() == "m \u25be"


def test_tab_goes_from_number_to_number_in_a_table(window):
    at(window, ("physics", 1), "A")
    t = window[1].page.findChild(forms.SpeciesEdit).table
    open_cell(t, 0, "2e-9")
    seen = []
    for _ in range(4):
        QtTest.QTest.keyClick(t._editor(), Qt.Key.Key_Tab)
        settle()
        seen.append((t.table.currentRow(), t.table.currentColumn()))
    assert seen == [(0, 3), (0, 4), (1, 0), (1, 1)]


def test_a_temperature_step_is_not_offered_in_degrees(window):
    doc = window[0]
    doc.set(("physics", 1), {"type": "solid", "relax_g": [0.3], "relax_tau": [5], "shift": "wlf", "C1": 17.4, "C2": "51.6[K]", "T0": 300})
    b = at(window, ("physics", 1), "C2")
    assert listed(b.choices()) == ["51.6 K"]


def test_the_unit_in_use_is_in_the_list(window):
    doc = window[0]
    doc.set(("physics", 1, "boundaries"), {"left": {"type": "concentration", "species": "A", "c": "5[mg/L]"}})
    b = at(window, ("physics", 1, "boundaries", "left"), "c")
    assert [a.text() for a in b.choices().actions() if a.isChecked()] == ["5 mg/L"]
    doc.set(("parameters", "n"), "10[percent]")
    b = at(window, ("parameters",), "n")
    assert [a.text() for a in b.choices().actions() if a.isChecked()] == ["10 percent"]


def test_three_numbers_keep_room_beside_a_long_unit(window):
    doc, panel = window
    from concursus.physics import PHYSICS
    form = forms.ParamForm(PHYSICS["heat"].params, {"velocity": ["0.125[m/s]", "0[m/s]", "0[m/s]"], "k": "1[W/(m*K)]"}, dim=3)
    form.resize(348, form.sizeHint().height())
    form.show()
    settle()
    assert form.minimumSizeHint().width() <= 348 and form.width() == 348
    fields, b = form.editor("velocity").lines(), form.findChild(forms.UnitButton, "unit:velocity")
    assert [f.text() for f in fields] == ["0.125", "0", "0"] and all(f.width() >= 40 for f in fields)
    assert form.editor("velocity").width() > form.editor("k").width() + 10          # its unit is shorter
    other = form.findChild(forms.UnitButton, "unit:k")
    assert b.width() >= min(b.sizeHint().width(), 70) and b.geometry().right() == other.geometry().right()
    form.close()


def test_the_column_does_not_get_narrower_than_its_form(app):
    from concursus.examples import EXAMPLES
    doc = Document()
    doc.new(EXAMPLES["pin_fin_3d"]["file"].read_text(encoding="utf-8"))
    panel, split = forms.FormPanel(doc), QtWidgets.QSplitter()
    split.setStyleSheet(style.SHEET)
    split.addWidget(panel)
    split.addWidget(QtWidgets.QTextEdit())
    split.resize(900, 500)
    split.show()
    settle()
    split.setSizes([10, 890])
    settle()
    assert panel.width() == panel.NARROW
    doc.select(("physics", 0))
    settle()
    assert panel.NARROW < panel.width() <= panel.WIDE and panel.page.width() <= panel.viewport().width()
    split.close()


def test_the_unit_can_be_read_in_the_narrowest_column(window):
    window[1].setStyleSheet(style.SHEET)
    window[1].resize(window[1].NARROW, 800)
    b = at(window, ("physics", 0), "rho")
    settle()
    window[1].resize(window[1].minimumWidth(), 800)
    settle()
    assert b.width() >= min(b.sizeHint().width(), b.NARROW)
    assert b.toolTip().startswith("kg/m\u00b3\nClick for other units")


def test_a_long_number_can_be_read_in_a_narrow_field(window):
    line_ = forms.ExprEdit()
    line_.setParent(window[1].page)
    line_.resize(50, 26)
    line_.show()
    other = forms.ExprEdit()
    other.setParent(window[1].page)
    other.show()
    window[1].activateWindow()
    settle()
    line_.setFocus()
    QtTest.QTest.keyClicks(line_, "3.75[cm/s]+1[mm/s]")
    assert line_.cursorPosition() == 18
    other.setFocus()
    settle()
    assert not line_.hasFocus() and line_.cursorPosition() == 0         # its start is in view
    tip = QtGui.QHelpEvent(QtCore.QEvent.Type.ToolTip, QtCore.QPoint(5, 5), line_.mapToGlobal(QtCore.QPoint(5, 5)))
    QtWidgets.QApplication.sendEvent(line_, tip)
    assert QtWidgets.QToolTip.text() == "3.75[cm/s]+1[mm/s]"
    line_.setToolTip("why it is refused")                               # what the field has to say itself is not lost
    QtWidgets.QApplication.sendEvent(line_, tip)
    assert QtWidgets.QToolTip.text() == "3.75[cm/s]+1[mm/s]\nwhy it is refused"
    QtWidgets.QToolTip.hideText()


def test_the_list_for_a_parameter_is_short_enough_for_a_small_screen(window):
    menu = at(window, ("parameters",), "n").choices()
    assert len([a for a in menu.actions() if not a.isSeparator()]) <= 18
    kinds = [a.text() for a in menu.actions() if a.menu()]
    more = next(a.menu() for a in menu.actions() if a.text() == "More")
    assert kinds[0] == "Length" and "Density" in [a.text() for a in more.actions()] and "Density" not in kinds


# ---- found by trying the window with a mouse and a keyboard
H, W = ("geometry", "params", "H"), ("geometry", "params", "W")


def key(name, *more):
    """Press a key where the cursor is."""
    QtTest.QTest.keyClick(QtWidgets.QApplication.focusWidget(), getattr(Qt.Key, f"Key_{name}"), *more)
    settle()


def type_(text):
    """Type where the cursor is. The first letter can open a cell, which then gets the others."""
    for letter in text:
        QtTest.QTest.keyClicks(QtWidgets.QApplication.focusWidget(), letter)
    settle()


def test_a_number_typed_after_a_refused_one_reaches_the_file(window):
    """The form was built again under the cursor, and the unit buttons that went away took the keyboard from the field."""
    doc = window[0]
    undo, _ = undo_keys(window)
    at(window, ("geometry",), "H")
    click(line(window, "H"))
    enter(line(window, "H"), "25 kg")
    settle()
    assert line(window, "H").hasFocus()
    write(line(window, "H"), "12 mm")
    click(line(window, "W"))
    assert doc.get(H) == "12[mm]"
    click(line(window, "H"))
    enter(line(window, "H"), "25 kg")
    settle()
    undo(line(window, "H"))
    assert doc.get(H) == "12[mm]" and line(window, "H").hasFocus()
    line(window, "H").selectAll()
    type_("14")
    key("Return")
    assert doc.get(H) == "14[mm]"


def test_a_number_typed_in_a_field_found_by_name_reaches_the_file(window):
    doc = window[0]
    at(window, ("mesh",), "h")
    click(line(window, "h"))
    at(window, ("geometry",), "H")
    line(window, "H").setFocus()
    settle()
    line(window, "H").selectAll()
    type_("14")
    click(line(window, "W"))
    assert doc.get(H) == "14[mm]"


def test_tab_visits_fields_that_were_left_before(window):
    at(window, ("geometry",), "H")
    click(line(window, "H"))
    click(line(window, "W"))
    seen = []
    for back in (False, False, True, True):
        key("Backtab" if back else "Tab")
        seen.append(QtWidgets.QApplication.focusWidget().objectName())
    assert seen[0] == "field:H" and seen[2:] == ["field:H", "field:W"]


def test_the_unit_of_another_field_opens_its_list_and_stores_the_number(window):
    doc = window[0]
    b = at(window, ("geometry",), "H")
    write(line(window, "W"), "33 mm")
    menu = click(b)
    assert menu is not None and doc.get(W) == "33[mm]" and "10 cm" in listed(menu)
    menu.close()
    for wrong in ("25 kg", "0"):                                # the shape cannot be built, so the form is made again meanwhile
        b = at(window, ("geometry",), "H")
        write(line(window, "W"), wrong)
        menu = click(b)
        assert menu is not None and "10 cm" in listed(menu), wrong
        menu.close()


def test_the_unit_button_closes_its_list(window):
    b = at(window, ("geometry",), "H")
    menu = click(b)
    assert menu is not None
    QtTest.QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.mapFromGlobal(b.mapToGlobal(b.rect().center())))
    settle()
    assert QtWidgets.QApplication.activePopupWidget() is None


def test_a_formula_has_no_list_of_units(window):
    """A unit picked beside a formula was forgotten without a word, and Undo then brought back 10 beside m."""
    doc = window[0]
    undo, _ = undo_keys(window)
    b = at(window, ("geometry",), "H")
    write(line(window, "H"), "W_plate/2")
    menu = click(b)
    assert [a.isEnabled() for a in menu.actions()] == [False] and "2[mm]*n" in menu.actions()[0].text()
    key_ = QtTest.QTest.keyClick
    key_(menu, Qt.Key.Key_Escape)
    settle()
    assert line(window, "H").hasFocus() and line(window, "H").text() == "W_plate/2"
    key("Return")
    assert doc.get(H) == "W_plate/2"
    undo(line(window, "H"))
    b = at(window, ("geometry",), "H")
    assert (doc.get(H), line(window, "H").text(), b.text()) == ("10[mm]", "10", "mm \u25be")
    line(window, "H").setFocus()
    key("Return")
    assert doc.get(H) == "10[mm]"


@pytest.mark.parametrize("typed", ["", "12"])
def test_a_unit_picked_beside_a_wrong_one_is_kept(window, typed):
    """The field wrote the old unit back when it was left."""
    doc = window[0]
    doc.set(H, "25[kg]")
    b = at(window, ("geometry",), "H")
    click(line(window, "H"))
    if typed:
        write(line(window, "H"), typed)
    steps = doc.undo_stack.count()
    choose(click(b), f"{typed or 25} cm")
    click(line(window, "W"))
    assert doc.get(H) == f"{typed or 25}[cm]" and doc.undo_stack.count() == steps + 1


def test_a_sum_takes_the_unit_picked_for_it(window):
    doc = window[0]
    doc.set(H, 0.01)
    b = at(window, ("geometry",), "H")
    write(line(window, "H"), "25*2")
    choose(click(b), "25*2 cm")
    assert doc.get(H) == "(25*2)[cm]" and line(window, "H").text() == "25*2" and b.isEnabled()
    write(line(window, "H"), "3*2")
    menu = click(b)
    choose(menu, "3*2 mm")
    assert doc.get(H) == "(3*2)[mm]"


def test_a_unit_picked_beside_a_cleared_diffusivity_keeps_it(window):
    doc = window[0]
    b = at(window, ("physics", 1), "B")
    t = window[1].page.findChild(forms.SpeciesEdit).table
    open_cell(t, 1, "")
    menu = click(b)
    assert "mm\u00b2/s" in listed(menu)                          # the list has no number either
    choose(menu, "mm\u00b2/s")
    assert doc.get(("physics", 1, "species", "B", "D")) == "2e-5[cm^2/s]" and t.table.item(1, 1).text() == "2e-5"


def test_redo_waits_while_a_number_is_typed(window):
    """It put another unit beside the number being typed."""
    doc = window[0]
    undo, redo = undo_keys(window)
    at(window, ("geometry",), "H")
    enter(line(window, "H"), "3 cm")
    undo(line(window, "H"))
    line(window, "H").selectAll()
    type_("7")
    redo(line(window, "H"))
    assert doc.get(H) == "10[mm]" and line(window, "H").text() == "7"
    key("Return")
    assert doc.get(H) == "7[mm]"


def test_a_step_of_the_file_leaves_a_number_being_typed_its_unit(window):
    """Undo in the menu bar of a Mac does not go through the field."""
    doc = window[0]
    b = at(window, ("geometry",), "H")
    enter(line(window, "H"), "3 cm")
    write(line(window, "H"), "7")
    doc.undo_stack.undo()
    settle()
    assert (line(window, "H").text(), b.text()) == ("7", "cm \u25be")
    key("Return")
    assert doc.get(H) == "7[cm]"
    b = at(window, ("parameters",), "W_plate")
    t = table(window, "parameters")
    QtTest.QTest.keyClick(open_cell(t, 0, "5 cm"), Qt.Key.Key_Return)
    settle()
    open_cell(t, 0, "6")
    doc.undo_stack.undo()
    settle()
    assert (t._editor().text(), t.unit("W_plate")) == ("6", "cm")
    key("Return")
    assert doc.get(("parameters", "W_plate")) == "6[cm]"


def test_undo_takes_back_a_number_that_was_refused_and_nothing_else(window):
    doc = window[0]
    undo, _ = undo_keys(window)
    doc.set(("mesh", "h"), "3[mm]")
    window[0].select(())
    settle()
    field = line(window, "order")
    was, steps = field.text(), doc.undo_stack.index()
    enter(field, "2.5")
    settle()
    assert "whole number" in window[1].page.findChild(QtWidgets.QLabel, "problem:order").text()
    undo(field)
    assert field.text() == was and doc.undo_stack.index() == steps and doc.get(("mesh", "h")) == "3[mm]"
    assert not window[1].page.findChild(QtWidgets.QLabel, "problem:order").text()


def test_a_swept_temperature_step_is_not_offered_in_degrees(window):
    doc = window[0]
    doc.new("""geometry: {template: rectangle, params: {W: "10[mm]", H: "10[mm]"}}
physics:
- {type: solid, E: "1[GPa]", nu: 0.3, relax_g: [0.3], relax_tau: ["5[s]"], shift: wlf, C1: 17.4, C2: "51.6[K]", T_shift: "100[degC]"}
sweeps:
  s1: {parameters: {physics.0.C2: "40:60:3", physics.0.T_shift: "90:110:3"}}
""")
    assert listed(at(window, ("sweeps", "s1"), "physics.0.C2").choices()) == ["40, 60 K"]
    assert "90, 110 \u00b0C" in listed(at(window, ("sweeps", "s1"), "physics.0.T_shift").choices())
    b = at(window, ("physics", 0), "C2")
    assert "as in 5 K." in b.toolTip()
    doc.set(("physics", 0, "C2"), "51.6[kg]")
    assert at(window, ("physics", 0), "C2").toolTip().endswith("Pick one for WLF: C2.")


def test_a_formula_typed_in_a_cell_is_not_thrown_away(window):
    doc = window[0]
    b = at(window, ("parameters",), "W_plate")
    t = table(window, "parameters")
    open_cell(t, 0, "n*10[mm]")
    menu = click(b)
    assert [a.isEnabled() for a in menu.actions()] == [False]
    menu.close()
    settle()
    assert t._editor().text() == "n*10[mm]"
    b.picked.emit("cm", False)                                  # should a unit come through all the same
    settle()
    assert doc.get(("parameters", "W_plate")) == "n*10[mm]"
    b = at(window, ("parameters",), "n")
    open_cell(t, 2, "2*4")
    choose(click(b), "2*4, no unit")
    assert doc.get(("parameters", "n")) == "2*4" and at(window, ("parameters",), "n").text() == "none \u25be"


def test_the_list_beside_a_sweep_has_the_numbers_being_typed(window):
    doc = window[0]
    b = at(window, ("sweeps", "s1"), "W_plate")
    t = table(window, "sweep")
    where = ("sweeps", "s1", "parameters", "W_plate")
    open_cell(t, 0, "1, 2, 3")
    choose(click(b), "1, 2, 3 cm")
    assert doc.get(where) == "1[cm], 2[cm], 3[cm]"
    QtTest.QTest.keyClick(open_cell(t, 0, "5:15:5 mm"), Qt.Key.Key_Return)
    settle()
    assert doc.get(where) == "5[mm]:15[mm]:5" and t.table.item(0, 1).text() == "5:15:5" and t.unit("W_plate") == "mm"
    QtTest.QTest.keyClick(open_cell(t, 0, "5:15:4"), Qt.Key.Key_Return)
    settle()
    assert doc.get(where) == "5[mm]:15[mm]:4"


def test_a_table_stays_whole_in_the_narrowest_column(window):
    doc, panel = window
    doc.set(("parameters", "n"), "3[mol/(cm^2*min)]")
    b = at(window, ("parameters",), "n")
    panel.resize(panel.minimumWidth(), 800)
    settle()
    t = table(window, "parameters").table
    assert t.viewport().width() >= sum(t.columnWidth(c) for c in range(t.columnCount())) and t.horizontalScrollBar().maximum() == 0
    assert t.columnWidth(1) >= 60 and b.width() >= min(b.sizeHint().width(), b.NARROW)


def test_tab_goes_on_from_a_new_name(window):
    doc = window[0]
    at(window, ("parameters",), "n")
    t = table(window, "parameters")
    t.add_button.click()
    settle()
    type_("gap")
    key("Tab")
    assert (t.table.currentRow(), t.table.currentColumn()) == (4, 1)
    t._editor().selectAll()
    type_("5")
    key("Return")
    assert str(doc.get(("parameters", "gap"))) == "5" and list(doc.get(("parameters",)))[-1] == "gap"


def test_a_check_of_the_model_leaves_an_open_cell_alone(window):
    """A check marks the rows that have a fault. That put the old text back in the cell, and the first letters were lost."""
    doc = window[0]
    at(window, ("parameters",), "n")
    t = table(window, "parameters")
    doc.set(("parameters", "area"), "W_plate*q")
    t.add_button.click()
    settle()
    type_("thick")
    doc.validate_now()
    settle()
    type_("ness")
    key("Return")
    assert "thickness" in doc.get(("parameters",))


def test_undo_in_an_open_cell_goes_on_to_the_file(window):
    doc = window[0]
    undo, _ = undo_keys(window)
    at(window, ("parameters",), "W_plate")
    t = table(window, "parameters")
    QtTest.QTest.keyClick(open_cell(t, 0, "50"), Qt.Key.Key_Return)
    settle()
    t.table.editItem(t.table.item(0, 1))
    settle()
    undo(t._editor())
    assert doc.get(("parameters", "W_plate")) == "40[mm]"


def test_a_parameter_can_be_converted_to_the_units_in_its_own_list(window):
    window[0].set(("parameters", "n"), "3[GHz]")
    menu = at(window, ("parameters",), "n").choices()
    convert = next(a.menu() for a in menu.actions() if a.menu() and a.text().startswith("Convert"))
    assert "3000 MHz" in [a.text() for a in convert.actions()] and any(a.text().endswith(" Hz") for a in convert.actions())


def test_a_number_after_tab_replaces_the_old_one(window):
    """After a refused number the form was built again, and the text under the cursor was no longer selected."""
    doc = window[0]
    at(window, ("geometry",), "W")
    click(line(window, "W"))
    write(line(window, "W"), "25 kg")
    key("Tab")
    type_("12")
    key("Return")
    assert doc.get(H) == "12[mm]"


def test_a_long_problem_does_not_make_the_form_wider(window):
    doc, panel = window
    at(window, ("geometry",), "H")
    before = panel.page.minimumSizeHint().width()
    enter(line(window, "H"), "W_plate*1.5+n*2.5[mm]+W_plate*3.5+W_plate*4.5+n*7[mm]*")
    doc.validate_now()
    settle()
    assert panel.page.findChild(QtWidgets.QLabel, "problem:H").text() and panel.page.minimumSizeHint().width() <= before


def test_a_form_opens_no_windows_of_its_own(window, app):
    class Watch(QtCore.QObject):
        seen = []

        def eventFilter(self, w, e):
            if e.type() == QtCore.QEvent.Type.Show and isinstance(w, QtWidgets.QLabel) and w.isWindow():
                self.seen.append(w.text())
            return False
    watch = Watch()
    app.installEventFilter(watch)
    try:
        for path in (("geometry",), ("physics", 0), ("mesh",), ("study",)):
            window[0].select(path)
            settle()
    finally:
        app.removeEventFilter(watch)
    assert not watch.seen


def test_help_stays_with_a_text_that_is_cut_short(window):
    window[0].set(("physics", 0, "velocity"), ["123.456789012345[mm/s]", "0"])
    at(window, ("physics", 0), "velocity")
    editor = window[1].page.findChild(forms.VectorEdit)
    editor.setToolTip("what this is for")
    first = editor.lines()[0]
    first.resize(50, 26)

    def tip(w):
        here = QtCore.QPoint(5, 5)
        QtWidgets.QApplication.sendEvent(w, QtGui.QHelpEvent(QtCore.QEvent.Type.ToolTip, here, w.mapToGlobal(here)))
        return QtWidgets.QToolTip.text()
    assert tip(first) == "123.456789012345\nwhat this is for"
    first.put("")
    first.setPlaceholderText("0.123456789012345")
    assert tip(first) == "0.123456789012345\nwhat this is for"
    QtWidgets.QToolTip.hideText()


def test_the_same_number_in_another_unit_is_a_new_value(window):
    """The field was emptied, a unit was picked, and 10 was typed again: it showed 10 cm and the file kept 10 mm."""
    doc = window[0]
    undo, _ = undo_keys(window)
    b = at(window, ("geometry",), "H")
    write(line(window, "H"), "")
    choose(click(b), "cm")
    undo(line(window, "H"))
    assert (line(window, "H").text(), b.text()) == ("10", "mm \u25be")
    key("Return")
    assert doc.get(H) == "10[mm]" and doc.undo_stack.count() == 0
    write(line(window, "H"), "")
    choose(click(b), "cm")
    type_("10")
    key("Return")
    assert doc.get(H) == "10[cm]" and b.text() == "cm \u25be"
    doc.new(MODEL + 'study: {type: transient, t_end: "10[min]", dt: "1[s]", times: ["1[min]", "2[min]"]}\n')
    b = at(window, ("study",), "times")
    times = window[1].page.findChild(forms.VectorEdit, "field:times").lines()[0]
    write(times, "")
    menu = click(b)
    assert listed(menu)[-2:] == ["h", "day"] and not [a for a in menu.actions() if a.menu()]
    choose(menu, "h")
    type_("1, 2")
    key("Return")
    assert list(doc.get(("study", "times"))) == ["1[h]", "2[h]"]


def test_the_unit_of_a_value_for_one_domain_stays_with_it(window):
    """The form was built again under the click, and the list of the main Q opened."""
    doc = window[0]
    doc.set(("physics", 0, "Q"), "0.02[W/cm^3]")
    doc.set(("physics", 0, "per_domain"), {"domain": {"rho": "900[kg/m^3]", "Q": "7[W/cm^3]"}})
    at(window, ("physics", 0), "Q")
    only = window[1].page.findChild(forms.ParamForm, "form:only:domain")
    write(only.editor("rho"), "")
    menu = click(only.findChild(forms.UnitButton, "unit:Q"))
    assert menu is not None and all(t.startswith("7 ") for t in listed(menu))
    choose(menu, listed(menu)[1])
    assert doc.get(("physics", 0, "Q")) == "0.02[W/cm^3]"
    assert dict(doc.get(("physics", 0, "per_domain", "domain"))) == {"Q": "7[kW/m^3]"}


@pytest.mark.parametrize("active", ["the window", "the list"])  # the second is what Qt does on macOS without a screen
def test_a_name_is_taken_while_the_list_of_names_is_open(window, active):
    """Qt keeps the end of the typing from the line then. A run used the old number."""
    doc, panel = window
    doc.set(("parameters", "W_pl"), "5[mm]")
    at(window, ("geometry",), "H")
    field = line(window, "H")
    write(field, "W_pl")
    settle()
    assert field._completer.popup().isVisible()
    if active == "the list":
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            QtWidgets.QApplication.setActiveWindow(field._completer.popup())
    panel.flush()
    settle()
    assert doc.get(H) == "W_pl" and field.hasFocus() and not field._completer.popup().isVisible()


def test_convert_leaves_the_other_numbers_of_a_vector(window):
    doc = window[0]
    doc.set(("physics", 0, "velocity"), ["1[mm/s]", "2[mm/s]"])
    b = at(window, ("physics", 0), "velocity")
    x = window[1].page.findChild(forms.VectorEdit, "field:velocity").lines()[0]
    write(x, "5 cm/s")
    menu = click(b)
    assert not [a for a in menu.actions() if a.menu()]           # they stand in different units now
    menu.close()
    x.setFocus()
    key("Return")
    assert list(map(str, doc.get(("physics", 0, "velocity")))) == ["5[cm/s]", "2[mm/s]"]


def test_a_refused_number_keeps_its_mark_while_it_stands_there(window):
    doc, panel = window
    undo, redo = undo_keys(window)
    doc.set(("order",), 2)
    doc.select(())
    settle()

    def told():
        return "whole number" in panel.page.findChild(QtWidgets.QLabel, "problem:order").text()
    field = line(window, "order")
    enter(field, "2.5")
    doc.validate_now()
    settle()
    assert told() and field.text() == "2.5" and panel.refused().startswith("Element order: ")
    undo(field)
    assert not told() and field.text() == "2" and not panel.refused()
    redo(field)
    key("Return")
    assert told()
    undo(field)
    enter(field, "2.5")
    assert told()
    enter(field, "3")
    assert not told() and str(doc.get(("order",))) == "3" and not panel.refused()


def test_the_field_clicked_after_a_new_name_takes_what_is_typed(window):
    doc = window[0]
    doc.set(("outputs",), {"o1": {"kind": "point", "expr": "T", "at": ["1[mm]", "2[mm]"]}})
    doc.select(("outputs", "o1"))
    window[1].activateWindow()
    settle()
    write(window[1].page.findChild(forms.ParamForm, "form:name").editor("name"), "peak")
    click(window[1].page.findChild(forms.VectorEdit, "field:at").lines()[0])
    QtWidgets.QApplication.focusWidget().selectAll()
    type_("5")
    key("Return")
    assert list(doc.get(("outputs", "peak", "at"))) == ["5[mm]", "2[mm]"]


def test_a_number_typed_after_undo_replaces_the_one_that_came_back(window):
    """60 was typed behind the 40, which gave 4060."""
    doc = window[0]
    undo, _ = undo_keys(window)
    at(window, ("parameters",), "W_plate")
    t = table(window, "parameters")
    QtTest.QTest.keyClick(open_cell(t, 0, "50"), Qt.Key.Key_Return)
    settle()
    t.table.editItem(t.table.item(0, 1))
    settle()
    undo(t._editor())
    assert t._editor().selectedText() == "40"
    type_("60")
    key("Return")
    assert doc.get(("parameters", "W_plate")) == "60[mm]"
    at(window, ("geometry",), "H")
    enter(line(window, "H"), "50")
    click(line(window, "W"))
    line(window, "H").setFocus(Qt.FocusReason.TabFocusReason)
    settle()
    undo(line(window, "H"))
    type_("60")
    key("Return")
    assert doc.get(H) == "60[mm]"


def test_a_check_keeps_the_text_of_an_open_cell_selected(window):
    doc = window[0]
    at(window, ("parameters",), "n")
    t = table(window, "parameters")
    doc.set(("parameters", "area"), "W_plate*q")
    t.table.setFocus()
    t.table.setCurrentCell(3, 0)
    t.table.editItem(t.table.item(3, 0))
    settle()
    doc.validate_now()
    settle()
    assert t._editor().selectedText() == "area"


def test_the_cell_that_was_clicked_is_the_one_typed_in(window):
    """The number just typed made the shape valid, the form was built again, and the next number went into the first cell."""
    doc = window[0]
    doc.set(("parameters", "W_plate"), "0[mm]")
    doc.validate_now()
    at(window, ("parameters",), "W_plate")
    t = table(window, "parameters")
    open_cell(t, 0, "50")
    QtTest.QTest.mouseClick(t.table.viewport(), Qt.MouseButton.LeftButton, pos=t.table.visualItemRect(t.table.item(1, 1)).center())
    settle()
    t = table(window, "parameters")
    assert (t.table.currentRow(), t.table.currentColumn()) == (1, 1) and doc.get(("parameters", "W_plate")) == "50[mm]"
    type_("90")
    key("Return")
    assert doc.get(("parameters", "T_in")) == "90[degC]" and doc.get(("parameters", "W_plate")) == "50[mm]"


def test_a_cell_shows_the_file_after_a_convert_that_changes_nothing(window):
    doc = window[0]
    b = at(window, ("parameters",), "W_plate")
    t = table(window, "parameters")
    open_cell(t, 0, "0.04 m")
    pick(b, "40 mm", convert=True)
    settle()
    assert doc.get(("parameters", "W_plate")) == "40[mm]" and t.table.item(0, 1).text() == "40"
    pick(b, "40 cm")
    assert doc.get(("parameters", "W_plate")) == "40[cm]"


@pytest.mark.parametrize("path, name, old, new", [(("sweeps", "s1"), "sweep", "W_plate", "n"), (("mesh",), "refine", "left", "right")])
def test_two_rows_cannot_have_one_name(window, path, name, old, new):
    """The file got the same key twice, and one of the rows was gone."""
    doc = window[0]
    doc.set(("mesh", "refine", "right"), "0.5[mm]")
    before = doc.text
    at(window, path, old)
    t = table(window, name)
    QtTest.QTest.keyClick(open_cell(t, t.names().index(old), new, 0), Qt.Key.Key_Return)
    settle()
    assert doc.text == before and "row of its own" in t.problem.text() and old in t.names()


@pytest.mark.parametrize("path, name, row, col, typed, says", [
    (("parameters",), "parameters", 0, 0, "t", "taken"), (("parameters",), "parameters", 0, 1, "", "needs a value"),
    (("sweeps", "s1"), "sweep", 0, 0, "n", "row of its own"), (("mesh",), "refine", 0, 0, "right", "row of its own"),
    (("physics", 0), "initial", 0, 1, "", "needs a value"), (("physics", 1), "species", 0, 1, "", "needs a value"),
    (("physics", 1), "species", 0, 0, "B", "a name of its own")])
def test_the_reason_stays_when_the_check_comes(window, path, name, row, col, typed, says):
    """The check of the edit before it came a moment later and took the reason away."""
    doc = window[0]
    doc.set(("mesh", "refine", "right"), "0.5[mm]")
    at(window, path, "")

    def there():
        return table(window, name) if name != "species" else window[1].page.findChild(forms.SpeciesEdit).table
    before = doc.text
    QtTest.QTest.keyClick(open_cell(there(), row, typed, col), Qt.Key.Key_Return)
    settle()
    doc.validate_now()
    assert doc.text == before and says in there().problem.text() and there().problem.isVisible()
    QtTest.QTest.keyClick(open_cell(there(), row, "3", 1), Qt.Key.Key_Return)
    settle()
    assert doc.text != before and says not in there().problem.text()


def test_the_reason_a_domain_stays_ticked_stays_too(window):
    doc = window[0]
    at(window, ("physics", 0), "Q")
    form = window[1].page.findChild(forms.ParamForm, "form:domains")
    next(iter(form.editor("domains").boxes.values())).click()
    doc.validate_now()
    assert "at least one" in form.problem("domains")
    doc.set(("physics", 0, "Q"), "3[W/m^3]")
    assert form.problem("domains") == ""


def test_a_cleared_cell_keeps_a_starting_value_and_a_diffusivity(window):
    """T became 0 K and D left the file, where the solver has a value of its own."""
    doc = window[0]
    before = doc.text
    b = at(window, ("physics", 0), "T")
    t = next(t for t in window[1].page.findChildren(forms.NameTable) if t.isAncestorOf(b))
    QtTest.QTest.keyClick(open_cell(t, 0, ""), Qt.Key.Key_Return)
    settle()
    assert doc.text == before and "needs a value" in t.problem.text() and t.table.item(0, 1).text() == "25"
    at(window, ("physics", 1), "A")
    t = window[1].page.findChild(forms.SpeciesEdit).table
    QtTest.QTest.keyClick(open_cell(t, 1, ""), Qt.Key.Key_Return)
    settle()
    assert doc.text == before and "needs a value" in t.problem.text() and t.table.item(1, 1).text() == "2e-5"
    QtTest.QTest.keyClick(open_cell(t, 0, "", 3), Qt.Key.Key_Return)        # a reaction can be taken out
    settle()
    assert "R" not in doc.get(("physics", 1, "species", "A"))


@pytest.mark.parametrize("path, name, row, new", [(("parameters",), "parameters", 0, "wide"), (("mesh",), "refine", 0, "right"),
                                                  (("sweeps", "s1"), "sweep", 0, "H")])
def test_tab_after_a_new_name_goes_to_its_value(window, path, name, row, new):
    """The form was built again under the cell, and the number typed next was lost."""
    doc = window[0]
    doc.select(path)
    window[1].activateWindow()
    settle()
    open_cell(table(window, name), row, new, 0)
    key("Tab")
    t = table(window, name)
    assert (t.table.currentRow(), t.table.currentColumn()) == (row, 1) and t._editor() is not None
    type_("7")
    key("Return")
    base = {"parameters": ("parameters",), "refine": ("mesh", "refine"), "sweep": ("sweeps", "s1", "parameters")}[name]
    assert str(doc.get((*base, new))).startswith("7")


@pytest.mark.parametrize("col, text, more, there", [(1, "12", "5", ("W_plate", "125[mm]")), (0, "ab", "c", ("abc", "40[mm]"))])
def test_typing_goes_on_in_a_cell_after_saving(window, col, text, more, there):
    doc, panel = window
    at(window, ("parameters",), "W_plate")
    open_cell(table(window, "parameters"), 0, text, col)
    panel.flush()
    settle()
    type_(more)
    key("Return")
    assert doc.get(("parameters", there[0])) == there[1]


@pytest.mark.parametrize("row, col, text", [(4, 0, "gap"), (0, 1, "50"), (2, 0, "m")])
def test_the_first_click_on_a_unit_opens_its_list_with_a_new_row_open(window, row, col, text):
    b = at(window, ("parameters",), "T_in")
    t = table(window, "parameters")
    if text != "m":
        t.add_button.click()
        settle()
    open_cell(t, row, text, col)
    menu = click(b)
    settle()
    menu = QtWidgets.QApplication.activePopupWidget()
    assert menu is not None and "20 K" in listed(menu)
    menu.close()


def test_a_field_outside_the_model_has_its_own_undo(window):
    """The settings of a picture on the Results page are no step of the model file."""
    doc = window[0]
    page = QtWidgets.QWidget()
    field = forms.ExprEdit()
    field.setParent(page)
    page.show()
    page.activateWindow()
    settle()
    field.put("T")
    enter(field, "2*T")
    assert field.isUndoAvailable()
    field.undo()
    assert field.text() == "T" and doc.undo_stack.count() == 0
    page.close()


def test_a_place_typed_by_hand_is_taken_when_saving(window):
    doc, panel = window
    doc.set(H, "10[kg]")
    doc.set(("outputs",), {"a1": {"kind": "average", "expr": "T"}})
    doc.select(("outputs", "a1"))
    panel.activateWindow()
    settle()
    where = panel.page.findChild(forms.Combo, "field:on")
    assert where.isEditable()                                   # the places of a shape that cannot be built are not known
    where.setFocus()
    where.lineEdit().selectAll()
    QtTest.QTest.keyClicks(where, "left")
    panel.flush()
    settle()
    assert doc.get(("outputs", "a1", "on")) == "left"
