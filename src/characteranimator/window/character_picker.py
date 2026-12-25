"""Choose a character by its picture."""

from pathlib import Path

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import QWidget

from characteranimator.app.characters import Character
from characteranimator.app.portraits import PORTRAIT_FILE
from characteranimator.window.choice_cards import ChoiceCard, ChoiceCards
from characteranimator.window.figure import bust, fill
from characteranimator.window.folding import Notice
from characteranimator.window.material import scheme
from characteranimator.window.material.painting import rounded, smooth_painter
from characteranimator.window.material.scheme import Corner
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import column

NARROWEST, WIDEST = 124, 148
PICTURE_HEIGHT = 96
SHARPNESS = 2  # kept this many times larger, for screens set to more than 100 %


class CharacterPicker(QWidget):
    """Only pictures that were already drawn are shown; others get a drawing of a person."""

    picked = Signal(str)

    def __init__(self):
        super().__init__()
        self._shown: list[tuple] = []
        self._cards = ChoiceCards(NARROWEST, WIDEST)
        self._cards.picked.connect(self.picked)
        self._notice = Notice(Tone.WARNING, gap=12)
        self.setLayout(column(self._cards, self._notice, gap=0))

    @property
    def notice(self) -> str:
        """What is wrong with the choice; empty when nothing is."""
        return "" if self._notice.isHidden() else self._notice.words

    def show_choice(self, characters: list[Character], in_use: str | None) -> None:
        looks = [_look_of(character) for character in characters]
        if looks != self._shown:
            self._shown = looks
            self._cards.offer({character.id: _card_for(character) for character in characters})
        self._cards.choose(in_use)
        problem = _problem_with(in_use, [character.id for character in characters])
        if problem:
            self._notice.say(problem, Tone.WARNING)
        else:
            self._notice.leave()


class Portrait(QWidget):
    def __init__(self, file: Path):
        super().__init__()
        self.setFixedHeight(PICTURE_HEIGHT)
        smooth = Qt.TransformationMode.SmoothTransformation
        image = QPixmap(str(file)) if file.is_file() else QPixmap()
        self._image = (
            image if image.isNull() else image.scaledToHeight(PICTURE_HEIGHT * SHARPNESS, smooth)
        )

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        area = QRectF(self.rect())
        painter.setClipPath(rounded(area, Corner.SMALL))
        painter.fillRect(area, QColor(scheme.SURFACE_CONTAINER_HIGHEST))
        if self._image.isNull():
            fill(painter, bust(area.adjusted(0, 20, 0, 0)), scheme.OUTLINE)
            return
        width = area.height() * self._image.width() / self._image.height()
        place = QRectF((area.width() - width) / 2, 0, width, area.height())
        painter.drawPixmap(place, self._image, QRectF(self._image.rect()))


def _portrait_of(character: Character) -> Path:
    return character.folder / PORTRAIT_FILE


def _look_of(character: Character) -> tuple:
    """Changes whenever the card of a character has to be made again."""
    file = _portrait_of(character)
    drawn_at = file.stat().st_mtime if file.is_file() else None
    return character.id, character.name, character.kind, drawn_at


def _card_for(character: Character) -> ChoiceCard:
    return ChoiceCard(Portrait(_portrait_of(character)), character.name, character.kind.value)


def _problem_with(in_use: str | None, known: list[str]) -> str:
    if in_use in known:
        return ""
    if not known:
        return "There is no character yet. Add one on the Characters screen."
    if in_use:
        return f"{in_use} is missing. Choose another character."
    return "No character is chosen yet. Choose one."
