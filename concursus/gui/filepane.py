"""The model file as text: a read-only pane that marks the lines of the selected node and shows the command
line twin of an edit, and the full raw editor with line numbers and YAML colours."""
from __future__ import annotations

import re

from PySide6 import QtCore, QtGui, QtWidgets

from . import style
from .document import dotted
from .runner import quote

_MISSING = object()
_KEY = re.compile(r"(?:^|[{,])\s*(?:- +)*([^\s#:'\"{}\[\],&*!|>%@-][^#:{}\[\],]*?)\s*:(?=\s|$)")
_NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?(?![\w.])")
_STRING = re.compile(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^']|'')*'")


def cli_twin(path, value, model_file="model.yaml"):
    """The command that makes the same change for one run, e.g. ``concursus run model.yaml --set mesh.h=0.002``.
    A path that is not one plain value, or that ``--set`` cannot reach, gives ``concursus check model.yaml``."""
    path, file = tuple(path), quote(str(model_file))
    plain = isinstance(value, (str, int, float)) and "\n" not in str(value)
    if not plain or len(path) < 2 or any(c in str(k) for k in path for c in ".="):
        return f"concursus check {file}"
    key = str(path[1]) if len(path) == 2 and path[0] == "parameters" else ".".join(str(k) for k in path)
    text = repr(value) if isinstance(value, float) else str(value)
    text = ("true" if value else "false") if isinstance(value, bool) else text
    return f"concursus run {file} --set {quote(f'{key}={text}')}"


class YamlColours(QtGui.QSyntaxHighlighter):
    """Keys, numbers, quoted text and comments of a YAML file in the colours of the window."""

    def __init__(self, document):
        super().__init__(document)

        def fmt(colour, italic=False):
            f = QtGui.QTextCharFormat()
            f.setForeground(QtGui.QColor(style.COLORS[colour]))
            f.setFontItalic(italic)
            return f

        self.key, self.number, self.string = fmt("navy_soft"), fmt("orange_dark"), fmt("ok")
        self.comment = fmt("muted", True)

    def highlightBlock(self, text):
        end, quote = len(text), ""
        for i, c in enumerate(text):                            # a # starts a comment unless it is inside quotes
            if quote:
                quote = "" if c == quote else quote
            elif c in "\"'":
                quote = c
            elif c == "#" and (i == 0 or text[i - 1].isspace()):
                end = i
                break
        for rule, f in ((_NUMBER, self.number), (_KEY, self.key), (_STRING, self.string)):
            for m in rule.finditer(text, 0, end):
                g = 1 if rule is _KEY else 0
                self.setFormat(m.start(g), m.end(g) - m.start(g), f)
        if end < len(text):
            self.setFormat(end, len(text) - end, self.comment)


class _Gutter(QtWidgets.QWidget):
    def __init__(self, edit):
        super().__init__(edit)
        self.edit = edit

    def sizeHint(self):
        return QtCore.QSize(self.edit.gutter_width(), 0)

    def paintEvent(self, event):
        self.edit.paint_gutter(event)


class CodeEdit(QtWidgets.QPlainTextEdit):
    """Monospace text with line numbers, a soft background on a run of lines and a mark on a faulty line."""

    def __init__(self, parent=None, read_only=False):
        super().__init__(parent)
        self.soft, self.fault = None, None       # (first, last) lines with a background; the line with an error
        self.setFont(style.mono_font())
        self.setReadOnly(read_only)
        self.setLineWrapMode(QtWidgets.QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabStopDistance(2 * self.fontMetrics().horizontalAdvance(" "))
        self.gutter = _Gutter(self)
        self.blockCountChanged.connect(self._fit)
        self.updateRequest.connect(self._scrolled)
        self._fit()

    def text(self):
        """The text as it is, line breaks as plain newlines."""
        return self.document().toRawText().replace("\u2029", "\n").replace("\u2028", "\n")

    # ---- line numbers
    def gutter_width(self):
        return 14 + self.fontMetrics().horizontalAdvance("9") * max(2, len(str(self.blockCount())))

    def _fit(self, *_):
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)

    def _scrolled(self, rect, dy):
        if dy:
            self.gutter.scroll(0, dy)
        else:
            self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        r = self.contentsRect()
        self.gutter.setGeometry(r.left(), r.top(), self.gutter_width(), r.height())

    def paint_gutter(self, event):
        p = QtGui.QPainter(self.gutter)
        p.fillRect(event.rect(), QtGui.QColor(style.COLORS["panel"]))
        p.setFont(self.font())
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        height, width = self.fontMetrics().height(), self.gutter.width()
        while block.isValid() and top <= event.rect().bottom():
            n, bottom = block.blockNumber(), top + self.blockBoundingRect(block).height()
            if block.isVisible() and bottom >= event.rect().top():
                bad = n == self.fault
                if bad:
                    p.fillRect(QtCore.QRectF(0, top, 3, bottom - top), QtGui.QColor(style.COLORS["error"]))
                p.setPen(QtGui.QColor(style.COLORS["error" if bad else "muted"]))
                p.drawText(QtCore.QRectF(0, top, width - 6, height), QtCore.Qt.AlignmentFlag.AlignRight, str(n + 1))
            block, top = block.next(), bottom
        p.end()

    # ---- marks
    def decorate(self, soft=_MISSING, fault=_MISSING):
        """Give lines ``soft = (first, last)`` a soft background and line ``fault`` a wavy red underline."""
        self.soft = self.soft if soft is _MISSING else soft
        self.fault = self.fault if fault is _MISSING else fault
        marks = []
        for n in range(self.soft[0], self.soft[1] + 1) if self.soft else ():
            block = self.document().findBlockByNumber(n)
            if block.isValid():
                sel = QtWidgets.QTextEdit.ExtraSelection()
                sel.format.setBackground(QtGui.QColor(style.COLORS["select"]))
                sel.format.setProperty(QtGui.QTextFormat.Property.FullWidthSelection, True)
                sel.cursor = QtGui.QTextCursor(block)
                marks.append(sel)
        block = self.document().findBlockByNumber(self.fault) if self.fault is not None else None
        if block is not None and block.isValid():
            sel = QtWidgets.QTextEdit.ExtraSelection()
            sel.format.setUnderlineStyle(QtGui.QTextCharFormat.UnderlineStyle.WaveUnderline)
            sel.format.setUnderlineColor(QtGui.QColor(style.COLORS["error"]))
            sel.cursor = QtGui.QTextCursor(block)
            sel.cursor.movePosition(QtGui.QTextCursor.MoveOperation.EndOfBlock, QtGui.QTextCursor.MoveMode.KeepAnchor)
            marks.append(sel)
        self.setExtraSelections(marks)
        self.gutter.update()

    def show_line(self, n):
        """Scroll so that line n is in view, with a little room above it."""
        bar = self.verticalScrollBar()
        rows = max(1, self.viewport().height() // max(1, self.fontMetrics().lineSpacing()))
        if not bar.value() <= n < bar.value() + rows - 1:
            bar.setValue(max(0, n - 2))

    def replace_text(self, new):
        """Put new text in place by changing only the part that differs, so the cursor and the view stay put."""
        old = self.text()
        if new == old:
            return
        if max(map(ord, old + new), default=0) > 0xFFFF:        # positions would not line up: replace it all
            bar, pos = self.verticalScrollBar().value(), self.textCursor().position()
            self.setPlainText(new)
            cur = self.textCursor()
            cur.setPosition(min(pos, len(new)))
            self.setTextCursor(cur)
            self.verticalScrollBar().setValue(bar)
            return
        i, most = 0, min(len(old), len(new))
        while i < most and old[i] == new[i]:
            i += 1
        j = 0
        while j < most - i and old[-1 - j] == new[-1 - j]:
            j += 1
        cur = QtGui.QTextCursor(self.document())
        cur.setPosition(i)
        cur.setPosition(len(old) - j, QtGui.QTextCursor.MoveMode.KeepAnchor)
        cur.insertText(new[i:len(new) - j])

    # ---- typing
    def keyPressEvent(self, event):
        if not self.isReadOnly() and event.key() == QtCore.Qt.Key.Key_Tab and not self.textCursor().hasSelection():
            return self.insertPlainText("  ")                   # YAML does not take tab characters
        if not self.isReadOnly() and event.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
            line = self.textCursor().block().text()
            return self.insertPlainText("\n" + line[:len(line) - len(line.lstrip(" "))])
        super().keyPressEvent(event)


class FilePane(QtWidgets.QWidget):
    """The whole file, read only, with the lines of the selected node marked and scrolled into view. Above it
    the path of that node in the file, below it the command line twin of the last change, ready to copy."""

    def __init__(self, document, parent=None):
        super().__init__(parent)
        self.document, self._path = document, None
        self.caption = QtWidgets.QLabel()
        self.caption.setProperty("role", "hint")
        self.caption.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.view = CodeEdit(read_only=True)
        self.colours = YamlColours(self.view.document())
        self.twin = QtWidgets.QLineEdit(readOnly=True)
        self.twin.setFont(style.mono_font())
        self.twin.setToolTip("The same change from the command line, for one run")
        self.copy = QtWidgets.QPushButton("Copy")
        self.copy.setProperty("role", "quiet")
        self.copy.setToolTip("Copy the command")
        self.copy.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(self.twin.text()))
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.twin, 1)
        row.addWidget(self.copy)
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        box.addWidget(self.caption)
        box.addWidget(self.view, 1)
        box.addLayout(row)
        document.changed.connect(self.refresh)
        document.selected.connect(lambda _path: self.show_path(None))
        self.refresh()

    def show_path(self, path=None):
        """Mark the lines of any key of the file, for instance the setting a form field has the focus on.
        None goes back to following the selected node."""
        self._path = None if path is None else tuple(path)
        self.refresh(scroll=True)

    def command(self):
        """The command line twin that is shown."""
        return self.twin.text()

    def refresh(self, scroll=False):
        doc = self.document
        if self.view.text() != doc.text:
            self.view.replace_text(doc.text)
            scroll = True
        path = doc.selection if self._path is None else self._path
        edit = doc.last_edit if doc.last_edit and doc.last_edit[:len(path)] == path else None
        span = doc.span(path) or (doc.span(edit) if edit else None)
        self.view.decorate(soft=span)
        if span and scroll:
            self.view.show_line(span[0])
        lines = "not in the file yet" if not span else f"line {span[0] + 1}" if span[0] == span[1] else \
            f"lines {span[0] + 1} to {span[1] + 1}"
        self.caption.setText("The file text cannot be read as it stands" if doc.spec is None else
                             "The whole model file" if not path else f"{dotted(path)}   {lines}")
        target = edit or path
        self.twin.setText(cli_twin(target, doc.get(target), doc.path or "model.yaml"))
        self.twin.setCursorPosition(0)


