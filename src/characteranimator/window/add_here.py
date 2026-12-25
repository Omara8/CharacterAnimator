"""Adds a 3D character in the place where one is needed."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QWidget

from characteranimator.app.characters import Character, CharacterLibrary
from characteranimator.window.background import Background
from characteranimator.window.character_adding import MODEL_SUFFIX, model_drop
from characteranimator.window.folding import Notice
from characteranimator.window.guide_dialog import show_character_guide
from characteranimator.window.material.buttons import Look
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, error_words, row

DROP_HEIGHT = 184


class AddHere(QWidget):
    added = Signal(object)  # the Character
    puppet_wanted = Signal()

    def __init__(self, characters: CharacterLibrary, background: Background, puppets: bool = True):
        """`puppets` also offers the way to a 2D puppet."""
        super().__init__()
        self._characters = characters
        self._background = background
        self._drop = model_drop(self._browse)
        self._drop.setMinimumHeight(DROP_HEIGHT)
        self._drop.dropped.connect(self.add)
        self._message = Notice(Tone.BAD, gap=12)
        self._puppet = button("Make a 2D puppet from pictures", self.puppet_wanted.emit, Look.TEXT)
        self._puppet.setVisible(puppets)
        guide = button("How to make a character", lambda: show_character_guide(self), Look.TEXT)
        layout = column(self._drop, self._message, gap=0)
        layout.addSpacing(8)
        layout.addLayout(row(guide, self._puppet, None, gap=8))
        self.setLayout(layout)

    def add(self, file: Path) -> None:
        self._drop.setEnabled(False)
        self._message.say(f"Checking {file.name}…", Tone.ACTIVE)
        self._background.run(lambda: self._characters.add_model(file), self._end, self._fail)

    def _browse(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self, "Choose a 3D character", filter=f"3D characters (*{MODEL_SUFFIX})"
        )
        if chosen:
            self.add(Path(chosen))

    def _end(self, character: Character) -> None:
        self._drop.setEnabled(True)
        self._message.leave()
        self.added.emit(character)

    def _fail(self, error: Exception) -> None:
        self._drop.setEnabled(True)
        self._message.say(error_words(error), Tone.BAD)
