"""The length of a sound, and how loud it is from beginning to end."""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile

PARTS = 200  # how many values describe the loudness of a whole file


@dataclass(frozen=True)
class SoundShape:
    seconds: float
    loudness: tuple[float, ...]  # from 0 to 1, where 1 is the loudest part of this file


def sound_seconds(sound: Path) -> float | None:
    """None when the file cannot be read as sound."""
    try:
        return soundfile.info(sound).duration
    except (OSError, soundfile.LibsndfileError):
        return None


def shape_of(file: Path) -> SoundShape | None:
    """None when the file cannot be read as sound."""
    try:
        with soundfile.SoundFile(file) as sound:
            blocks = sound.blocks(_part_size(sound.frames), dtype="float32", always_2d=True)
            loudness = _loudness(blocks)
            seconds = sound.frames / sound.samplerate
    except (OSError, soundfile.LibsndfileError):
        return None
    return SoundShape(seconds, loudness)


def loudness_of(samples: np.ndarray) -> tuple[float, ...]:
    """The same for one channel of sound that was read already."""
    size = _part_size(len(samples))
    return _loudness(samples[start : start + size] for start in range(0, len(samples), size))


def _part_size(length: int) -> int:
    return max(1, -(-length // PARTS))


def _loudness(parts: Iterable[np.ndarray]) -> tuple[float, ...]:
    values = np.array([np.sqrt(np.mean(part**2)) for part in parts if len(part)])
    return tuple((values / (values.max(initial=0) or 1)).tolist())
