"""Makes a voice higher or lower, and its speaker smaller or larger, without changing the length.

The voice is cut into short grains, one around each vibration of the vocal cords. Laying them closer
together or further apart changes the pitch, and stretching each one changes the size.
"""

import math

import numpy as np

from characteranimator.sound.history import History
from characteranimator.sound.pitch import LOWEST_HZ, PitchTracker

SEMITONES = 12
SIZE_RANGE = 0.55  # octaves between a usual voice and the largest or smallest one
ROBOT_HZ = 130  # the one note of a robot
ONE_NOTE_FROM = 0.8  # how much robot it takes until every word is on that note
NOISE_GRAIN_S = 0.005  # for an s, a breath or silence, which have no pitch
NOISE_SPREAD = 0.25  # uneven grains, because even ones would hum
WEAK_BEAT = 0.55  # rough vocal cords close less firmly every second time
UNEVEN_LOUDNESS, UNEVEN_TIME = 0.25, 0.035  # and never twice in the same way
SEED = 5


class Shifter:
    """The changed voice comes `delay` samples late."""

    def __init__(self, rate: int, piece: int, delay: int):
        self._rate = rate
        self._delay = delay
        self._pitch = PitchTracker(rate)
        longest = rate / LOWEST_HZ
        self._heard = History(round(delay + 4 * longest) + piece)
        self._made = np.zeros(piece + round(4 * longest * 2**SIZE_RANGE))
        self._uneven = np.random.default_rng(SEED)
        self._mark: float | None = None  # the middle of the last grain that had a pitch
        self._faster = self._stretch = 1.0
        self._one_note = 0.0
        self._gravel = 0.0
        self._is_weak_beat = False
        self.set(0, 0, 0, 0)
        self._next = 0.0  # where the middle of the next grain goes
        self._width = rate * NOISE_GRAIN_S  # from its start to its middle, before stretching
        self._next_stretch = self._stretch

    def set(self, semitones: float, size: float, robot: float, gravel: float) -> None:
        self._faster = 2 ** (semitones / SEMITONES)
        self._stretch = 2 ** (size * SIZE_RANGE)
        self._one_note = min(1.0, robot / ONE_NOTE_FROM)
        self._gravel = gravel

    def listen(self, piece: np.ndarray) -> np.ndarray:
        """Takes in the next piece. Returns the untouched voice, just as late as the changed one."""
        self._heard.add(piece)
        self._pitch.add(piece)
        end = len(self._heard.samples) - self._delay
        return self._heard.samples[end - len(piece) : end].copy()

    def start(self) -> None:
        """Begin with the next piece, after a time without `make`."""
        self._made[:] = 0
        self._mark = None
        self._next = float(self._heard.end)

    def make(self, length: int) -> np.ndarray:
        """The changed voice for the piece that was just taken in."""
        while self._next - self._width * self._next_stretch < self._heard.end:
            self._add_grain(self._heard.end - length)
        done = self._made[:length].copy()
        self._made[:-length] = self._made[length:].copy()
        self._made[-length:] = 0
        return done

    def _add_grain(self, made_from: int) -> None:
        """`made_from` is the position of the first sample in `_made`."""
        source, period, spacing = self._choose(self._next - self._delay)
        before, after, stretch = self._width, period, self._next_stretch
        first = max(math.ceil(self._next - before * stretch), made_from)
        last = min(math.floor(self._next + after * stretch), made_from + len(self._made) - 1)
        away = (np.arange(first, last + 1) - self._next) / stretch
        share = np.where(away < 0, away / before, away / after)
        window = 0.5 + 0.5 * np.cos(np.pi * np.clip(share, -1, 1))
        loudness = math.sqrt(spacing / (period * stretch))
        if self._gravel and self._mark is not None:
            rough_loudness, rough_time = self._roughness()
            loudness *= rough_loudness
            spacing *= rough_time
        grain = self._read(source + away) * window * loudness
        self._made[first - made_from : last + 1 - made_from] += grain
        self._next += spacing
        self._width, self._next_stretch = period, self._stretch

    def _roughness(self) -> tuple[float, float]:
        """Factors for the loudness of this vibration and for the time until the next one."""
        self._is_weak_beat = not self._is_weak_beat
        weaker = WEAK_BEAT * self._is_weak_beat + UNEVEN_LOUDNESS * self._uneven.uniform(0, 1)
        time = UNEVEN_TIME * self._uneven.uniform(-1, 1)
        return 1 - self._gravel * weaker, 1 + self._gravel * time

    def _choose(self, wanted: float) -> tuple[float, float, float]:
        """The middle of the grain to take, its period, and the distance to the next grain."""
        period = self._pitch.period_at(wanted)
        if not period:
            self._mark = None
            uneven = 1 + NOISE_SPREAD * self._uneven.uniform(-1, 1)
            period = self._rate * NOISE_GRAIN_S * uneven
            return wanted, period, period
        self._mark = self._mark_near(wanted, period)
        own_note = period / self._faster
        robot_note = self._rate / (ROBOT_HZ * self._faster)
        return self._mark, period, own_note ** (1 - self._one_note) * robot_note**self._one_note

    def _mark_near(self, wanted: float, period: float) -> float:
        mark = self._mark
        if mark is None or wanted - mark > 3 * period:
            return self._pitch.loudest_near(wanted, period)
        while wanted - mark > period / 2:
            following = self._pitch.next_mark(mark, period)
            if following is None or following <= mark:
                break
            mark = following
        return mark

    def _read(self, positions: np.ndarray) -> np.ndarray:
        """The heard sound between its samples, along a smooth curve through four of them."""
        sound = self._heard.samples
        places = np.clip(positions - self._heard.start, 1, len(sound) - 3)
        at = places.astype(np.int64)
        part = places - at
        before, here, there, beyond = sound[at - 1], sound[at], sound[at + 1], sound[at + 2]
        slope, slope_there = 0.5 * (there - before), 0.5 * (beyond - here)
        rise = here - there
        bend = 2 * rise + slope + slope_there
        return ((bend * part - rise - bend - slope) * part + slope) * part + here
