"""Follows how high a voice is, and where each of its vibrations lies."""

from collections import deque

import numpy as np

from characteranimator.sound.history import History

WORKING_RATE = 12000  # high enough to tell one vibration from the next
LOWEST_HZ, HIGHEST_HZ = 65, 500
WINDOW_S = 0.025
REMEMBERED_S = 0.12
VOICED_FROM = 0.55  # how alike two neighbouring vibrations are, 1 at most
NEARLY_BEST = 0.88  # a shorter period this good wins, or the voice would seem an octave lower
QUIET = 1e-9  # energy per sample
SEARCH = 0.2  # how far a vibration may lie from where it is expected, in periods
PULL_TO_LOUDEST = 0.15  # keeps the marks at the loud start of each vibration


class PitchTracker:
    """Positions and periods are in samples of the original sound."""

    def __init__(self, rate: int):
        self.step = max(1, round(rate / WORKING_RATE))
        self._smooth = np.hanning(2 * self.step + 3)[1:-1]
        self._smooth /= self._smooth.sum()
        self._rate = rate / self.step
        self._sound = History(round(self._rate * REMEMBERED_S))
        self._tail = np.zeros(len(self._smooth) - 1)
        self._shortest = int(self._rate / HIGHEST_HZ)
        self._longest = int(self._rate / LOWEST_HZ)
        self._window = round(self._rate * WINDOW_S)
        self._found: deque[tuple[float, float]] = deque(maxlen=16)  # position, period or 0

    def add(self, piece: np.ndarray) -> None:
        """The length of `piece` must be a multiple of `step`."""
        joined = np.concatenate([self._tail, piece])
        self._tail = joined[len(piece) :]
        # Each kept sample is the middle of its smoothing, `step` samples before the newest one.
        self._sound.add(np.convolve(joined, self._smooth, "valid")[self.step - 1 :: self.step])
        middle = self._sound.end - (self._window + self._longest) / 2
        self._found.append((self._original(middle), self._period() * self.step))

    def period_at(self, position: float) -> float:
        """0 where there is no clear pitch, as in an s or in silence."""
        if not self._found:
            return 0.0
        return min(self._found, key=lambda found: abs(found[0] - position))[1]

    def loudest_near(self, position: float, period: float) -> float:
        """The loudest place within half a period."""
        centre, half = self._working(position), period / self.step / 2
        first = max(0, int(centre - half))
        loudness = self._loudness(first, int(centre + half) + 1, half)
        if not len(loudness):
            return position
        return self._original(self._sound.start + first + int(np.argmax(loudness)))

    def next_mark(self, mark: float, period: float) -> float | None:
        """The same place one vibration later; None while that is not completely heard."""
        length = max(8, round(period / self.step))
        reach = max(2, round(SEARCH * length))
        begins = round(self._working(mark) - length / 2)
        first = begins + length - reach
        last = first + 2 * reach + length
        if begins < 0 or last > len(self._sound.samples):
            return None
        pattern = self._sound.samples[begins : begins + length]
        alike = _likeness(self._sound.samples[first:last], pattern)
        loudness = self._loudness(first + length // 2, first + length // 2 + len(alike), length / 2)
        score = alike[: len(loudness)] + PULL_TO_LOUDEST * loudness / (loudness.max() + QUIET)
        return mark + (first - begins + _peak(score, int(np.argmax(score)))) * self.step

    def _period(self) -> float:
        """In working samples; 0 without a clear pitch."""
        heard = self._sound.samples[-(self._window + self._longest) :]
        pattern = heard[: self._window]
        if pattern @ pattern < QUIET * self._window:
            return 0.0
        alike = _likeness(heard, pattern)[self._shortest :]
        best = alike.max()
        if best < VOICED_FROM:
            return 0.0
        inner = alike[1:-1]
        peaks = (inner >= alike[:-2]) & (inner >= alike[2:]) & (inner >= NEARLY_BEST * best)
        places = np.flatnonzero(peaks)
        if not len(places):
            return 0.0
        return self._shortest + _peak(alike, int(places[0]) + 1)

    def _loudness(self, first: int, last: int, half_period: float) -> np.ndarray:
        """The smoothed energy at the working samples from `first` to `last`."""
        around = max(1, int(half_period / 4))
        part = self._sound.samples[max(0, first - around) : last + around]
        energy = np.convolve(part * part, np.hanning(2 * around + 3)[1:-1], "same")
        begins = first - max(0, first - around)
        return energy[begins : begins + last - first]

    def _working(self, position: float) -> float:
        """The place of an original position in the remembered working samples."""
        return (position + 1) / self.step - self._sound.start

    def _original(self, working: float) -> float:
        """The original position of a working position."""
        return working * self.step - 1


def _likeness(sound: np.ndarray, pattern: np.ndarray) -> np.ndarray:
    """How alike `pattern` is to `sound` at each shift: 1 for the same shape, 0 for none."""
    products = np.correlate(sound, pattern, "valid")
    sums = np.concatenate([[0.0], np.cumsum(sound * sound)])
    energy = sums[len(pattern) :] - sums[: -len(pattern)]
    return products / np.sqrt(np.maximum(energy, 0) * (pattern @ pattern) + QUIET)


def _peak(values: np.ndarray, at: int) -> float:
    """The place of a peak between the samples, from its two neighbours."""
    if not 0 < at < len(values) - 1:
        return at
    before, top, after = values[at - 1 : at + 2]
    bend = before - 2 * top + after
    return at if bend >= 0 else at + 0.5 * (before - after) / bend
