"""Tells which keys show all hotkeys, and leads to the page where they are set."""

from PySide6.QtCore import Signal

from characteranimator.app.hotkey_settings import HotkeySettings
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.widgets import button, column, row, sign, text

OFF = "Steer Live while another program is in front. They are off now."
NO_KEYS = "They work while another program is in front."


class LiveHotkeys(Card):
    page_wanted = Signal()

    def __init__(self):
        self._words = text("", "faint", wrap=True)
        line = row(sign(Drawing.KEYBOARD), gap=16)
        line.addLayout(column(text("Hotkeys", "name"), self._words, gap=2), 1)
        line.addWidget(button("Open", self._ask_for_page, Look.TEXT))
        super().__init__(line)

    def show_settings(self, hotkeys: HotkeySettings) -> None:
        keys = hotkeys.reminder.keys
        if not hotkeys.on:
            self._words.setText(OFF)
        elif keys:
            self._words.setText(f"Press {keys} anywhere to see them all.")
        else:
            self._words.setText(NO_KEYS)

    def _ask_for_page(self) -> None:
        self.page_wanted.emit()
