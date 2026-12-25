"""How things move: the Material 3 speeds and curves, and one way to use them."""

import ctypes
import sys
from collections.abc import Callable
from enum import Enum, IntEnum

from PySide6.QtCore import QEasingCurve, QObject, QPointF, QVariantAnimation

SPI_GETCLIENTAREAANIMATION = 0x1042


class Speed(IntEnum):
    """Milliseconds."""

    QUICK = 100  # hover and focus
    SHORT = 200  # small controls: switches, ticks, chips
    MEDIUM = 300  # whole pages, dialogs, moving indicators
    LONG = 450  # ripples


class Curve(Enum):
    """Control points of each curve: how a movement starts and ends."""

    STANDARD = (0.2, 0.0, 0.0, 1.0)
    ENTER = (0.05, 0.7, 0.1, 1.0)
    LEAVE = (0.3, 0.0, 0.8, 0.15)

    def easing(self) -> QEasingCurve:
        x1, y1, x2, y2 = self.value
        curve = QEasingCurve(QEasingCurve.Type.BezierSpline)
        curve.addCubicBezierSegment(QPointF(x1, y1), QPointF(x2, y2), QPointF(1, 1))
        return curve


def windows_wants_movement() -> bool:
    """False when "Show animations in Windows" is switched off."""
    if sys.platform != "win32":
        return True
    wanted = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(
        SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(wanted), 0
    )
    return bool(wanted.value)


class Motion(QVariantAnimation):
    """A number that glides to its next value. It belongs to `owner` and ends with it."""

    is_on = windows_wants_movement()  # False: everything jumps to its end at once

    def __init__(
        self,
        owner: QObject,
        on_change: Callable[[float], object],
        speed: Speed = Speed.SHORT,
        curve: Curve = Curve.STANDARD,
        start: float = 0.0,
    ):
        super().__init__(owner)
        self._on_change = on_change
        self._now = self._from = self._goal = start
        self.setStartValue(0.0)
        self.setEndValue(1.0)
        self.setDuration(speed)
        self.setEasingCurve(curve.easing())
        self.valueChanged.connect(self._go_part)

    @property
    def now(self) -> float:
        return self._now

    def glide_to(self, goal: float) -> None:
        """Start from wherever it is now, so an interrupted movement never jumps."""
        self.stop()
        if not Motion.is_on or goal == self._now:
            self.jump_to(goal)
            self.finished.emit()
            return
        self._from, self._goal = self._now, float(goal)
        self.start()

    def jump_to(self, value: float) -> None:
        self.stop()
        self._move(float(value))

    def _go_part(self, part: float) -> None:
        self._move(self._goal if part == 1 else self._from + (self._goal - self._from) * part)

    def _move(self, value: float) -> None:
        self._now = value
        self._on_change(value)
