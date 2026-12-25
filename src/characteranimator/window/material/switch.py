"""The Material 3 switch: on or off, at once."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import QAbstractButton

from characteranimator.window.material import scheme
from characteranimator.window.material.painting import (
    Follower,
    content_colour,
    mix,
    rounded,
    smooth_painter,
    tint,
    words_width,
)
from characteranimator.window.material.pressable import draw_words
from characteranimator.window.material.scheme import Type
from characteranimator.window.material.state_layer import StateLayer

HEIGHT = 40
TRACK = QRectF(4, 4, 52, 32)  # the room around it is for the ring around the thumb
BORDER = 2
THUMB_OFF, THUMB_ON, THUMB_PRESSED = 16, 24, 28
HALO = 40
GAP = 12


class Switch(QAbstractButton):
    """The words, when there are any, stand after the switch and press it too."""

    def __init__(self, words: str = ""):
        super().__init__()
        self.setText(words)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._layer = StateLayer(self, scheme.ON_SURFACE)
        self._side = Follower(self)
        self._press = Follower(self)
        self.toggled.connect(self._colour_layer)

    def sizeHint(self) -> QSize:
        width = int(TRACK.right() + TRACK.left())
        if self.text():
            width += GAP + words_width(self.text(), Type.BODY)
        return QSize(width, HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, _event: QPaintEvent) -> None:
        side = self._side.follow(float(self.isChecked()))
        press = self._press.follow(float(self.isDown()))
        painter = smooth_painter(self)
        painter.translate(0, (self.height() - HEIGHT) / 2)
        self._paint_track(painter, side)
        travel = TRACK.width() - TRACK.height()
        centre = QPointF(TRACK.left() + TRACK.height() / 2 + travel * side, TRACK.center().y())
        halo = QPainterPath()
        halo.addEllipse(centre, HALO / 2, HALO / 2)
        self._layer.paint(painter, halo)
        size = THUMB_OFF + (THUMB_ON - THUMB_OFF) * side
        size += (THUMB_PRESSED - size) * press
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._thumb_colour(side))
        painter.drawEllipse(centre, size / 2, size / 2)
        self._layer.paint_focus_ring(painter, rounded(TRACK.adjusted(-3, -3, 3, 3), HEIGHT / 2))
        self._paint_words(painter)

    def _paint_track(self, painter: QPainter, side: float) -> None:
        if self.isEnabled():
            fill = mix(QColor(scheme.SURFACE_CONTAINER_HIGHEST), QColor(scheme.PRIMARY), side)
            border = mix(QColor(scheme.OUTLINE), QColor(scheme.PRIMARY), side)
        else:
            fill = tint(scheme.ON_SURFACE, scheme.DISABLED_CONTAINER * side)
            border = tint(scheme.ON_SURFACE, scheme.DISABLED_CONTAINER * (1 - side))
        inset = BORDER / 2
        painter.setPen(QPen(border, BORDER))
        painter.setBrush(fill)
        painter.drawRoundedRect(
            TRACK.adjusted(inset, inset, -inset, -inset), TRACK.height() / 2, TRACK.height() / 2
        )

    def _thumb_colour(self, side: float) -> QColor:
        if self.isEnabled():
            return mix(QColor(scheme.OUTLINE), QColor(scheme.ON_PRIMARY), side)
        off = tint(scheme.ON_SURFACE, scheme.DISABLED_CONTENT)
        return mix(off, QColor(scheme.SURFACE), side)

    def _paint_words(self, painter: QPainter) -> None:
        left = TRACK.right() + GAP
        room = QRectF(left, 0, self.width() - left, HEIGHT)
        colour = content_colour(scheme.ON_SURFACE, self.isEnabled())
        draw_words(painter, room, self.text(), Type.BODY, colour)

    def _colour_layer(self, on: bool) -> None:
        self._layer.set_colour(scheme.PRIMARY if on else scheme.ON_SURFACE)
