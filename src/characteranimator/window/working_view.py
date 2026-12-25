"""Shown while the app works on something that takes a few seconds."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget

from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import words_label
from characteranimator.window.material.scheme import Type
from characteranimator.window.talking_logo import TalkingLogo
from characteranimator.window.widgets import button, column

SIGN = 96


class WorkingView(QWidget):
    cancelled = Signal()

    def __init__(self):
        super().__init__()
        self._sign = TalkingLogo(SIGN)
        self._words = words_label("", Type.TITLE_MEDIUM, wrap=True)
        self._words.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._cancel = button("Cancel", self.cancelled.emit, Look.TEXT)
        layout = column(None, self._sign, self._words, self._cancel, None, gap=20)
        for part in (self._sign, self._cancel):
            layout.setAlignment(part, Qt.AlignmentFlag.AlignHCenter)
        self.setLayout(layout)

    def show_work(self, words: str, can_cancel: bool) -> None:
        self._words.setText(words)
        self._sign.setAccessibleName(words)
        self._cancel.setVisible(can_cancel)
