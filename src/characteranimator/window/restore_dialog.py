"""A list of what was deleted, with a button to put each one back."""

from collections.abc import Callable
from datetime import date, datetime

from PySide6.QtWidgets import QVBoxLayout, QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.trash import Deleted
from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.chips import Banner
from characteranimator.window.material.dialogs import Dialog
from characteranimator.window.material.empty_state import EmptyState
from characteranimator.window.material.scheme import Type
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.short_text import ShortText
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, empty, error_words, row

WIDTH, HEIGHT = 560, 440


class RestoreDialog(Dialog):
    def __init__(
        self,
        title: str,
        read: Callable[[], list[Deleted]],
        restore: Callable[[str], str],
        parent: QWidget,
    ):
        """`restore` takes an item's id and gives the name it came back with."""
        super().__init__(title, parent)
        self._read = read
        self._restore = restore
        self._message = Banner("", Tone.GOOD)
        self._message.hide()
        self._items = QVBoxLayout()
        self._items.setSpacing(12)
        entries = QVBoxLayout()
        entries.addLayout(self._items)
        entries.addStretch(1)
        self.content.addWidget(self._message)
        self.content.addWidget(ScrollArea(entries), 1)
        self.add_action(button("Close", self.accept, Look.TEXT))
        self.set_sheet_size(WIDTH, HEIGHT)
        self._refresh()

    def _refresh(self) -> None:
        empty(self._items)
        deleted = self._read()
        if not deleted:
            self._items.addWidget(
                EmptyState(Drawing.TRASH, "Nothing here", "What you delete can be put back here.")
            )
        for item in deleted:
            self._items.addWidget(self._line(item))

    def _line(self, item: Deleted) -> QWidget:
        name = ShortText(item.name, Type.BODY_LARGE)
        when = ShortText(when_words(item.when), Type.BODY, scheme.ON_SURFACE_VARIANT)
        restore = button("Restore", lambda: self._put_back(item), Look.OUTLINED, Drawing.UNDO)
        layout = row(gap=16)
        layout.addLayout(column(None, name, when, None, gap=2), 1)
        layout.addWidget(restore)
        line = QWidget()
        line.setLayout(layout)
        return line

    def _put_back(self, item: Deleted) -> None:
        try:
            name = self._restore(item.id)
        except AppError as error:
            self._say(error_words(error), Tone.BAD)
        else:
            renamed = "" if name == item.name else f" as {name}"
            self._say(f"{item.name} is back{renamed}", Tone.GOOD)
        self._refresh()

    def _say(self, words: str, tone: Tone) -> None:
        self._message.show_words(words, tone)
        self._message.show()


def when_words(when: datetime) -> str:
    if when.date() == date.today():
        return f"Deleted today, {when:%H:%M}"
    return f"Deleted {when.day} {when:%b %Y}"
