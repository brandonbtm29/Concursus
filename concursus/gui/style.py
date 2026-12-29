"""Colours, the window stylesheet and the small status marks, in one place."""
from __future__ import annotations

COLORS = {
    "navy": "#122A44", "navy_soft": "#1D3B5C", "orange": "#FF8C42", "orange_dark": "#E0722B",
    "ink": "#1B2430", "muted": "#66727F", "line": "#D5DBE2", "panel": "#F5F7FA", "paper": "#FFFFFF",
    "ok": "#2E9B62", "warning": "#D9930D", "error": "#D64545", "off": "#A7B0BA", "select": "#DCE9F7",
}
MONO = "JetBrains Mono, Menlo, Consolas, DejaVu Sans Mono, monospace"

SHEET = """
QMainWindow, QWidget { color: %(ink)s; font-size: 13px; }
QMainWindow { background: %(panel)s; }
QWidget#topbar { background: %(navy)s; }
QWidget#topbar QLabel { color: white; }
QWidget#topbar QPushButton, QWidget#topbar QToolButton { color: white; background: %(navy_soft)s; border: 0; border-radius: 5px;
    padding: 6px 12px; }
QWidget#topbar QPushButton:hover, QWidget#topbar QToolButton:hover { background: #2A4D74; }
QWidget#topbar QPushButton:disabled { color: #8FA2B8; }
QWidget#topbar QPushButton[role="primary"] { background: %(orange)s; color: %(navy)s; font-weight: 600; }
QWidget#topbar QPushButton[role="primary"]:hover { background: %(orange_dark)s; }
QWidget#topbar QPushButton[role="switch"] { border-radius: 0; padding: 7px 16px; background: transparent; color: #B8C7D9; }
QWidget#topbar QPushButton[role="switch"]:checked { color: white; border-bottom: 3px solid %(orange)s; font-weight: 600; }
QPushButton { background: %(paper)s; border: 1px solid %(line)s; border-radius: 5px; padding: 5px 10px; }
QPushButton:hover { border-color: %(navy_soft)s; }
QPushButton:disabled { color: %(off)s; background: %(panel)s; }
QPushButton:checked { background: %(select)s; border-color: %(navy_soft)s; }
QPushButton[role="primary"] { background: %(orange)s; border-color: %(orange)s; color: %(navy)s; font-weight: 600; }
QPushButton[role="quiet"] { border: 0; background: transparent; color: %(navy_soft)s; }
QPushButton[role="quiet"]:disabled { color: %(off)s; }
QLineEdit, QComboBox, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox { background: %(paper)s; border: 1px solid %(line)s;
    border-radius: 4px; padding: 4px 6px; selection-background-color: %(select)s; selection-color: %(ink)s; }
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus { border-color: %(orange)s; }
QLineEdit[problem="true"] { border-color: %(error)s; background: #FDF1F1; }
QLabel[role="heading"] { font-size: 15px; font-weight: 600; color: %(navy)s; }
QLabel[role="section"] { font-size: 11px; font-weight: 600; color: %(muted)s; }
QLabel[role="hint"] { color: %(muted)s; font-size: 12px; }
QLabel[role="problem"] { color: %(error)s; font-size: 12px; }
QLabel[role="caution"] { background: #FFF4DB; border: 1px solid %(warning)s; border-radius: 4px; padding: 6px 8px; }
QLabel[role="unit"] { color: %(muted)s; }
QToolButton[role="unit"] { background: %(paper)s; border: 1px solid %(line)s; border-radius: 4px; padding: 4px 5px; color: %(navy_soft)s; }
QToolButton[role="unit"]:hover { border-color: %(navy_soft)s; }
QToolButton[role="unit"]:disabled { background: transparent; border-color: transparent; color: %(muted)s; }
QToolButton[place="table"] { background: transparent; border: 0; border-radius: 0; padding: 0; }
QTreeWidget, QListWidget, QTableWidget, QTreeView, QListView, QTableView { background: %(paper)s; border: 1px solid %(line)s;
    border-radius: 4px; alternate-background-color: %(panel)s; }
QTreeWidget::item, QListWidget::item { padding: 3px 2px; }
QTreeWidget::item:selected, QListWidget::item:selected, QTableWidget::item:selected { background: %(select)s; color: %(ink)s; }
QHeaderView::section { background: %(panel)s; border: 0; border-bottom: 1px solid %(line)s; padding: 4px 6px; font-weight: 600; }
QTabWidget::pane { border: 1px solid %(line)s; border-radius: 4px; background: %(paper)s; }
QTabBar::tab { padding: 5px 12px; color: %(muted)s; border: 0; }
QTabBar::tab:selected { color: %(navy)s; font-weight: 600; border-bottom: 2px solid %(orange)s; }
QSplitter::handle { background: %(line)s; }
QSplitter::handle:horizontal { width: 1px; } QSplitter::handle:vertical { height: 1px; }
QStatusBar { background: %(paper)s; border-top: 1px solid %(line)s; color: %(muted)s; }
QProgressBar { border: 1px solid %(line)s; border-radius: 4px; background: %(paper)s; text-align: center; height: 14px; }
QProgressBar::chunk { background: %(orange)s; border-radius: 3px; }
QScrollArea { border: 0; }
QToolTip { background: %(navy)s; color: white; border: 0; padding: 4px 6px; }
""" % COLORS


