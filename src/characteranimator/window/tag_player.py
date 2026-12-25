"""Plays the picture of one card at a time, over and over, for as long as it is looked at."""

from PySide6.QtCore import QElapsedTimer, QObject, QTimer

from characteranimator.window.material.motion import Motion
from characteranimator.window.tag_card import TagCard

FRAME_MS = 33
SETTLE_S = 0.15  # a mouse that only passes by starts nothing


class TagPlayer(QObject):
    def __init__(self, owner: QObject):
        super().__init__(owner)
        self._card: TagCard | None = None
        self._since = QElapsedTimer()
        self._timer = QTimer(self, interval=FRAME_MS)
        self._timer.timeout.connect(self._go_on)

    @property
    def is_playing(self) -> bool:
        return self._timer.isActive()

    def play(self, card: TagCard) -> None:
        self.stop()
        if Motion.is_on:
            self._card = card
            self._since.start()
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        if self._card:
            self._card.show_moment(None)
            self._card = None

    def _go_on(self) -> None:
        seconds = self._since.elapsed() / 1000 - SETTLE_S
        if self._card.visibleRegion().isEmpty():  # scrolled away
            self.stop()
        elif seconds >= 0:
            self._card.show_moment(seconds % self._card.picture.seconds)
