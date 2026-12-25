"""How far something is, as a line, with an endless kind for "no idea yet"."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QHideEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from characteranimator.window.material import scheme
from characteranimator.window.material.endless import EndlessClock
from characteranimator.window.material.motion import Motion, Speed
from characteranimator.window.material.painting import smooth_painter

THICKNESS = 4
GAP = 4  # between the part that is done and the rest
ROUND_TRIP = 1600  # milliseconds for one pass of the endless kind


class LinearProgress(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(THICKNESS)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._fraction = 0.0
        self._busy = False
        self._shown = Motion(self, lambda _value: self.update(), Speed.MEDIUM)
        self._clock = EndlessClock(self, ROUND_TRIP)
        self._describe()

    @property
    def fraction(self) -> float:
        return self._fraction

    @property
    def is_busy(self) -> bool:
        return self._busy

    def set_fraction(self, fraction: float) -> None:
        """How much is done, from 0 to 1. This ends the endless movement."""
        self._fraction = max(0.0, min(1.0, fraction))
        self.set_busy(False)
        if self.isVisible():
            self._shown.glide_to(self._fraction)
        else:
            self._shown.jump_to(self._fraction)

    def set_busy(self, busy: bool) -> None:
        """Move without end, for work of unknown length."""
        self._busy = busy
        self._describe()
        self._clock.run(busy)
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(160, THICKNESS)

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._shown.jump_to(self._fraction)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        if self._busy:
            turn = self._clock.turn if self._clock.is_moving else 0.5
            self._paint_parts(painter, max(0.0, 1.5 * turn - 0.5), min(1.0, 1.5 * turn))
        else:
            self._paint_parts(painter, 0, self._shown.now)
            middle = THICKNESS / 2
            painter.setBrush(QColor(scheme.PRIMARY))
            painter.drawEllipse(QPointF(self.width() - middle, middle), middle, middle)

    def _paint_parts(self, painter: QPainter, start: float, end: float) -> None:
        """The bright part from `start` to `end`, and the quiet line on both sides of it."""
        painter.setPen(Qt.PenStyle.NoPen)
        left, right = start * self.width(), end * self.width()
        _paint_line(painter, scheme.PRIMARY, left, right)
        _paint_line(painter, scheme.SECONDARY_CONTAINER, 0, left - GAP)
        rest = right + GAP if right > left else 0
        _paint_line(painter, scheme.SECONDARY_CONTAINER, rest, self.width())

    def _describe(self) -> None:
        words = "Working" if self._busy else f"{self._fraction:.0%}"
        self.setAccessibleDescription(words)


def _paint_line(painter: QPainter, colour: str, left: float, right: float) -> None:
    if right > left:
        painter.setBrush(QColor(colour))
        half = min(THICKNESS, right - left) / 2
        painter.drawRoundedRect(QRectF(left, 0, right - left, THICKNESS), half, half)
