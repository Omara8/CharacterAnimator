"""What the programs say while they work: closed until someone wants to read it."""

from PySide6.QtWidgets import QVBoxLayout, QWidget

from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.fields import TextArea
from characteranimator.window.material.motion import Motion, Speed
from characteranimator.window.widgets import button, row

HEIGHT = 240
MOST_LINES = 500


class DetailsPart(QWidget):
    def __init__(self):
        super().__init__()
        self._is_open = False
        self._toggle = button("Show details", self._switch, Look.TEXT, Drawing.DOWN)
        self._words = TextArea(code=True)
        self._words.setAccessibleName("Details")
        self._words.setPlaceholderText("Nothing has been said yet")
        self._words.setReadOnly(True)
        self._words.setMaximumBlockCount(MOST_LINES)
        self._height = Motion(self, self._show_height, Speed.MEDIUM)
        self._show_height(0)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(row(self._toggle, None))
        layout.addWidget(self._words)

    @property
    def is_open(self) -> bool:
        return self._is_open

    @property
    def words(self) -> str:
        return self._words.toPlainText()

    def add(self, words: str) -> None:
        self._words.appendPlainText(words)

    def clear(self) -> None:
        self._words.clear()

    def unfold(self) -> None:
        if not self._is_open:
            self._switch()

    def fold(self) -> None:
        if self._is_open:
            self._switch()

    def _switch(self) -> None:
        self._is_open = not self._is_open
        self._toggle.setText("Hide details" if self._is_open else "Show details")
        self._height.glide_to(HEIGHT if self._is_open else 0)

    def _show_height(self, height: float) -> None:
        self._words.setFixedHeight(round(height))
        self._words.setVisible(height > 0)
