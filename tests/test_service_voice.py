"""The voice of the live character: on its way out, and to the mouth."""

import numpy as np
import pytest

from characteranimator.service import voice_out, voice_path
from characteranimator.service.voice_out import BEHIND_PICTURE_S, MOST_WAITING, RATE, VoiceOut
from characteranimator.service.voice_path import VoicePath
from characteranimator.sound.effects import VoiceEffects

PIECE = 480
HELD_BACK = round(BEHIND_PICTURE_S * RATE)


class MadeUpChanger:
    """Doubles the voice, and says that it is late by `delay` samples."""

    def __init__(self, rate: int, effects: VoiceEffects):
        self.rate, self.effects, self.delay = rate, effects, 100

    def change(self, effects: VoiceEffects) -> None:
        self.effects, self.delay = effects, 700

    def process(self, samples: np.ndarray) -> np.ndarray:
        return samples * 2


@pytest.fixture
def out(monkeypatch):
    monkeypatch.setattr(voice_out, "ALIVE_S", 0.001)
    return VoiceOut()


@pytest.fixture
def path(out, monkeypatch):
    monkeypatch.setattr(voice_path, "VoiceChanger", MadeUpChanger)
    moved = []
    return VoicePath(out, lambda _rate, samples: moved.append(samples)), moved


def samples_of(piece: bytes) -> list[float]:
    return np.frombuffer(piece, "<f4").tolist()


def test_every_listener_gets_the_voice_and_can_leave(out):
    one, other = out.listen(), out.listen()
    assert not out.is_heard
    next(one), next(other)
    out.send(np.array([0.5, -3.0]))
    assert samples_of(next(one)) == samples_of(next(other)) == [0.5, -1.0]
    one.close()
    assert out.is_heard
    other.close()
    assert not out.is_heard


def test_without_a_voice_a_listener_gets_a_little_silence(out):
    listener = out.listen()
    assert samples_of(next(listener)) == [0.0]
    listener.close()


def test_a_slow_listener_misses_the_oldest_and_holds_up_nobody(out):
    listener = out.listen()
    next(listener)
    for number in range(MOST_WAITING + 5):
        out.send(np.array([number / 100]))
    assert samples_of(next(listener)) == pytest.approx([0.05])
    listener.close()


def test_the_changed_voice_goes_out(path, out):
    voice, _ = path
    listener = out.listen()
    next(listener)
    voice.take(RATE, np.array([0.1, 0.2]))
    assert samples_of(next(listener)) == pytest.approx([0.2, 0.4])
    listener.close()


def test_the_mouth_gets_the_untouched_voice_as_late_as_it_is_heard(path):
    voice, moved = path
    whole = np.random.default_rng(1).uniform(-1, 1, PIECE * 10).astype("f4")
    for piece in np.split(whole, 10):
        voice.take(RATE, piece)
    seen = np.concatenate(moved)
    assert len(seen) == len(whole) - HELD_BACK - 100
    assert np.array_equal(seen, whole[: len(seen)])


def test_another_preset_with_another_delay_loses_nothing(path):
    voice, moved = path
    whole = np.random.default_rng(1).uniform(-1, 1, PIECE * 20).astype("f4")
    for number, piece in enumerate(np.split(whole, 20)):
        if number == 10:
            voice.change(VoiceEffects(pitch=3))
        voice.take(RATE, piece)
    seen = np.concatenate(moved)
    assert len(seen) == len(whole) - HELD_BACK - 700
    assert np.array_equal(seen, whole[: len(seen)])


def test_starting_over_keeps_the_preset(path):
    voice, _ = path
    voice.change(VoiceEffects(pitch=3))
    voice.start_over()
    assert voice._changer.effects == VoiceEffects(pitch=3)
