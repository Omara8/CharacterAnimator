"""Asks what to do with joints that were moved but not saved."""

from enum import Enum

from PySide6.QtWidgets import QWidget

from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import words_label
from characteranimator.window.material.dialogs import Dialog
from characteranimator.window.material.scheme import Type
from characteranimator.window.widgets import button

WIDTH = 420


class Leaving(Enum):
    SAVE = "Save"
    DISCARD = "Don’t save"
    STAY = "Cancel"


def ask_before_leaving(parent: QWidget) -> Leaving:
    dialog = _LeavingDialog(parent)
    dialog.exec()
    dialog.deleteLater()
    return dialog.answer


class _LeavingDialog(Dialog):
    def __init__(self, parent: QWidget):
        super().__init__("Joints not saved", parent)
        self.set_sheet_width(WIDTH)
        self.answer = Leaving.STAY
        words = "Save the joints you moved?"
        self.content.addWidget(words_label(words, Type.BODY, scheme.ON_SURFACE_VARIANT))
        for answer in (Leaving.STAY, Leaving.DISCARD, Leaving.SAVE):
            look = Look.FILLED if answer is Leaving.SAVE else Look.TEXT
            self.add_action(button(answer.value, lambda answer=answer: self._give(answer), look))

    def _give(self, answer: Leaving) -> None:
        self.answer = answer
        self.accept()
