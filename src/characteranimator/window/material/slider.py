"""The Material 3 slider, with a bubble that tells the value while it is moved."""

from collections.abc import Callable

from PySide6.QtCore import QPoint, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFocusEvent,
    QHideEvent,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import QSlider

from characteranimator.window.material import scheme
from characteranimator.window.material.motion import Speed
from characteranimator.window.material.painting import (
    Follower,
    content_colour,
    rounded,
    smooth_painter,
    tint,
)
from characteranimator.window.material.state_layer import StateLayer
from characteranimator.window.material.value_bubble import ValueBubble

HEIGHT = 40
TRACK, THUMB_HEIGHT = 16, 36
THUMB, THUMB_PRESSED = 4, 2
GAP = 6  # between the thumb and the track on both sides
INNER_CORNER = 2
DOT = 4
SIDE = 6  # room at both ends for the focus ring
MOVING_KEYS = (
    Qt.Key.Key_Left,
    Qt.Key.Key_Right,
    Qt.Key.Key_Up,
    Qt.Key.Key_Down,
    Qt.Key.Key_PageUp,
    Qt.Key.Key_PageDown,
    Qt.Key.Key_Home,
    Qt.Key.Key_End,
)


class Slider(QSlider):
    """Clicking anywhere goes there. Keys count as a short drag, so they are saved as well."""

    def __init__(self, minimum: int, maximum: int):
        super().__init__(Qt.Orientation.Horizontal)
        self.setRange(minimum, maximum)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._words_of: Callable[[int], str] = str
        self._layer = StateLayer(self, scheme.PRIMARY)
        self._press = Follower(self, Speed.QUICK)
        self._bubble = ValueBubble(self)
        self.sliderPressed.connect(self._tell_value)
        self.sliderMoved.connect(self._tell_value)
        self.sliderReleased.connect(self._bubble.leave)

    def set_value_words(self, words_of: Callable[[int], str]) -> None:
        """How the bubble says a value, for example milliseconds as "0:12"."""
        self._words_of = words_of

    def sizeHint(self) -> QSize:
        return QSize(200, HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(80, HEIGHT)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        self.setSliderDown(True)
        self._go_to(event.position().x())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.isSliderDown() and event.buttons() & Qt.MouseButton.LeftButton:
            self._go_to(event.position().x())

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSliderDown(False)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in MOVING_KEYS:
            self.setSliderDown(True)
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        if event.key() in MOVING_KEYS and not event.isAutoRepeat():
            self.setSliderDown(False)
        super().keyReleaseEvent(event)

    def focusOutEvent(self, event: QFocusEvent) -> None:
        self.setSliderDown(False)
        super().focusOutEvent(event)

    def hideEvent(self, event: QHideEvent) -> None:
        self.setSliderDown(False)
        self._bubble.hide()
        super().hideEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Scrolling the page must never change a value."""
        event.ignore()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        middle, centre = self._thumb_place(), self.height() / 2
        press = self._press.follow(float(self.isSliderDown()))
        colour = content_colour(scheme.PRIMARY, self.isEnabled())
        self._paint_track(painter, middle, colour)
        width = THUMB + (THUMB_PRESSED - THUMB) * press
        thumb = QRectF(middle - width / 2, centre - THUMB_HEIGHT / 2, width, THUMB_HEIGHT)
        painter.fillPath(rounded(thumb, width / 2), colour)
        self._layer.paint_focus_ring(painter, rounded(thumb.adjusted(-3, -1, 3, 1), 5))

    def _paint_track(self, painter: QPainter, middle: float, colour: QColor) -> None:
        top, right = (self.height() - TRACK) / 2, self.width() - SIDE
        rest = (
            QColor(scheme.SECONDARY_CONTAINER)
            if self.isEnabled()
            else tint(scheme.ON_SURFACE, scheme.DISABLED_CONTAINER)
        )
        near = THUMB / 2 + GAP
        whole = rounded(QRectF(SIDE, top, right - SIDE, TRACK), TRACK / 2)
        done = QRectF(SIDE, top, middle - near - SIDE, TRACK)
        left = QRectF(middle + near, top, right - middle - near, TRACK)
        for part, fill in ((done, colour), (left, rest)):
            if part.width() > 0:
                painter.fillPath(whole.intersected(rounded(part, INNER_CORNER)), fill)
        if left.width() > TRACK:
            dot = QRectF(right - (TRACK + DOT) / 2, top + (TRACK - DOT) / 2, DOT, DOT)
            painter.fillPath(rounded(dot, DOT / 2), colour)

    def _thumb_place(self) -> float:
        length = self.maximum() - self.minimum()
        share = (self.sliderPosition() - self.minimum()) / length if length else 0
        return self._first_place() + share * self._travel()

    def _go_to(self, place: float) -> None:
        share = min(max((place - self._first_place()) / self._travel(), 0), 1)
        length = self.maximum() - self.minimum()
        self.setSliderPosition(self.minimum() + round(share * length))

    def _first_place(self) -> float:
        return SIDE + THUMB / 2

    def _travel(self) -> float:
        return max(self.width() - 2 * self._first_place(), 1)

    def _tell_value(self) -> None:
        top = QPoint(round(self._thumb_place()), (self.height() - THUMB_HEIGHT) // 2)
        self._bubble.tell(self._words_of(self.sliderPosition()), self.mapToGlobal(top))
