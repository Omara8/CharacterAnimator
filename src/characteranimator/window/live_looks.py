"""Who is live, and what is behind them."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from characteranimator.app.characters import Character
from characteranimator.service.client import LiveState
from characteranimator.window.material.dropdown import Dropdown
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.widgets import column, row

CLEAR, GREEN, BLUE = "clear", "green", "blue"
LIFT = 4  # puts the buttons level with the box beside them, below its label


class LiveLooks(QWidget):
    character_wanted = Signal(str)
    ground_wanted = Signal(str)

    def __init__(self):
        super().__init__()
        self._who = Dropdown("Character")
        self._who.activated.connect(lambda _line: self.character_wanted.emit(self.character))
        self._ground = CLEAR
        self._grounds = Segmented(
            {CLEAR: "Transparent", GREEN: "Green screen", BLUE: "Blue screen"}
        )
        self._grounds.choose(CLEAR)
        self._grounds.picked.connect(self._pick_ground)
        self._grounds.setAccessibleName("Background")
        layout = row(self._who, gap=12)
        layout.setStretch(0, 1)
        layout.addLayout(column(None, self._grounds, gap=0))
        layout.itemAt(1).layout().setContentsMargins(0, 0, 0, LIFT)
        self.setLayout(layout)

    @property
    def character(self) -> str | None:
        return self._who.currentData()

    @property
    def ground(self) -> str:
        return self._ground

    def offer(self, characters: list[Character], usual: str | None) -> None:
        """What was chosen here stays chosen; `usual` is only for the first time."""
        chosen = self.character or usual
        self._who.clear()
        for character in characters:
            self._who.addItem(character.name, character.id)
        self._who.setCurrentIndex(max(0, self._who.findData(chosen)))

    def show_state(self, state: LiveState) -> None:
        if state.character is not None:
            self._who.setCurrentIndex(self._who.findData(state.character))
        self._ground = state.ground
        self._grounds.choose(state.ground)

    def _pick_ground(self, name: str) -> None:
        self._ground = name
        self.ground_wanted.emit(name)
