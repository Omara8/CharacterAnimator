"""Plays a short sound file."""

from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QEvent, QObject, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QWidget

PLAYING = QMediaPlayer.PlaybackState.PlayingState
STOPPED = QMediaPlayer.PlaybackState.StoppedState


class SoundPlayer(QObject):
    """Plays from memory, so that the file is free to be written again.

    It only plays while `owner` can be seen, and falls silent when that is left.
    """

    changed = Signal()  # it plays, pauses or has ended
    moved = Signal(float)  # how much of the sound has been played, from 0 to 1

    def __init__(self, owner: QWidget):
        super().__init__(owner)
        self._owner = owner
        self._file: Path | None = None
        self._output = QAudioOutput(self)
        self._player = QMediaPlayer(self)
        self._player.setAudioOutput(self._output)
        self._player.playbackStateChanged.connect(self._show_state)
        self._player.positionChanged.connect(self._show_position)
        self._sound = QBuffer(self)
        owner.installEventFilter(self)

    @property
    def file(self) -> Path | None:
        """The one that plays or pauses."""
        return self._file

    def is_playing(self, file: Path | None) -> bool:
        return file is not None and file == self._file and self._player.playbackState() == PLAYING

    def play(self, file: Path) -> None:
        """Raises OSError when the file cannot be read."""
        self.stop()
        if not self._owner.isVisible():
            return
        self._sound.setData(QByteArray(file.read_bytes()))
        self._sound.open(QBuffer.OpenModeFlag.ReadOnly)
        self._file = file
        self._player.setSourceDevice(self._sound)
        self._player.play()

    def toggle(self, file: Path) -> None:
        """Play a file, or pause and go on when it is already the one."""
        if file != self._file:
            self.play(file)
        elif self.is_playing(file):
            self._player.pause()
        else:
            self._player.play()

    def stop(self) -> None:
        self._file = None
        self._player.stop()
        self._player.setSourceDevice(None)
        self._sound.close()

    def eventFilter(self, _owner: QObject, event: QEvent) -> bool:
        # An owner that is being thrown away still hides, when parts of this are already gone.
        if event.type() == QEvent.Type.Hide and getattr(self, "_file", None):
            self.stop()
        return False

    def _show_state(self, state: QMediaPlayer.PlaybackState) -> None:
        if state == STOPPED:
            self._file = None
        self.changed.emit()

    def _show_position(self, position: int) -> None:
        if self._file and self._player.duration() > 0:
            self.moved.emit(min(position / self._player.duration(), 1.0))
