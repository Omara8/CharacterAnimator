"""The clock of movements that go on without end, for work of unknown length."""

from PySide6.QtCore import QElapsedTimer, QEvent, QObject, QTimer
from PySide6.QtWidgets import QWidget

from characteranimator.window.material.motion import Motion

FRAME = 16  # milliseconds between two pictures


class EndlessClock(QObject):
    """Repaints `owner` while it is running, and rests whenever `owner` cannot be seen."""

    def __init__(self, owner: QWidget, round_trip: int):
        """`round_trip` is how many milliseconds the movement takes before it starts over."""
        super().__init__(owner)
        self._owner, self._round_trip = owner, round_trip
        self._wanted = False
        self._clock = QElapsedTimer()
        self._timer = QTimer(self, interval=FRAME)
        self._timer.timeout.connect(owner.update)
        owner.installEventFilter(self)

    @property
    def is_moving(self) -> bool:
        return self._timer.isActive()

    @property
    def turn(self) -> float:
        """Runs from 0 to 1, again and again."""
        return self._clock.elapsed() % self._round_trip / self._round_trip

    def run(self, wanted: bool) -> None:
        self._wanted = wanted
        self._move_if_seen(self._owner.isVisible())

    def eventFilter(self, _owner: QObject, event: QEvent) -> bool:
        if event.type() in (QEvent.Type.Show, QEvent.Type.Hide):
            self._move_if_seen(event.type() == QEvent.Type.Show)
        return False

    def _move_if_seen(self, seen: bool) -> None:
        if not (self._wanted and seen and Motion.is_on):
            self._timer.stop()
        elif not self._timer.isActive():
            self._clock.start()
            self._timer.start()
