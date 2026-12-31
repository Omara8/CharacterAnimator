"""Plays a voice, or the microphone, through a voice preset, on a thread of its own."""

from collections.abc import Callable
from pathlib import Path

import numpy as np
import soundfile
from PySide6.QtCore import QObject, QThread, QTimer, Signal
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices, QtAudio

from characteranimator.app.errors import AppError
from characteranimator.app.sound_shape import loudness_of
from characteranimator.service.sounds import MICROPHONE_RATE, MicrophoneSound
from characteranimator.sound.changer import VoiceChanger
from characteranimator.sound.effects import VoiceEffects
from characteranimator.window.widgets import error_words

SAMPLE_BYTES = 2
FULL_SCALE = 32768
BUFFER_S = 0.08  # sound the speakers keep ready; more would make a moved slider heard late
PIECE_S = 0.01  # how much of a voice is changed at a time
FILL_EVERY = 20  # milliseconds
TAIL_S = 1.5  # for the echo after the last word
BAR_S = 0.05  # how much sound of the microphone one bar of the picture shows
SILENCE_MS = 4000  # a microphone that gives nothing at all for this long does not work
SPEAKERS_LOST = "The speakers stopped. Connect them, then try again."
MICROPHONE_LOST = "The microphone stopped. Connect it, then try again."
NOTHING_HEARD = (
    "Nothing comes from the microphone. Check that it is not muted, and that the privacy settings "
    "of this PC let apps use it."
)


class Speakers:
    """The ones the PC uses. Raises AppError when there are none."""

    def __init__(self, rate: int):
        device = QMediaDevices.defaultAudioOutput()
        if device.isNull():
            raise AppError("There are no speakers or headphones", "Connect some, then try again")
        kind = QAudioFormat()
        kind.setSampleRate(rate)
        kind.setChannelCount(1)
        kind.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self._sink = QAudioSink(device, kind)
        self._sink.setBufferSize(round(rate * BUFFER_S) * SAMPLE_BYTES)
        self._out = self._sink.start()
        if self._out is None or self._sink.error() != QtAudio.Error.NoError:
            raise AppError(f"{device.description()} could not be started", "Try again in a moment")

    @property
    def are_lost(self) -> bool:
        return self._sink.state() == QtAudio.State.StoppedState

    @property
    def free(self) -> int:
        """How many samples can be written now."""
        return self._sink.bytesFree() // SAMPLE_BYTES

    @property
    def waiting(self) -> int:
        """How many samples are written but not heard yet."""
        return self._sink.bufferSize() // SAMPLE_BYTES - self.free

    def write(self, samples: np.ndarray) -> None:
        """What does not fit is left out."""
        loud = np.clip(samples[: self.free] * FULL_SCALE, -FULL_SCALE, FULL_SCALE - 1)
        self._out.write(loud.astype("<i2").tobytes())

    def close(self) -> None:
        self._sink.stop()


class _Player(QObject):
    """Made, used and closed on the thread it plays on."""

    def __init__(self, run: "_Run"):
        super().__init__()
        self._run = run
        self._effects = run.effects
        self._speakers: Speakers | None = None

    def open(self) -> None:
        """Raises AppError when it cannot play."""
        raise NotImplementedError

    def close(self) -> None:
        if self._speakers:
            self._speakers.close()
            self._speakers = None

    def _start_speakers(self, rate: int) -> None:
        self._speakers = Speakers(rate)
        self._changer = VoiceChanger(rate, self._effects)

    def _changed(self, samples: np.ndarray) -> np.ndarray:
        """Through the preset as it is now, also while its sliders are moving."""
        wanted = self._run.effects
        if wanted != self._effects:
            self._effects = wanted
            self._changer.change(wanted)
        return self._changer.process(samples)

    def _end(self, why: str = "") -> None:
        self._run.end(why)


class VoicePlayer(_Player):
    def __init__(self, run: "_Run", file: Path):
        super().__init__(run)
        self._file = file
        self._sent = 0  # samples
        self._timer = QTimer(self, interval=FILL_EVERY)
        self._timer.timeout.connect(self._fill)

    def open(self) -> None:
        voice, rate = read_voice(self._file)
        self._run.pictured.emit(self._run.number, loudness_of(voice))
        self._start_speakers(rate)
        self._length = len(voice)
        self._piece = round(rate * PIECE_S)
        self._voice = np.concatenate([voice, np.zeros(round(rate * TAIL_S), np.float32)])
        self._timer.start()

    def close(self) -> None:
        self._timer.stop()
        super().close()

    def _fill(self) -> None:
        if self._speakers.are_lost:
            self._end(SPEAKERS_LOST)
            return
        while self._sent < len(self._voice) and self._speakers.free >= self._piece:
            piece = self._voice[self._sent : self._sent + self._piece]
            self._speakers.write(self._changed(piece))
            self._sent += len(piece)
        heard = self._sent - self._speakers.waiting - self._changer.delay
        self._run.moved.emit(self._run.number, min(max(heard / self._length, 0), 1))
        if self._sent == len(self._voice):
            self._end()


