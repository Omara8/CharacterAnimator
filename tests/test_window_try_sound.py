"""What is heard of a preset, with made-up speakers and without a thread, a device or a sound."""

import os

import numpy as np
import pytest
import soundfile

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from characteranimator.app.errors import AppError
from characteranimator.app.sound_shape import PARTS, loudness_of
from characteranimator.sound.effects import VoiceEffects
from characteranimator.window import try_sound
from characteranimator.window.try_sound import (
    MICROPHONE_LOST,
    NOTHING_HEARD,
    SPEAKERS_LOST,
    TAIL_S,
    MicrophonePlayer,
    TrySound,
    VoicePlayer,
    read_voice,
)

RATE = 8000
DEEP = VoiceEffects(pitch=-3)


class FakeSpeakers:
    are_lost = False
    free = 400
    waiting = 0

    def __init__(self, _rate):
        self.written = []

    def write(self, samples):
        self.written.append(samples)
        self.free -= len(samples)

    def close(self):
        self.is_closed = True


class FakeChanger:
    delay = 0

    def __init__(self, _rate, effects):
        self.used = [effects]

    def process(self, samples):
        return samples

    def change(self, effects):
        self.used.append(effects)


class FakeMicrophone(QObject):
    heard = Signal(int, object)
    ended = Signal(str)

    def __init__(self, _name, parent):
        super().__init__(parent)

    def start(self):
        self.is_open = True

    def stop(self):
        self.is_open = False


class News(QObject):
    """Stands in for the thread of a player."""

    pictured = Signal(int, object)
    moved = Signal(int, float)
    heard = Signal(int, float)
    number = 1

    def __init__(self):
        super().__init__()
        self.effects = VoiceEffects()
        self.ends = []

    def end(self, why):
        self.ends.append(why)


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def no_devices(monkeypatch):
    monkeypatch.setattr(try_sound, "Speakers", FakeSpeakers)
    monkeypatch.setattr(try_sound, "VoiceChanger", FakeChanger)
    monkeypatch.setattr(try_sound, "MicrophoneSound", FakeMicrophone)


@pytest.fixture
def run():
    return News()


@pytest.fixture
def voice(tmp_path):
    file = tmp_path / "voice.wav"
    soundfile.write(file, np.full(RATE, 0.5), RATE)
    return file


@pytest.fixture
def playing(run, voice):
    player = VoicePlayer(run, voice)
    player.open()
    yield player
    player.close()


def test_a_voice_is_only_sent_as_far_as_the_speakers_have_room(playing):
    playing._fill()
    assert sum(map(len, playing._speakers.written)) == 400


def test_a_voice_plays_to_its_end_and_a_little_longer(run, playing):
    shares = []
    run.moved.connect(lambda _number, share: shares.append(share))
    playing._speakers.free = round(RATE * (1 + TAIL_S))
    playing._fill()
    assert shares == [1]
    assert run.ends == [""]


def test_moving_a_slider_changes_what_plays(run, playing):
    playing._fill()
    run.effects = DEEP
    playing._speakers.free = 400
    playing._fill()
    assert playing._changer.used == [VoiceEffects(), DEEP]


def test_lost_speakers_end_it_with_words(run, playing):
    playing._speakers.are_lost = True
    playing._fill()
    assert run.ends == [SPEAKERS_LOST]


def test_the_microphone_is_heard_and_shown(run):
    levels = []
    run.heard.connect(lambda _number, level: levels.append(level))
    player = MicrophonePlayer(run, None)
    player.open()
    player._speakers.free = 10_000
    player._microphone.heard.emit(48000, np.full(4800, 0.25))
    player._check_it_hears()
    assert levels == [0.5]
    assert not run.ends
    player.close()
    assert not player._microphone.is_open


def test_a_microphone_that_gives_only_silence_is_told(run):
    player = MicrophonePlayer(run, None)
    player.open()
    player._microphone.heard.emit(48000, np.zeros(480))
    player._check_it_hears()
    assert run.ends == [NOTHING_HEARD]
    player.close()


def test_a_microphone_that_is_pulled_out_ends_it_with_words(run):
    player = MicrophonePlayer(run, None)
    player.open()
    player._microphone.ended.emit("It stopped")
    assert run.ends == [MICROPHONE_LOST]
    player.close()


def test_late_news_of_an_earlier_sound_are_not_passed_on():
    sound, told = TrySound(), []
    sound.ended.connect(told.append)
    sound._run = News()
    sound._run.number = 2
    sound._tell_end(1, "an old one")
    assert told == []
    sound._tell_end(2, "the one that plays")
    assert told == ["the one that plays"]


def test_a_file_without_sound_is_refused(tmp_path):
    broken, silent = tmp_path / "broken.wav", tmp_path / "empty.wav"
    broken.write_bytes(b"no sound")
    soundfile.write(silent, np.zeros(0), RATE)
    for file in (broken, silent):
        with pytest.raises(AppError, match=file.name):
            read_voice(file)


def test_the_loudness_of_a_voice_is_measured_against_its_loudest_part():
    assert loudness_of(np.zeros(3)) == (0, 0, 0)
    assert loudness_of(np.array([0.1, -0.2])) == (0.5, 1)
    assert len(loudness_of(np.ones(RATE))) == PARTS
