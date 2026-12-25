"""Choices under each other, each with a line that explains it."""

from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QButtonGroup, QWidget

from characteranimator.window.material.radio import WORDS_LEFT, RadioButton
from characteranimator.window.widgets import column, text


@dataclass(frozen=True)
class Choice:
    words: str
    note: str


class RadioLines(QWidget):
    """Exactly one is chosen. A press on the explanation counts as well."""

    picked = Signal(str)

    def __init__(self, choices: dict[str, Choice]):
        super().__init__()
        group = QButtonGroup(self)
        self._buttons: dict[str, RadioButton] = {}
        lines = column(gap=4)
        for value, choice in choices.items():
            button = RadioButton(choice.words)
            button.setAccessibleDescription(choice.note)
            button.clicked.connect(lambda _checked, value=value: self.picked.emit(value))
            group.addButton(button)
            self._buttons[value] = button
            lines.addWidget(_Line(button, choice.note))
        self.setLayout(lines)

    def choose(self, value: str) -> None:
        """Show a value as chosen, without telling anyone."""
        self._buttons[value].setChecked(True)


class _Line(QWidget):
    def __init__(self, button: RadioButton, note: str):
        super().__init__()
        self._button = button
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        explanation = text(note, "muted", wrap=True)
        explanation.setContentsMargins(WORDS_LEFT, 0, 0, 0)
        layout = column(button, explanation, gap=0)
        layout.setContentsMargins(0, 0, 0, 8)
        self.setLayout(layout)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        inside = self.rect().contains(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and inside:
            self._button.click()
