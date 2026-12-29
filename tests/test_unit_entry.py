"""Numbers with units in the window: what a typed text means, the list of units beside a field, and what the file gets."""
import os

import pytest

from concursus import units
from concursus.gui import entry

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6 import QtCore, QtTest, QtWidgets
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
    ("25 kg", "m", "", "25[kg]"), ("25 bananas", "m", "", "25[bananas]"), ("1e-3 m", "m", "", "1e-3[m]"),
])
def test_what_a_typed_text_means(text, si, beside, means):
    assert entry.typed(text, si, beside) == means


@pytest.mark.parametrize("texts, si, shown", [
    (["25[mm]"], "m", (["25"], "mm")), (["0.025"], "m", (["0.025"], "")), ([""], "m", ([""], "")),
    (["5[mm/s]", "0"], "m/s", (["5", "0"], "mm/s")), (["0", "0"], "m/s", (["0", "0"], "")),
    (["5[mm]", "5[cm]"], "m", None), (["5[mm]", "5"], "m", None), (["25[kg]"], "m", None), (["W/2"], "m", None),
    (["20[degC]", "0"], "K", None), (["(1)+(2)"], "m", None), (["(1+2)[mm]"], "m", (["1+2"], "mm")),
    (["2[mg/L]"], "mol/m3", (["2"], "mg/L")),
])
def test_the_number_and_the_unit_shown_for_a_text(texts, si, shown):
    assert entry.shared(texts, si) == shown


@pytest.mark.parametrize("texts, si, beside, to, convert, become", [
    (["25"], "m", "", "mm", False, ["25[mm]"]), (["0.025"], "m", "", "mm", True, ["25[mm]"]),
    (["25"], "m", "mm", "", False, ["25"]), (["25"], "m", "mm", "", True, ["0.025"]),
    (["20"], "K", "degC", "", True, ["293.15"]), (["293.15"], "K", "", "degC", True, ["20[degC]"]),
    (["5", "0"], "m/s", "mm/s", "cm/s", True, ["0.5[cm/s]", "0"]), (["5[mm]", "5[cm]"], "m", "", "mm", False, ["5[mm]", "5[mm]"]),
    (["25[kg]"], "m", "", "mm", False, ["25[mm]"]), (["W/2"], "m", "", "mm", False, None),
])
def test_picking_a_unit_keeps_the_number_and_converting_keeps_the_size(texts, si, beside, to, convert, become):
    assert entry.repick(texts, si, beside, to, convert) == become


@pytest.mark.parametrize("text", ["1[mm]:5[mm]:9", "log:1e-3:1:4", "1:5:3"])
def test_the_values_of_a_sweep_come_apart_and_together(text):
    ends, build = entry.swept(text)
    assert build(ends) == text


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


def at(window, path, name):
    window[0].select(path)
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
    to = listed(b.choices())[1]
    pick(b, to)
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
    pick(b, "W/cm\u00b2")                                       # nothing sensible to convert: the number is kept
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
    pick(at(window, ("parameters",), "n"), "6 none")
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
