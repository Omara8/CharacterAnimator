"""Puts the separately spoken lines of a conversation where they belong in the sound of a layer."""

from collections.abc import Iterable
from pathlib import Path

import numpy as np
import soundfile

from characteranimator.app.errors import AppError
from characteranimator.app.turns import Slot
from characteranimator.transcribing.silence import Span, measure_level
from characteranimator.voices.conversion import SAMPLE_RATE

KEPT_EDGE_S = 0.04  # of the quiet around the words, so that soft first sounds stay


def read_spoken_part(sound: Path) -> np.ndarray:
    """A spoken line, at `SAMPLE_RATE`, without the silence before and after its words."""
    channels, _ = soundfile.read(sound, dtype="float32", always_2d=True)
    samples = channels.mean(axis=1)
    level = measure_level(samples, SAMPLE_RATE)
    words = level.sound_within(Span(0.0, level.duration))
    if words is None:
        raise AppError(
            "One of the lines was spoken without a sound", "Change its words a little and try again"
        )
    kept = Span(max(0.0, words.start - KEPT_EDGE_S), words.end + KEPT_EDGE_S)
    return kept.cut(samples, SAMPLE_RATE)


def lay_out(lines: Iterable[tuple[Slot, np.ndarray]], seconds: float) -> np.ndarray:
    """One track of this length with every line in its slot, and silence everywhere else."""
    track = np.zeros(_samples(seconds), dtype=np.float32)
    for slot, sound in lines:
        heard = _until_cut(sound, slot)
        start = _samples(slot.start)
        track[start : start + len(heard)] += heard
    return track


def _until_cut(sound: np.ndarray, slot: Slot) -> np.ndarray:
    """The part of a line that is heard, fading out when somebody cuts it off."""
    if slot.fades_from is None:
        return sound
    loud, whole = _samples(slot.fades_from - slot.start), _samples(slot.end - slot.start)
    fade = np.linspace(1, 0, whole - loud, dtype=np.float32)
    envelope = np.concatenate([np.ones(loud, dtype=np.float32), fade])
    heard = sound[:whole]
    return heard * envelope[: len(heard)]


def _samples(seconds: float) -> int:
    return round(seconds * SAMPLE_RATE)
