"""The Material 3 checkbox, still Qt's own kind underneath."""

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import QCheckBox

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.painting import (
    Follower,
    content_colour,
    mix,
    smooth_painter,
    words_width,
)
from characteranimator.window.material.pressable import draw_drawing, draw_words
from characteranimator.window.material.scheme import Type
from characteranimator.window.material.state_layer import StateLayer

HEIGHT = 40
CENTRE = QPointF(HEIGHT / 2, HEIGHT / 2)
WORDS_LEFT = HEIGHT + 4
BOX, ROUND, LINE = 18, 2, 2


class Checkbox(QCheckBox):
    """On or off, for a choice that counts from the next time something is made."""

    def __init__(self, words: str = ""):
        super().__init__(words)
        self._layer = StateLayer(self, scheme.ON_SURFACE)
        self._share = Follower(self)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self) -> QSize:
        words = self.text()
        width = WORDS_LEFT + words_width(words, Type.BODY) + LINE if words else HEIGHT
        return QSize(width, HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def hitButton(self, place: QPoint) -> bool:
        return self.rect().contains(place)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        painter.translate(0, (self.height() - HEIGHT) / 2)
        halo = QPainterPath()
        halo.addEllipse(CENTRE, HEIGHT / 2 - 1, HEIGHT / 2 - 1)
        self._layer.paint(painter, halo)
        self._layer.paint_focus_ring(painter, halo)
        room = QRectF(WORDS_LEFT, 0, self.width() - WORDS_LEFT, HEIGHT)
        words = content_colour(scheme.ON_SURFACE, self.isEnabled())
        draw_words(painter, room, self.text(), Type.BODY, words)
        self._paint_box(painter, self._share.follow(float(self.isChecked())))

    def _paint_box(self, painter: QPainter, share: float) -> None:
        """An empty box that fills with `share`, how far it is ticked."""
        off = content_colour(scheme.ON_SURFACE_VARIANT, self.isEnabled())
        on = content_colour(scheme.PRIMARY, self.isEnabled())
        area = QRectF(0, 0, BOX, BOX)
        area.moveCenter(CENTRE)
        inside = area.adjusted(LINE / 2, LINE / 2, -LINE / 2, -LINE / 2)
        painter.setPen(QPen(mix(off, on, share), LINE))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(inside, ROUND, ROUND)
        painter.setOpacity(share)
        painter.setBrush(on)
        painter.drawRoundedRect(inside, ROUND, ROUND)
        draw_drawing(painter, area, Drawing.TICK, content_colour(scheme.ON_PRIMARY, True))
        painter.setOpacity(1)
