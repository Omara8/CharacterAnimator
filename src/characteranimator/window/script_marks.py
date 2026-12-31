"""Colours in the script: its tags, and the heard words that may be wrong."""

import re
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

from characteranimator.app.shared_script import COLON, TAGS_BEFORE, is_cue
from characteranimator.performance.tags import Tag, direction_tags, usable_tags
from characteranimator.script import TAG
from characteranimator.transcribing.heard_text import UnsureWord
from characteranimator.window.material import scheme

FIRST_HUE = 0.42
GOLDEN_PART = 0.381966  # of the circle of colours, from one speaker to the next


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
            colour = QColor(scheme.PRIMARY if known else scheme.ERROR)
            self._paint(match.start(), match.end(), colour)

    def _paint(self, start: int, end: int, colour: QColor) -> None:
        look = QTextCharFormat()
        look.setForeground(colour)
        look.setFontWeight(QFont.Weight.Bold)
        self.setFormat(start, end - start, look)


class ConversationColours(TagColours):
    """Each speaker has a colour of their own, and so have the cues."""

    def __init__(self, document: QTextDocument):
        super().__init__(document)
        self._names: list[str] = []
        self._name: re.Pattern | None = None

    def know_speakers(self, names: list[str]) -> None:
        if names == self._names:
            return
        self._names = names
        longest_first = sorted(names, key=len, reverse=True)
        any_name = "|".join(map(re.escape, longest_first))
        self._name = re.compile(rf"{TAGS_BEFORE}({any_name})(?={COLON})", re.IGNORECASE)
        self.rehighlight()

    def highlightBlock(self, line: str) -> None:
        super().highlightBlock(line)
        for match in TAG.finditer(line):
            if is_cue(match.group(1)):
                self._paint(match.start(), match.end(), QColor(scheme.ON_WARNING_CONTAINER))
        speaker = self._name.match(line) if self._names else None
        if speaker:
            names = [name.casefold() for name in self._names]
            colour = speaker_colour(names.index(speaker[1].casefold()))
            self._paint(speaker.start(1), speaker.end(1), colour)


def speaker_colour(place: int) -> QColor:
    """Neighbours differ clearly, however many there are."""
    return QColor.fromHslF((FIRST_HUE + place * GOLDEN_PART) % 1, 0.6, 0.75)
