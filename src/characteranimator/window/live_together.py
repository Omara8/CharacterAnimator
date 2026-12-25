"""A switch: the live character comes on by itself whenever Streamlabs shows it."""

from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.errors import AppError
from characteranimator.service.together import Together
from characteranimator.window.folding import Notice
from characteranimator.window.material.switch import Switch
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import column, error_words, text

NOTE = (
    "Then there is nothing to start: opening Streamlabs brings the character on, closing it takes "
    "the character off, and the eye of its source does the same. It also works after Windows "
    "starts again. For Streamlabs Desktop only."
)


class TogetherSwitch(QWidget):
    def __init__(self, together: Together):
        super().__init__()
        self._together = together
        self._switch = Switch("Come on together with Streamlabs")
        self._switch.clicked.connect(self._change)
        self._problem = Notice(Tone.BAD, gap=8)
        self.setLayout(column(self._switch, text(NOTE, "muted", wrap=True), self._problem, gap=4))

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._switch.setChecked(self._together.is_on())

    def _change(self, on: bool) -> None:
        self._problem.leave()
        try:
            if on:
                self._together.turn_on()
            else:
                self._together.turn_off()
        except AppError as error:
            self._problem.say(error_words(error), Tone.BAD)
        self._switch.setChecked(self._together.is_on())
