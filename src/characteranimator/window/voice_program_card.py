"""Settings: what is shown while the app looks for the voice engine, or when it cannot be used."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.empty_state import EmptyState
from characteranimator.window.talking_logo import TalkingLogo
from characteranimator.window.widgets import button, column, row, text

SIGN = 40
PURPOSE = (
    "The voice engine makes the voice when a video has a script but no recording. It is in your "
    "folder for AI models, starts by itself and can be downloaded under Models. Your own "
    "recordings work without it."
)


class VoiceProgramCard(QWidget):
    def __init__(self, look_again: Callable[[], object]):
        super().__init__()
        self._looking = QWidget()
        self._looking.setLayout(
            row(
                TalkingLogo(SIGN),
                text("Looking for the voice engine…", "muted"),
                None,
                gap=16,
            )
        )
        self._retry = button("Try again", look_again, Look.FILLED, Drawing.AGAIN)
        self._problem = EmptyState(Drawing.PULSE, "", "", self._retry)
        self._problem.hide()
        layout = column(self._looking, self._problem)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setLayout(column(Card(layout)))

    def show_looking(self) -> None:
        self._problem.hide()
        self._looking.show()

    def show_problem(self, title: str, words: str) -> None:
        """What is wrong and what to do about it, after what the program is for."""
        self._problem.set_words(title, f"{PURPOSE}\n\n{words}")
        self._looking.hide()
        self._problem.show()
