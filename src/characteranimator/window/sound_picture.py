"""How loud a sound is from its beginning to its end, as a row of bars."""

from collections.abc import Sequence

from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QColor, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from characteranimator.window.material import scheme
from characteranimator.window.material.painting import rounded, smooth_painter

HEIGHT = 40
BAR, STEP = 3, 6  # the width of a bar, and from one bar to the next
LOWEST = 4


class SoundPicture(QWidget):
    """The part that has been played is brighter."""

    def __init__(self):
        super().__init__()
        self._loudness: Sequence[float] = ()
        self._played = 0.0
        self.setFixedHeight(HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    @property
    def played(self) -> float:
        return self._played

    def show_loudness(self, loudness: Sequence[float]) -> None:
        """Any number of values from 0 to 1, evenly spread over the sound."""
        self._loudness = loudness
        self.update()

    def show_played(self, share: float) -> None:
        self._played = share
        self.update()

    def add(self, loudness: float) -> None:
        """One more value of a sound that is heard now. The oldest ones leave on the left."""
        room = max(1, self.width() // STEP)
        self.show_loudness([*self._loudness, loudness][-room:])
        self.show_played(1)

    def clear(self) -> None:
        self.show_loudness(())
        self.show_played(0)

    def sizeHint(self) -> QSize:
        return QSize(40 * STEP, HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, HEIGHT)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        count = min(self.width() // STEP, len(self._loudness))
        for bar in range(count):
            height = max(LOWEST, HEIGHT * self._loudest(bar, count))
            area = QRectF(bar * STEP, (HEIGHT - height) / 2, BAR, height)
            is_played = bar < self._played * count
            colour = scheme.PRIMARY if is_played else scheme.OUTLINE
            painter.fillPath(rounded(area, BAR / 2), QColor(colour))

    def _loudest(self, bar: int, count: int) -> float:
        """Of all values that one bar stands for."""
        first, last = (place * len(self._loudness) // count for place in (bar, bar + 1))
        return max(self._loudness[first:last])
