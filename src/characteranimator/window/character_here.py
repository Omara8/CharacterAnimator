"""Asks for a new character in front of the page that needs one."""

from collections.abc import Callable

from PySide6.QtWidgets import QWidget

from characteranimator.app.characters import Character, CharacterLibrary
from characteranimator.window.add_here import AddHere
from characteranimator.window.background import Background
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.dialogs import Dialog
from characteranimator.window.widgets import button

SHEET_WIDTH = 520


class NewCharacterDialog(Dialog):
    def __init__(self, parent: QWidget, characters: CharacterLibrary, background: Background):
        super().__init__("Add a character", parent)
        self.set_sheet_width(SHEET_WIDTH)
        self.character: Character | None = None
        self.wants_puppet = False
        self.add = AddHere(characters, background)
        self.add.added.connect(self._take)
        self.add.puppet_wanted.connect(self._ask_puppet)
        self.content.addWidget(self.add)
        self.add_action(button("Cancel", self.reject, Look.TEXT))

    def _take(self, character: Character) -> None:
        self.character = character
        self.accept()

    def _ask_puppet(self) -> None:
        self.wants_puppet = True
        self.reject()


def ask_new_character(
    parent: QWidget,
    characters: CharacterLibrary,
    background: Background,
    make_puppet: Callable[[], object],
) -> Character | None:
    """None when cancelled. `make_puppet` is called instead when the user prefers a 2D one."""
    dialog = NewCharacterDialog(parent, characters, background)
    dialog.exec()
    dialog.deleteLater()
    if dialog.wants_puppet:
        make_puppet()
    return dialog.character
