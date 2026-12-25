"""The sign for "please wait": the app's logo, talking."""

from math import pi, sin

from PySide6.QtCore import QRectF
from PySide6.QtGui import QPaintEvent
from PySide6.QtWidgets import QWidget

from characteranimator.window.logo import paint_symbol, symbol_for
from characteranimator.window.material.endless import EndlessClock
from characteranimator.window.material.painting import smooth_painter

ROUND_TRIP = 2400  # milliseconds
BLINK_AT, BLINK_LASTS = 0.82, 0.08  # parts of the round trip


class TalkingLogo(QWidget):
    """Moves whenever it can be seen. It stands still when Windows shows no animations."""

    def __init__(self, size: int):
        super().__init__()
        self.setFixedSize(size, size)
        self.setAccessibleName("Working")
        self._symbol = symbol_for(size)
        self._clock = EndlessClock(self, ROUND_TRIP)
        self._clock.run(True)

    def paintEvent(self, _event: QPaintEvent) -> None:
        bars = range(len(self._symbol.bars))
        levels, eye_open = [1.0 for _ in bars], 1.0
        if self._clock.is_moving:
            turn = self._clock.turn
            levels, eye_open = [loudness(turn, bar) for bar in bars], openness(turn)
        paint_symbol(smooth_painter(self), QRectF(self.rect()), self._symbol, levels, eye_open)


def loudness(turn: float, bar: int) -> float:
    """From 0 to 1. A slow and a quick wave travel outwards; both fit whole into a round trip."""
    slow = sin(2 * pi * (2 * turn - 0.17 * bar))
    quick = sin(2 * pi * (5 * turn - 0.3 * bar))
    return 0.55 + 0.28 * slow + 0.17 * quick


def openness(turn: float) -> float:
    """How far the eye is open, from 0 to 1, with one blink in every round trip."""
    return min(1.0, abs(turn - BLINK_AT) / (BLINK_LASTS / 2))
