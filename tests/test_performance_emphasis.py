from itertools import pairwise

import numpy as np

from characteranimator.performance.emphasis import (
    SHORTEST_GAP_S,
    nods_and_brows,
    pulse,
    stressed_times,
)
from spoken import speech_of

TEXT = "The quick brown fox jumps over the lazy dog, and then the dog wakes up again."


def test_a_pulse_rises_to_one_and_dies_away():
    shape = pulse(np.array([0.9, 1.1, 1.2, 1.5, 2.0]), at=1.0, rise=0.2, fall=0.4)
    assert shape[0] == 0
    assert 0 < shape[1] < 1
    assert shape[2] == 1
    assert 0 < shape[3] < 1
    assert shape[4] < 1e-9


def test_stressed_words_are_spread_out():
    speech = speech_of(TEXT)
    times = stressed_times(speech)
    assert times
    assert all(b - a > SHORTEST_GAP_S for a, b in pairwise(times))
    assert set(times) <= {word.start for word in speech.words}


def test_nods_and_brows_come_with_the_stressed_words_only():
    speech = speech_of(TEXT)
    time = np.arange(round(speech.duration * speech.fps)) / speech.fps
    nod, brow = nods_and_brows(speech, time, np.random.default_rng(0))
    assert nod.max() > 0.5
    assert brow.max() > 0.5
    assert nod[time < stressed_times(speech)[0] - 0.2].max() < 1e-9
