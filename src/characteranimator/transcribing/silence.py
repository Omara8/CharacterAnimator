"""Where a recording is quiet, and how to cut it into pieces there."""

from dataclasses import dataclass

import numpy as np

FRAME_S = 0.01
LEVEL_WINDOW_S = 0.02
CUT_WINDOW_S = 0.4
EDGE_PAD_S = 0.06

LOUD_PERCENTILE = 95
NOISE_PERCENTILE = 5
# Sound is anything above twice the background noise, kept between these fractions of loud speech.
QUIETEST_SOUND = 0.03
LOUDEST_NOISE = 0.2


@dataclass(frozen=True)
class Span:
    """A stretch of the recording, in seconds."""

    start: float
    end: float

    def cut(self, samples: np.ndarray, rate: int) -> np.ndarray:
        return samples[round(self.start * rate) : round(self.end * rate)]


@dataclass(frozen=True)
class SoundLevel:
    """How loud the recording is every `FRAME_S`, and the level above which there is sound."""

    values: np.ndarray
    threshold: float

    @property
    def duration(self) -> float:
        return len(self.values) * FRAME_S

    def sound_within(self, span: Span) -> Span | None:
        """From the first to the last sound inside the span, or None if it is all quiet."""
        first, last = round(span.start / FRAME_S), round(span.end / FRAME_S)
        loud = np.flatnonzero(self.values[first:last] > self.threshold)
        if not len(loud):
            return None
        return Span(float(first + loud[0]) * FRAME_S, float(first + loud[-1] + 1) * FRAME_S)

    def pauses(self, shortest_s: float) -> list[Span]:
        """Every quiet stretch that lasts at least `shortest_s`."""
        quiet = np.concatenate(([False], self.values <= self.threshold, [False]))
        edges = np.flatnonzero(quiet[1:] != quiet[:-1]) * FRAME_S
        return [
            Span(float(start), float(end))
            for start, end in zip(edges[::2], edges[1::2], strict=True)
            if end - start >= shortest_s
        ]


def measure_level(samples: np.ndarray, rate: int) -> SoundLevel:
    window = max(1, round(LEVEL_WINDOW_S * rate))
    energy = np.concatenate(([0.0], np.cumsum(samples.astype(float) ** 2)))
    centres = (np.arange(int(len(samples) / rate / FRAME_S)) + 0.5) * FRAME_S * rate
    first = np.maximum(centres - window / 2, 0).astype(int)
    last = np.minimum(first + window, len(samples))
    values = np.sqrt(np.maximum(energy[last] - energy[first], 0) / window)
    if not len(values):
        return SoundLevel(values, 0.0)
    noise, loud = np.percentile(values, (NOISE_PERCENTILE, LOUD_PERCENTILE))
    return SoundLevel(
        values, float(np.clip(2 * noise, QUIETEST_SOUND * loud, LOUDEST_NOISE * loud))
    )


def split_at_silences(level: SoundLevel, longest_s: float) -> list[Span]:
    """Pieces no longer than `longest_s`, cut where it is quietest, without the quiet around them.

    Music or noise with no real silence is still cut, at its quietest moments.
    """
    edges = [0.0]
    while level.duration - edges[-1] > longest_s:
        edges.append(_quietest_moment(level, edges[-1] + longest_s / 2, edges[-1] + longest_s))
    edges.append(level.duration)
    pieces = []
    for start, end in zip(edges, edges[1:], strict=False):
        sound = level.sound_within(Span(start, end))
        if sound:
            pieces.append(
                Span(max(start, sound.start - EDGE_PAD_S), min(end, sound.end + EDGE_PAD_S))
            )
    return pieces


def _quietest_moment(level: SoundLevel, earliest: float, latest: float) -> float:
    window = round(CUT_WINDOW_S / FRAME_S)
    first, last = round(earliest / FRAME_S), round(latest / FRAME_S)
    averages = np.convolve(level.values[first:last], np.ones(window) / window, "valid")
    return (first + int(np.argmin(averages)) + window // 2) * FRAME_S
