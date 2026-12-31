"""What a live character listens to: sound goes to a muted or a made-up device."""

import time
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile
from PySide6.QtCore import QBuffer, QObject, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtMultimedia import (
    QAudio,
    QAudioFormat,
    QAudioSink,
    QAudioSource,
    QMediaDevices,
    QtAudio,
)
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from characteranimator.app.errors import AppError
from characteranimator.service import sounds
from characteranimator.service.sounds import MicrophoneSound, RecordingSound, microphone_names

RATE = 16000


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QGuiApplication.instance() or QApplication([])


class Microphone:
    def __init__(self, name: str):
        self._name = name

    def description(self) -> str:
        return self._name

    def isNull(self) -> bool:
        return not self._name


class QuietSource(QObject):
    """Stands in for an open microphone, and answers with Qt's own words."""

    answer = QtAudio.Error.NoError
    stateChanged = Signal(QAudio.State)

    def __init__(self, _device, _kind, parent):
        super().__init__(parent)
        self.stream = QBuffer(self)
        self.stream.setData(np.array([0, 16384, -32768], "<i2").tobytes())
        self.stream.open(QBuffer.OpenModeFlag.ReadOnly)

    def start(self):
        return self.stream

    def stop(self) -> None:
        self.stream.close()
        self.stateChanged.emit(QAudio.State.StoppedState)

    def error(self) -> QtAudio.Error:
        return self.answer


@pytest.fixture
def microphones(monkeypatch):
    """Two made-up ones. Nothing here ever opens a real one."""
    connected = [Microphone("Headset"), Microphone("Desk")]
    devices = SimpleNamespace(
        audioInputs=lambda: connected, defaultAudioInput=lambda: Microphone("")
    )
    monkeypatch.setattr(sounds, "QMediaDevices", devices)
    monkeypatch.setattr(sounds, "QAudioSource", QuietSource)
    return connected


@pytest.fixture
def desk(qt, request):
    request.getfixturevalue("microphones")
    sound = MicrophoneSound("Desk", qt)
    sound.start()
    yield sound
    sound.stop()


@pytest.mark.usefixtures("microphones")
def test_every_microphone_is_listed():
    assert microphone_names() == ["Headset", "Desk"]


@pytest.mark.parametrize(("name", "words"), [("Attic", "Attic is not"), (None, "no microphone")])
@pytest.mark.usefixtures("microphones")
def test_a_microphone_that_is_not_there_says_so(qt, name, words):
    with pytest.raises(AppError, match=words):
        MicrophoneSound(name, qt).start()


def test_qt_answers_in_the_words_the_service_compares_with(qt):
    source = QAudioSource(QMediaDevices.defaultAudioInput(), QAudioFormat(), qt)
    assert isinstance(source.error(), QtAudio.Error)


def test_what_a_microphone_hears_is_passed_on(desk):
    heard = []
    desk.heard.connect(lambda _rate, samples: heard.extend(samples.tolist()))
    desk._source.stream.readyRead.emit()
    assert heard == [0, 0.5, -1]


@pytest.mark.usefixtures("microphones")
def test_a_microphone_that_will_not_start_says_so(qt, monkeypatch):
    monkeypatch.setattr(QuietSource, "answer", QtAudio.Error.OpenError)
    with pytest.raises(AppError, match="Desk could not be started"):
        MicrophoneSound("Desk", qt).start()


def test_only_a_microphone_that_stops_by_itself_is_reported(desk):
    ended = []
    desk.ended.connect(ended.append)
    desk.stop()
    assert not ended
    desk.start()
    desk._source.stateChanged.emit(QAudio.State.StoppedState)
    assert len(ended) == 1 and "stopped" in ended[0]


def test_a_muted_microphone_fades_out_and_then_only_gives_silence(desk):
    pieces = []
    desk.heard.connect(lambda _rate, samples: pieces.append(samples))
    for muted in (False, True, True, False):
        desk.mute(muted)
        desk._tell(48000, np.ones(5))
    whole, falling, silent, rising = pieces
    assert whole.tolist() == [1] * 5 and silent.tolist() == [0] * 5
    assert falling.tolist() == rising.tolist()[::-1] == [1, 0.75, 0.5, 0.25, 0]


def test_a_microphone_that_is_muted_from_the_start_lets_nothing_through(desk):
    pieces = []
    desk.heard.connect(lambda _rate, samples: pieces.append(samples))
    desk.mute(True)
    desk._tell(48000, np.ones(5))
    assert not pieces[0].any()


def test_a_recording_that_is_gone_says_so(qt, tmp_path):
    with pytest.raises(AppError, match=r"gone\.wav cannot be played"):
        RecordingSound(tmp_path / "gone.wav", qt)


@pytest.mark.skipif(QMediaDevices.defaultAudioOutput().isNull(), reason="no speakers")
def test_a_recording_is_passed_on_whole_and_then_ends(tmp_path, monkeypatch, qt):
    class Muted(QAudioSink):
        def start(self, device):
            self.setVolume(0)
            super().start(device)

    monkeypatch.setattr(sounds, "QAudioSink", Muted)
    whole = (0.2 * np.sin(np.arange(int(RATE * 0.4)) / 9)).astype("f4")
    soundfile.write(tmp_path / "voice.wav", whole, RATE, subtype="FLOAT")
    sound = RecordingSound(tmp_path / "voice.wav", qt)
    pieces, ended = [], []
    sound.heard.connect(lambda _rate, samples: pieces.append(samples))
    sound.ended.connect(ended.append)
    sound.start()
    end = time.monotonic() + 10
    while not ended and time.monotonic() < end:
        QTest.qWait(10)
    heard = np.concatenate(pieces)
    assert len(pieces) > 5  # as it plays, not all at once
    assert len(heard) > 0.7 * len(whole)
    assert np.array_equal(heard, whole[: len(heard)])
    assert ended == [""]
