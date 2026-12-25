"""A card with the picture and the name of one tag."""

from dataclasses import dataclass

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QEnterEvent,
    QFocusEvent,
    QHideEvent,
    QPainter,
    QPaintEvent,
    QPixmap,
)

from characteranimator.performance.tags import Tag
from characteranimator.window.material import scheme
from characteranimator.window.material.painting import rounded, type_font
from characteranimator.window.material.pressable import Pressable
from characteranimator.window.material.scheme import Corner, Type
from characteranimator.window.material.state_layer import KEYBOARD_REASONS
from characteranimator.window.tag_pictures import picture_of

CARD, STAGE = scheme.SURFACE_CONTAINER_HIGH, scheme.SURFACE_CONTAINER_LOWEST
SIDE = 6
LINE_HEIGHT = 16


@dataclass(frozen=True)
class CardSize:
    narrowest: int
    picture: int  # height
    above: int  # room over the picture
    lines: int  # for the name
    ground: str  # behind the picture

    @property
    def height(self) -> int:
        return self.above + self.picture + self.lines * LINE_HEIGHT + 2 * SIDE


SIZES = {
    "mood": CardSize(narrowest=88, picture=56, above=8, lines=1, ground=CARD),
    "move": CardSize(narrowest=132, picture=104, above=0, lines=2, ground=STAGE),
}


class TagCard(Pressable):
    """Shows a still picture, until it is told which moment of the movement to show."""

    noticed = Signal(bool)  # the mouse or the keyboard has come to it, or has left it

    def __init__(self, tag: Tag):
        super().__init__(tag.name, scheme.ON_SURFACE)
        self.tag = tag
        self.picture = picture_of(tag)
        self._size = SIZES[tag.kind]
        self._still = QPixmap()
        self._moment: float | None = None
        self.setAccessibleDescription(tag.description)

    def show_moment(self, seconds: float | None) -> None:
        """None is the still picture."""
        self._moment = seconds
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(self._size.narrowest, self._size.height)

    def enterEvent(self, event: QEnterEvent) -> None:
        super().enterEvent(event)
        self.noticed.emit(True)

    def leaveEvent(self, event: QEvent) -> None:
        super().leaveEvent(event)
        self.noticed.emit(False)

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        if event.reason() in KEYBOARD_REASONS:
            self.noticed.emit(True)

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        if not self.underMouse():
            self.noticed.emit(False)

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self.noticed.emit(False)

    def paintEvent(self, _event: QPaintEvent) -> None:
        with self._painter() as painter:
            painter.setOpacity(1 if self.isEnabled() else scheme.DISABLED_CONTENT)
            area = QRectF(self.rect())
            shape = rounded(area, Corner.MEDIUM)
            painter.fillPath(shape, QColor(CARD))
            painter.setClipPath(shape)
            self._paint_picture(painter)
            painter.setClipping(False)
            self._paint_name(painter)
            self._layer.paint(painter, shape)
            ring = rounded(area.adjusted(1, 1, -1, -1), Corner.MEDIUM - 1)
            self._layer.paint_focus_ring(painter, ring)

    def _paint_picture(self, painter: QPainter) -> None:
        room = QRectF(0, self._size.above, self.width(), self._size.picture)
        ground = self._size.ground
        painter.fillRect(room, QColor(ground))
        if self._moment is None:
            painter.drawPixmap(room.topLeft(), self._kept_still(room.size().toSize()))
        else:
            self.picture.draw_moment(painter, room, ground, self._moment)

    def _kept_still(self, size: QSize) -> QPixmap:
        """Drawn when the card is first seen, and kept, so that scrolling stays light."""
        ratio = self.devicePixelRatioF()
        if self._still.size() != size * ratio:
            self._still = QPixmap(size * ratio)
            self._still.setDevicePixelRatio(ratio)
            self._still.fill(Qt.GlobalColor.transparent)
            with QPainter(self._still) as painter:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                self.picture.draw_still(painter, QRectF(0, 0, *size.toTuple()), self._size.ground)
        return self._still

    def _paint_name(self, painter: QPainter) -> None:
        room = QRectF(self.rect()).adjusted(SIDE, 0, -SIDE, -SIDE)
        room.setTop(room.bottom() - self._size.lines * LINE_HEIGHT)
        painter.setFont(type_font(Type.LABEL_SMALL))
        painter.setPen(QColor(scheme.ON_SURFACE))
        middle = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
        painter.drawText(room, middle, self.text())
