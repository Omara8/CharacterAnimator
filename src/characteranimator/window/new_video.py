"""Asks what a new video is called, and whether one or several characters are in it."""

from dataclasses import dataclass

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPaintEvent
from PySide6.QtWidgets import QDialog, QWidget

from characteranimator.window.choice_cards import ChoiceCard, ChoiceCards
from characteranimator.window.figure import body, fill
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.dialogs import Dialog
from characteranimator.window.material.fields import TextField
from characteranimator.window.material.painting import rounded, smooth_painter
from characteranimator.window.material.scheme import Corner
from characteranimator.window.widgets import button

SHEET_WIDTH = 720
CARD_NARROWEST, CARD_WIDEST = 220, 360
PICTURE_HEIGHT = 120
PERSON_SHARE = 0.86  # of the picture's height
APART = 0.42  # from one person to the next, as a share of the picture's height
ONE, SEVERAL = "one", "several"


@dataclass(frozen=True)
class NewVideo:
    name: str
    has_layers: bool  # one for each of several characters


class NewVideoDialog(Dialog):
    def __init__(self, parent: QWidget):
        super().__init__("New video", parent)
        self.set_sheet_width(SHEET_WIDTH)
        self._field = TextField("Name")
        self._kinds = ChoiceCards(CARD_NARROWEST, CARD_WIDEST)
        self._kinds.offer(
            {
                ONE: ChoiceCard(
                    PeoplePicture((scheme.PRIMARY,)),
                    "One character",
                    "A finished video, with a background, in a corner of another video, on green "
                    "or see-through.",
                ),
                SEVERAL: ChoiceCard(
                    PeoplePicture((scheme.PRIMARY, scheme.ON_WARNING_CONTAINER)),
                    "Several characters",
                    "One see-through layer for each character, filmed one after the other, to cut "
                    "together in DaVinci Resolve or Adobe.",
                ),
            }
        )
        self._kinds.picked.connect(self._pick)
        self._pick(ONE)
        self.content.addWidget(self._field)
        self.content.addWidget(self._kinds)
        self.add_action(button("Cancel", self.reject, Look.TEXT))
        self._create = button("Create", self.accept, Look.FILLED)
        self._create.setDefault(True)
        self._create.setEnabled(False)
        self.add_action(self._create)
        self._field.line.textChanged.connect(
            lambda words: self._create.setEnabled(bool(words.strip()))
        )
        self._field.line.setFocus()

    @property
    def wanted(self) -> NewVideo:
        return NewVideo(self._field.text().strip(), self._kind == SEVERAL)

    def _pick(self, kind: str) -> None:
        self._kind = kind
        self._kinds.choose(kind)


class PeoplePicture(QWidget):
    """One person in each of the colours, side by side."""

    def __init__(self, colours: tuple[str, ...]):
        super().__init__()
        self._colours = colours
        self.setFixedHeight(PICTURE_HEIGHT)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        area = QRectF(self.rect())
        painter.fillPath(rounded(area, Corner.SMALL), QColor(scheme.SURFACE_CONTAINER_LOWEST))
        height = PERSON_SHARE * area.height()
        for place, colour in enumerate(self._colours):
            person = QRectF(0, 0, height, height)
            person.moveCenter(area.center())
            person.translate((place - (len(self._colours) - 1) / 2) * APART * area.height(), 0)
            fill(painter, body(person), colour)


def ask_new_video(parent: QWidget) -> NewVideo | None:
    """None when cancelled."""
    dialog = NewVideoDialog(parent)
    agreed = dialog.exec() == QDialog.DialogCode.Accepted
    wanted = dialog.wanted
    dialog.deleteLater()
    return wanted if agreed else None
