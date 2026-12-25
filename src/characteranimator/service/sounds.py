"""Where the voice of a live character comes from: a recording that is played, or the microphone.

Both tell what is heard right now through `heard`, in small pieces.
"""

from pathlib import Path

import numpy as np
import soundfile
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QTimer, Signal
from PySide6.QtMultimedia import (
    QAudio,
    QAudioDevice,
    QAudioFormat,
    QAudioSink,
    QAudioSource,
    QMediaDevices,
    QtAudio,
)

from characteranimator.app.errors import AppError

LISTEN_EVERY = 10  # milliseconds
SAMPLE_BYTES = 2
FULL_SCALE = 32768
BUFFER_S = 0.06  # sound the speakers keep ready; more would make the mouth run ahead
MICROPHONE_RATE = 48000


class LiveSound(QObject):
    heard = Signal(int, object)  # samples per second, and an array from -1 to 1
    ended = Signal(str)  # why, in plain words; empty when a recording is simply over

    def start(self) -> None:
        """Raises AppError when there is nothing to hear it with."""
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError


class RecordingSound(LiveSound):
    """Plays a file and passes on each part as it comes out of the speakers."""

    def __init__(self, file: Path, parent: QObject):
        """Raises AppError when the file cannot be read."""
        super().__init__(parent)
        try:
            samples, self._rate = soundfile.read(file, dtype="float32", always_2d=True)
        except (OSError, soundfile.LibsndfileError) as error:
            raise AppError(f"{file.name} cannot be played", "Choose another recording") from error
        self._samples = samples.mean(axis=1)
        loud = np.clip(self._samples * FULL_SCALE, -FULL_SCALE, FULL_SCALE - 1).astype("<i2")
        self._data = QBuffer(self)
        self._data.setData(QByteArray(loud.tobytes()))
        self._sink: QAudioSink | None = None
        self._passed_on = 0
        self._timer = QTimer(self, interval=LISTEN_EVERY)
        self._timer.timeout.connect(self._pass_on)

    def start(self) -> None:
        speakers = QMediaDevices.defaultAudioOutput()
        if speakers.isNull():
            raise AppError("There are no speakers or headphones", "Connect some, then try again")
        self._sink = QAudioSink(speakers, _one_channel(self._rate), self)
        self._sink.setBufferSize(round(self._rate * BUFFER_S) * SAMPLE_BYTES)
        self._sink.stateChanged.connect(self._state_changed)
        self._data.open(QIODevice.OpenModeFlag.ReadOnly)
        self._passed_on = 0
        self._sink.start(self._data)
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        if self._sink:
            self._sink.stateChanged.disconnect(self._state_changed)
            self._sink.stop()
            self._sink.deleteLater()
            self._sink = None
        self._data.close()

    def _pass_on(self) -> None:
        played = self._sink.processedUSecs() * self._rate // 1_000_000
        if played > self._passed_on:
            self.heard.emit(self._rate, self._samples[self._passed_on : played])
            self._passed_on = played

    def _state_changed(self, state: QAudio.State) -> None:
        # Idle also comes up while the speakers wait for more, long before the end.
        if state == QAudio.State.IdleState and self._data.atEnd():
            self.stop()
            self.ended.emit("")
        elif state == QAudio.State.StoppedState:
            self.stop()
            self.ended.emit("The speakers stopped. Connect them, then play the recording again")


class MicrophoneSound(LiveSound):
    """Listens to one microphone. Nothing is kept or played back."""

    def __init__(self, name: str | None, parent: QObject):
        """Without a name it is the one Windows uses."""
        super().__init__(parent)
        self._name = name
        self._source: QAudioSource | None = None

    def start(self) -> None:
        microphone = self._find()
        self._source = QAudioSource(microphone, _one_channel(MICROPHONE_RATE), self)
        stream = self._source.start()
        # Qt answers with QtAudio but announces with QAudio, and the two are never equal.
        if stream is None or self._source.error() != QtAudio.Error.NoError:
            self.stop()
            raise AppError(
                f"{microphone.description()} could not be started",
                "Close other programs that use it, and check in the Windows privacy settings that "
                "desktop apps may use the microphone",
            )
        stream.readyRead.connect(lambda: self._pass_on(stream))
        self._source.stateChanged.connect(self._state_changed)

    def stop(self) -> None:
        if self._source:
            self._source.blockSignals(True)
            self._source.stop()
            self._source.deleteLater()
            self._source = None

    def _find(self) -> QAudioDevice:
        if self._name is None:
            microphone = QMediaDevices.defaultAudioInput()
            if microphone.isNull():
                raise AppError("There is no microphone", "Connect one, then try again")
            return microphone
        for microphone in QMediaDevices.audioInputs():
            if microphone.description() == self._name:
                return microphone
        raise AppError(f"{self._name} is not connected", "Connect it, or choose another one")

    def _state_changed(self, state: QAudio.State) -> None:
        if state == QAudio.State.StoppedState:
            self.stop()
            self.ended.emit("The microphone stopped. Connect it, then choose it again")

    def _pass_on(self, stream: QIODevice) -> None:
        samples = np.frombuffer(bytes(stream.readAll().data()), "<i2") / FULL_SCALE
        self.heard.emit(MICROPHONE_RATE, samples)


def microphones_by_id() -> dict[str, str]:
    """Windows' own id of each microphone, with its name."""
    return {bytes(one.id()).decode(): one.description() for one in QMediaDevices.audioInputs()}


def microphone_names() -> list[str]:
    return [microphone.description() for microphone in QMediaDevices.audioInputs()]


def _one_channel(rate: int) -> QAudioFormat:
    kind = QAudioFormat()
    kind.setSampleRate(rate)
    kind.setChannelCount(1)
    kind.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    return kind