class TextEditor(QtWidgets.QWidget):
    """The raw editor of the model file. What is typed goes to the document after a short pause, and changes
    made elsewhere come in without moving the cursor."""

    def __init__(self, document, parent=None):
        super().__init__(parent)
        self.document, self._pulling = document, False
        self.edit = CodeEdit()
        self.colours = YamlColours(self.edit.document())
        self.fault = QtWidgets.QLabel()
        self.fault.setProperty("role", "problem")
        self.fault.setWordWrap(True)
        self.fault.hide()
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        box.addWidget(self.edit, 1)
        box.addWidget(self.fault)
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self.flush)
        self.edit.textChanged.connect(self._typed)
        self.edit.installEventFilter(self)
        document.changed.connect(self._pull)
        document.problems_changed.connect(self._mark)
        document.selected.connect(lambda _path: self._mark())
        self._pull()

    def _typed(self):
        if not self._pulling:
            self._timer.start()

    def flush(self):
        """Hand what was typed to the document now, for instance before saving or running."""
        self._timer.stop()
        text = self.edit.text()
        if text != self.document.text:
            self.document.set_text(text)

    def eventFilter(self, obj, event):
        if obj is self.edit and event.type() == QtCore.QEvent.Type.FocusOut and self._timer.isActive():
            self.flush()
        return super().eventFilter(obj, event)

    def _pull(self):
        """Take in a change of the document. Our own edits come back here too and are already in place."""
        if self.edit.text() != self.document.text:
            self._timer.stop()                                  # the document is the truth
            self._pulling = True
            try:
                self.edit.replace_text(self.document.text)
            finally:
                self._pulling = False
        self._mark()

    def _mark(self):
        bad = next((p for p in self.document.problems if p.line is not None), None)
        same = self.edit.text() == self.document.text
        self.edit.decorate(soft=self.document.span(self.document.selection) if same else None,
                           fault=bad.line if bad and same else None)
        self.fault.setText(bad.message if bad else "")
        self.fault.setVisible(bad is not None)

    def goto(self, path):
        """Scroll to the lines of a key of the file."""
        span = self.document.span(path)
        if span:
            self.edit.show_line(span[0])