def mono_font(size=12):
    """The font for numbers and code. Its size is in pixels like that of the style sheet: a point is larger on Windows."""
    from PySide6 import QtGui
    f = QtGui.QFont()
    f.setFamilies([s.strip() for s in MONO.split(",")])
    f.setStyleHint(QtGui.QFont.StyleHint.Monospace)
    f.setPixelSize(size)
    return f


_marks = {}


def mark(status, size=12):
    """A small round status mark as a QIcon: ok, warning, error, off, or running."""
    from PySide6 import QtCore, QtGui
    key = (status, size)
    if key not in _marks:
        pm = QtGui.QPixmap(size * 2, size * 2)
        pm.setDevicePixelRatio(2)
        pm.fill(QtCore.Qt.GlobalColor.transparent)
        p = QtGui.QPainter(pm)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        colour = QtGui.QColor(COLORS.get(status, COLORS["orange"]))
        if status == "off":
            p.setPen(QtGui.QPen(colour, 1.4))
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        else:
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(colour)
        r = size * 0.3
        p.drawEllipse(QtCore.QPointF(size / 2, size / 2), r, r)
        p.end()
        _marks[key] = QtGui.QIcon(pm)
    return _marks[key]


def apply(app):
    """Give the whole app one light look on every system, also when the system runs in dark mode."""
    from PySide6 import QtCore, QtGui
    app.setStyle("Fusion")
    try:
        app.styleHints().setColorScheme(QtCore.Qt.ColorScheme.Light)
    except Exception:                                           # noqa: BLE001
        pass
    R, c, pal = QtGui.QPalette.ColorRole, COLORS, QtGui.QPalette()
    for role, name in ((R.Window, "panel"), (R.Base, "paper"), (R.AlternateBase, "panel"), (R.Button, "paper"),
                       (R.WindowText, "ink"), (R.Text, "ink"), (R.ButtonText, "ink"), (R.Highlight, "select"),
                       (R.HighlightedText, "ink"), (R.ToolTipBase, "navy"), (R.PlaceholderText, "off"),
                       (R.Mid, "line"), (R.Light, "paper"), (R.Dark, "muted")):
        pal.setColor(role, QtGui.QColor(c[name]))
    pal.setColor(R.ToolTipText, QtGui.QColor("white"))
    pal.setColor(QtGui.QPalette.ColorGroup.Disabled, R.Text, QtGui.QColor(c["off"]))
    pal.setColor(QtGui.QPalette.ColorGroup.Disabled, R.ButtonText, QtGui.QColor(c["off"]))
    app.setPalette(pal)
