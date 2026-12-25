"""What every part of the Settings screen shares: saving, cards, lines and drop-down lists."""

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QPoint, QTimer, Signal
from PySide6.QtWidgets import QLayout, QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.window.material.card import Card
from characteranimator.window.material.dropdown import Dropdown
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.widgets import column, error_words, row, text

WIDEST = 840
SETTLING = 50  # milliseconds until cards inside cards have their new sizes


class SettingsSaver(QObject):
    """Saves at once. Afterwards every control shows what is really in the file."""

    refused = Signal(str)
    settled = Signal()  # after every try, so that a refused control goes back

    def __init__(self, settings: SettingsStore):
        super().__init__()
        self._settings = settings

    def change(self, key: str, value: Any) -> None:
        self.run(lambda: self._settings.change(key, value))

    def run(self, change: Callable[[], object]) -> None:
        words = ""
        try:
            change()
        except AppError as error:
            words = error_words(error)
        self.refused.emit(words)
        self.settled.emit()


class ValueList(Dropdown):
    """A drop-down list of values, each with its own words."""

    picked = Signal(object)

    def __init__(self, options: dict[Any, str], label: str = ""):
        super().__init__(label)
        self.offer(options)
        self.activated.connect(lambda _line: self.picked.emit(self.currentData()))

    def offer(self, options: dict[Any, str]) -> None:
        self.clear()
        for value, words in options.items():
            self.addItem(words, value)

    def choose(self, value: Any, words: str) -> None:
        """Show a value as chosen. One that is not in the list is added, as `words`."""
        if self.findData(value) < 0:
            self.addItem(words, value)
        self.setCurrentIndex(self.findData(value))


def card(title: str, note: str, *parts: QWidget | QLayout) -> Card:
    """A titled surface with a short explanation and, below them, the controls."""
    words = column(text(title, "heading"), gap=4)
    if note:
        words.addWidget(text(note, "muted", wrap=True))
    layout = column(gap=16)
    layout.addLayout(words)
    for part in parts:
        if isinstance(part, QLayout):
            layout.addLayout(part)
        else:
            layout.addWidget(part)
    return Card(layout)


def setting_line(title: str, note: str, *controls: QWidget) -> QWidget:
    """One setting: its words at the left and its controls at the right."""
    words = column(None, text(title, "name"), gap=2)
    if note:
        words.addWidget(text(note, "muted", wrap=True))
    words.addStretch(1)
    for control in controls:
        if not control.accessibleName():
            control.setAccessibleName(title)
    line = row(gap=16)
    line.addLayout(words, 1)
    for control in controls:
        line.addWidget(control)
    result = QWidget()
    result.setLayout(line)
    return result


def at_most_wide(content: QWidget) -> QLayout:
    """Keeps something at the left and at a width that is comfortable to read."""
    content.setMaximumWidth(WIDEST)
    line = row(gap=0)
    line.addWidget(content, 1)
    line.addStretch(0)
    return line


def scroll_into_view(part: QWidget) -> None:
    """Glides the page around `part` down until its lower edge shows, once it has its size."""

    def scroll() -> None:
        area = part.parentWidget()
        while area and not isinstance(area, ScrollArea):
            area = area.parentWidget()
        if area:
            bottom = part.mapTo(area.viewport(), QPoint(0, part.height())).y()
            hidden = bottom - area.viewport().height()
            if hidden > 0:
                area.verticalScrollBar().glide_by(hidden)

    QTimer.singleShot(SETTLING, part, scroll)


def fill_page(page: QWidget, *cards: QWidget) -> None:
    """Puts cards under each other on a page that scrolls."""
    inside = QWidget()
    inside.setLayout(column(*cards, None, gap=12))
    outer = column(ScrollArea(at_most_wide(inside)))
    page.setLayout(outer)
