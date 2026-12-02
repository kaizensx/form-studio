"""Syntax colour for the code pane (CodePane.qml): a QSyntaxHighlighter on a TextEdit's document.

    CodeHighlighter { document: edit.textDocument; keyword: Theme.blueprint; string: Theme.clay; param: Theme.datum;
                      comment: Theme.ink4; decorator: Theme.blueprint }

Python as designs are written: keywords and builtins, strings (single, double and triple quoted, which may run over
several lines), numbers, comments, decorators, and the parameters a feature reads (v["key"]), which are coloured as
parameters are everywhere in the window. The colours come from Theme, so light and dark follow it. Colouring never
changes the text: what is shown is what is saved.
"""
from __future__ import annotations

import keyword
import re

from PySide6.QtCore import Property, QObject, Signal
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtQml import QmlElement
from PySide6.QtQuick import QQuickTextDocument

from .qmlfree import free_on_destroy

QML_IMPORT_NAME = "FormNative"
QML_IMPORT_MAJOR_VERSION = 1

KEYWORDS = set(keyword.kwlist) | {"self"}
TOKEN = re.compile(r"""
    (?P<comment>\#[^\n]*)
  | (?P<param>\bv\[\s*(?:"[^"\n]*"|'[^'\n]*')\s*\])
  | (?P<string>[rRbBfF]{0,2}(?:"[^"\\\n]*(?:\\.[^"\\\n]*)*"|'[^'\\\n]*(?:\\.[^'\\\n]*)*'))
  | (?P<decorator>^\s*@[\w.]+)
  | (?P<number>\b\d+(?:\.\d*)?(?:[eE][-+]?\d+)?\b)
  | (?P<word>\b[A-Za-z_]\w*\b)
""", re.X)
TRIPLE = re.compile(r'"""|\'\'\'')


def spans(line: str) -> list[tuple[int, int, str]]:
    """(start, length, kind) of each coloured token of one line (no triple-quoted strings: the highlighter keeps
    their state across lines). kind: comment, param, string, decorator, number, keyword."""
    out = []
    for m in TOKEN.finditer(line):
        k = m.lastgroup
        if k == "word":
            if m.group() in KEYWORDS:
                out.append((m.start(), m.end() - m.start(), "keyword"))
            continue
        out.append((m.start(), m.end() - m.start(), k))
    return out


class _Highlighter(QSyntaxHighlighter):
    def __init__(self, doc, owner):
        super().__init__(doc)
        self.owner = owner

    def _fmt(self, kind: str) -> QTextCharFormat:
        f = QTextCharFormat()
        c = self.owner._colors.get(kind)
        if c is not None and c.isValid():
            f.setForeground(c)
        if kind == "keyword":
            f.setFontWeight(QFont.Weight.DemiBold)
        if kind == "comment":
            f.setFontItalic(True)
        return f

    def highlightBlock(self, text: str) -> None:
        start = 0
        if self.previousBlockState() == 1:                   # inside a triple-quoted string
            m = TRIPLE.search(text)
            end = m.end() if m else len(text)
            self.setFormat(0, end, self._fmt("string"))
            if not m:
                self.setCurrentBlockState(1)
                return
            start = end
        self.setCurrentBlockState(0)
        rest = text[start:]
        m = TRIPLE.search(rest)
        head = rest[:m.start()] if m else rest
        for a, n, k in spans(head):
            self.setFormat(start + a, n, self._fmt(k))
        if m:
            a = start + m.start()
            close = TRIPLE.search(text, a + 3)
            if close:
                self.setFormat(a, close.end() - a, self._fmt("string"))
                tail = text[close.end():]
                for b, n, k in spans(tail):
                    self.setFormat(close.end() + b, n, self._fmt(k))
            else:
                self.setFormat(a, len(text) - a, self._fmt("string"))
                self.setCurrentBlockState(1)


def _color(kind: str, sig):
    """A colour property of the highlighter: setting it colours the document again."""
    def get(self):
        return self._colors.get(kind, QColor())

    def put(self, c):
        self._colors[kind] = QColor(c)
        if self._hl is not None:
            self._hl.rehighlight()
        self.changed.emit()
    return Property(QColor, get, put, notify=sig)


@QmlElement
class CodeHighlighter(QObject):
    """Colours the Python in a TextEdit (set document to its textDocument) with the colours given."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        free_on_destroy(self)                    # QML's instances are let go of (qmlfree.py)
        self._doc = None
        self._hl = None
        self._colors: dict[str, QColor] = {}

    def _get_doc(self):
        return self._doc

    def _set_doc(self, d):
        if d is self._doc:
            return
        self._doc = d
        td = d.textDocument() if isinstance(d, QQuickTextDocument) else None
        self._hl = _Highlighter(td, self) if td is not None else None
        self.changed.emit()

    document = Property(QObject, _get_doc, _set_doc, notify=changed)

    keyword = _color("keyword", changed)
    string = _color("string", changed)
    number = _color("number", changed)
    comment = _color("comment", changed)
    decorator = _color("decorator", changed)
    param = _color("param", changed)
