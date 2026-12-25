"""Colours in the script: its tags, and the heard words that may be wrong."""

from collections.abc import Iterable

from PySide6.QtGui import (
    QColor,
    QFont,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit

from characteranimator.performance.tags import Tag, direction_tags, usable_tags
from characteranimator.script import TAG
from characteranimator.transcribing.heard_text import UnsureWord
from characteranimator.window.material import scheme


class UnsureMarks:
    """Underlines the words the listener was unsure of, until each one is corrected."""

    def __init__(self, editor: QPlainTextEdit):
        self._editor = editor
        self._marks: list[tuple[str, QTextCursor]] = []

    @property
    def words(self) -> list[str]:
        return [word for word, _ in self._marks]

    def show_words(self, unsure: list[UnsureWord]) -> None:
        self._marks = []
        for word in unsure:
            place = QTextCursor(self._editor.document())
            place.setPosition(word.position)
            place.setPosition(word.position + len(word.text), QTextCursor.MoveMode.KeepAnchor)
            self._marks.append((word.text, place))
        self._draw()

    def drop_corrected(self) -> None:
        self._marks = [(word, place) for word, place in self._marks if place.selectedText() == word]
        self._draw()

    def _draw(self) -> None:
        look = QTextCharFormat()
        look.setForeground(QColor(scheme.ON_WARNING_CONTAINER))
        look.setFontUnderline(True)
        selections = []
        for _, place in self._marks:
            selection = QTextEdit.ExtraSelection()
            selection.cursor, selection.format = place, look
            selections.append(selection)
        self._editor.setExtraSelections(selections)


class TagColours(QSyntaxHighlighter):
    """Tags stand out from the spoken words; those that do nothing look wrong."""

    def __init__(self, document: QTextDocument):
        super().__init__(document)
        self._usual = {tag.name.lower() for tag in (*direction_tags(), *usable_tags())}
        self._known = self._usual

    def know_more(self, tags: Iterable[Tag]) -> None:
        """Cameras, and the animations in the file of the video's character, are tags too."""
        known = self._usual.union(tag.name.lower() for tag in tags)
        if known != self._known:
            self._known = known
            self.rehighlight()

    def highlightBlock(self, line: str) -> None:
        for match in TAG.finditer(line):
            known = match.group(1).strip().lower() in self._known
            look = QTextCharFormat()
            look.setForeground(QColor(scheme.PRIMARY if known else scheme.ERROR))
            look.setFontWeight(QFont.Weight.Bold)
            self.setFormat(match.start(), len(match.group()), look)
