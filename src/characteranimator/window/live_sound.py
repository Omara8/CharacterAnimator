"""Shows what happens to the voice of the live character: whether it goes out, and how loud."""

from collections.abc import Callable
from enum import Enum, auto
from math import ceil

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QHideEvent, QPaintEvent, QShowEvent
from PySide6.QtWidgets import QWidget

from characteranimator.service.client import LiveState
from characteranimator.window.background import Background
from characteranimator.window.material import scheme
from characteranimator.window.material.painting import smooth_painter

LOOK_EVERY_MS = 100
BARS, BAR_WIDTH, BAR_GAP = 6, 5, 3
LOWEST, HIGHEST = 6, 26


class Sound(Enum):
    OFF = auto()  # the character does not run, or is hidden
    MUTED = auto()
    SENDING = auto()
    SILENT = auto()  # no other program receives it


def sound_of(state: LiveState | None) -> Sound:
    if state is None or not state.shown:
        return Sound.OFF
    if state.muted:
        return Sound.MUTED
    return Sound.SENDING if state.sends_sound else Sound.SILENT


class LevelMeter(QWidget):
    """Bars that light up with the voice. It only asks while it is on and can be seen."""

    def __init__(self, background: Background, look: Callable[[], float]):
        """`look` gives the loudness from 0 to 1. It is slow and only called in the background."""
        super().__init__()
        self._background, self._look = background, look
        self._is_on = self._is_looking = False
        self._lit = 0
        self._timer = QTimer(self, interval=LOOK_EVERY_MS)
        self._timer.timeout.connect(self._ask)
        self.setFixedSize(BARS * (BAR_WIDTH + BAR_GAP) - BAR_GAP, HIGHEST)
        self.setAccessibleName("How loud your voice is")

    @property
    def lit(self) -> int:
        """How many bars are lit."""
        return self._lit

    def set_on(self, is_on: bool) -> None:
        self._is_on = is_on
        self._follow()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._follow()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._follow()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        painter.setPen(Qt.PenStyle.NoPen)
        for bar in range(BARS):
            height = LOWEST + (HIGHEST - LOWEST) * bar / (BARS - 1)
            left = bar * (BAR_WIDTH + BAR_GAP)
            is_lit = bar < self._lit
            colour = scheme.ON_SUCCESS_CONTAINER if is_lit else scheme.SURFACE_CONTAINER_HIGHEST
            painter.setBrush(QColor(colour))
            area = QRectF(left, HIGHEST - height, BAR_WIDTH, height)
            painter.drawRoundedRect(area, BAR_WIDTH / 2, BAR_WIDTH / 2)

    def _follow(self) -> None:
        if not (self._is_on and self.isVisible()):
            self._timer.stop()
            self._show(0)
        elif not self._timer.isActive():
            self._timer.start()

    def _ask(self) -> None:
        if not self._is_looking and not self.window().isMinimized():
            self._is_looking = True
            self._background.run(self._look, self._take, lambda _error: self._take(0))

    def _take(self, level: float) -> None:
        self._is_looking = False
        if self._timer.isActive():
            self._show(level)

    def _show(self, level: float) -> None:
        lit = min(ceil(level * BARS), BARS)
        if lit != self._lit:
            self._lit = lit
            self.update()
