"""Plays a short sound file."""

from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QObject
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer


class SoundPlayer(QObject):
    """Plays from memory, so that the file is free to be written again."""

    def __init__(self, parent: QObject):
        super().__init__(parent)
        self._output = QAudioOutput(self)
        self._player = QMediaPlayer(self)
        self._player.setAudioOutput(self._output)
        self._sound = QBuffer(self)

    def play(self, file: Path) -> None:
        self.stop()
        self._sound.setData(QByteArray(file.read_bytes()))
        self._sound.open(QBuffer.OpenModeFlag.ReadOnly)
        self._player.setSourceDevice(self._sound)
        self._player.play()

    def stop(self) -> None:
        self._player.stop()
        self._player.setSourceDevice(None)
        self._sound.close()
