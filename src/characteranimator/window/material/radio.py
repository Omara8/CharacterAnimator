"""The Material 3 radio button, still Qt's own kind underneath."""

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import QRadioButton

from characteranimator.window.material import scheme
from characteranimator.window.material.painting import (
    Follower,
    content_colour,
    mix,
    smooth_painter,
    words_width,
)
from characteranimator.window.material.pressable import draw_words
from characteranimator.window.material.scheme import Type
from characteranimator.window.material.state_layer import StateLayer

HEIGHT = 40
CENTRE = QPointF(HEIGHT / 2, HEIGHT / 2)
WORDS_LEFT = HEIGHT + 4
RADIO_SIZE, RADIO_DOT = 20, 10
LINE = 2


class RadioButton(QRadioButton):
    """One of several. It can stand without words."""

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
        painter.translate(CENTRE)
        self._paint_mark(painter, self._share.follow(float(self.isChecked())))

    def _paint_mark(self, painter: QPainter, share: float) -> None:
        """A ring, and a dot that grows with `share`, how far it is chosen."""
        off = content_colour(scheme.ON_SURFACE_VARIANT, self.isEnabled())
        on = content_colour(scheme.PRIMARY, self.isEnabled())
        colour = mix(off, on, share)
        ring = (RADIO_SIZE - LINE) / 2
        painter.setPen(QPen(colour, LINE))
        painter.drawEllipse(QPointF(), ring, ring)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(colour)
        dot = RADIO_DOT / 2 * share
        painter.drawEllipse(QPointF(), dot, dot)
