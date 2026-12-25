"""The round sign before a health item: waiting, being checked, or what was found."""

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPaintEvent
from PySide6.QtWidgets import QWidget

from characteranimator.window.material.chips import TONES
from characteranimator.window.material.painting import smooth_painter
from characteranimator.window.material.pressable import draw_drawing
from characteranimator.window.talking_logo import TalkingLogo
from characteranimator.window.theme import Tone

SIZE, DRAWING = 40, 20


class HealthMark(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(SIZE, SIZE)
        self._tone = Tone.QUIET
        self._waiting = TalkingLogo(SIZE)
        self._waiting.setParent(self)
        self._waiting.hide()

    @property
    def is_checking(self) -> bool:
        return not self._waiting.isHidden()

    def show_checking(self) -> None:
        self._waiting.show()
        self.update()

    def show_tone(self, tone: Tone) -> None:
        self._tone = tone
        self._waiting.hide()
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        if self.is_checking:
            return
        look = TONES[self._tone]
        painter = smooth_painter(self)
        painter.save()
        painter.setPen(QColor(look.ground))
        painter.setBrush(QColor(look.ground))
        painter.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        painter.restore()
        edge = (SIZE - DRAWING) / 2
        place = QRectF(edge, edge, DRAWING, DRAWING)
        draw_drawing(painter, place, look.drawing, QColor(look.words))