class MicrophonePlayer(_Player):
    def __init__(self, run: "_Run", name: str | None):
        """Without a name it is the microphone Windows uses."""
        super().__init__(run)
        self._microphone = MicrophoneSound(name, self)
        self._microphone.heard.connect(self._hear)
        self._microphone.ended.connect(lambda _why: self._end(MICROPHONE_LOST))
        self._has_heard = False
        self._loudest, self._measured = 0.0, 0  # of the next bar, and its samples so far

    def open(self) -> None:
        self._start_speakers(MICROPHONE_RATE)
        self._microphone.start()
        QTimer.singleShot(SILENCE_MS, self, self._check_it_hears)

    def close(self) -> None:
        self._microphone.stop()
        super().close()

    def _hear(self, _rate: int, samples: np.ndarray) -> None:
        if self._speakers.are_lost:
            self._end(SPEAKERS_LOST)
            return
        self._has_heard = self._has_heard or bool(np.any(samples))
        changed = self._changed(samples.astype(np.float32))
        if not self._speakers.waiting:  # a little silence first, so that no gaps are heard
            self._speakers.write(np.zeros(self._speakers.free // 2, np.float32))
        self._speakers.write(changed)
        self._measure(changed)

    def _measure(self, samples: np.ndarray) -> None:
        self._loudest = max(self._loudest, float(np.abs(samples).max(initial=0)))
        self._measured += len(samples)
        if self._measured >= MICROPHONE_RATE * BAR_S:
            self._run.heard.emit(self._run.number, self._loudest**0.5)
            self._loudest, self._measured = 0.0, 0

    def _check_it_hears(self) -> None:
        if not self._has_heard:
            self._end(NOTHING_HEARD)


class _Run(QThread):
    """The thread of one player. Its news carry its number, so that late ones can be told apart."""

    pictured = Signal(int, object)
    moved = Signal(int, float)
    heard = Signal(int, float)
    over = Signal(int, str)

    def __init__(self, number: int, make: Callable[["_Run"], _Player], effects: VoiceEffects):
        super().__init__()
        self.number = number
        self.effects = effects  # can be replaced at any time
        self._make = make

    def run(self) -> None:
        player = self._make(self)
        try:
            player.open()
            self.exec()
        except AppError as error:
            self.over.emit(self.number, error_words(error))
        finally:
            player.close()

    def end(self, why: str) -> None:
        self.over.emit(self.number, why)
        self.quit()


class TrySound(QObject):
    """Plays one thing at a time. Everything returns at once, also while a device is opening."""

    pictured = Signal(object)  # how loud each part of the voice is that starts to play
    moved = Signal(float)  # how much of the voice was heard, from 0 to 1
    heard = Signal(float)  # how loud the microphone is after the change, from 0 to 1
    ended = Signal(str)  # why, in plain words; empty when a voice is simply over

    def __init__(self):
        super().__init__()
        self._number = 0
        self._run: _Run | None = None
        self._runs: list[_Run] = []  # also the ones that are still closing their devices

    def play(self, file: Path, effects: VoiceEffects) -> None:
        self._start(lambda run: VoicePlayer(run, file), effects)

    def hear_microphone(self, name: str | None, effects: VoiceEffects) -> None:
        self._start(lambda run: MicrophonePlayer(run, name), effects)

    def change(self, effects: VoiceEffects) -> None:
        """Heard at once in what plays now."""
        if self._run:
            self._run.effects = effects

    def stop(self) -> None:
        """`ended` is not sent."""
        if self._run:
            self._run.quit()
            self._run = None

    def close(self) -> None:
        """Waits until every device is given back, for when the window goes."""
        self.stop()
        for run in self._runs:
            run.wait()
        self._runs = []

    def _start(self, make: Callable[[_Run], _Player], effects: VoiceEffects) -> None:
        self.stop()
        self._number += 1
        run = _Run(self._number, make, effects)
        run.pictured.connect(self._tell_picture)
        run.moved.connect(self._tell_moved)
        run.heard.connect(self._tell_heard)
        run.over.connect(self._tell_end)
        run.finished.connect(self._forget_finished)
        self._run = run
        self._runs.append(run)
        run.start()

    def _is_current(self, number: int) -> bool:
        return self._run is not None and self._run.number == number

    def _tell_picture(self, number: int, loudness: tuple[float, ...]) -> None:
        if self._is_current(number):
            self.pictured.emit(loudness)

    def _tell_moved(self, number: int, share: float) -> None:
        if self._is_current(number):
            self.moved.emit(share)

    def _tell_heard(self, number: int, loudness: float) -> None:
        if self._is_current(number):
            self.heard.emit(loudness)

    def _tell_end(self, number: int, why: str) -> None:
        if self._is_current(number):
            self._run = None
            self.ended.emit(why)

    def _forget_finished(self) -> None:
        self._runs = [run for run in self._runs if not run.isFinished()]


def read_voice(file: Path) -> tuple[np.ndarray, int]:
    """One channel, and its samples per second."""
    try:
        samples, rate = soundfile.read(file, dtype="float32", always_2d=True)
    except (OSError, soundfile.LibsndfileError) as error:
        raise AppError(f"{file.name} cannot be played", "Choose another voice") from error
    if not len(samples):
        raise AppError(f"{file.name} is empty", "Choose another voice")
    return samples.mean(axis=1), rate
