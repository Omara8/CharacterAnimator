"""The parts a 2D puppet is made of, and which of them are there."""

from collections.abc import Iterable

from PySide6.QtWidgets import QWidget

from characteranimator.app.puppet_parts import Need, Part, needs_of
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import column, row, text


class PartsNeeded(QWidget):
    def __init__(self):
        super().__init__()
        self._needs = needs_of([])
        self._chips = [StatusChip(*_state(need)) for need in self._needs]
        layout = column(gap=12)
        for need, chip in zip(self._needs, self._chips, strict=True):
            line = column(gap=0)
            line.addLayout(row(text(need.title, "name"), None, chip))
            line.addWidget(text(need.note, "muted", wrap=True))
            layout.addLayout(line)
        self.setLayout(layout)

    def show_parts(self, parts: Iterable[Part]) -> None:
        """Mark the parts that are there."""
        needs = needs_of(parts)
        for old, new, chip in zip(self._needs, needs, self._chips, strict=True):
            if new != old:
                chip.show_words(*_state(new))
        self._needs = needs


def _state(need: Need) -> tuple[str, Tone]:
    if need.met:
        return "There", Tone.GOOD
    return ("Needed", Tone.BAD) if need.required else ("Optional", Tone.QUIET)
