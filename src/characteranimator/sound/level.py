"""Brings a changed voice to the loudness of a good recording, however quiet it was before."""

import numpy as np

from characteranimator.sound.glide import ramp
from characteranimator.sound.rumble import RumbleCut

USUAL_LOUDNESS = -15.0  # LUFS, as finished voices have
MOST_BOOST_DB = 24.0
SHELF_HZ, SHELF_DB, SHELF_S = 1500, 4.0, 0.002  # the ear hears bright sounds as louder
FULL_SCALE_LUFS = -0.691  # of a mean square of 1, as in ITU-R BS.1770
WINDOW_S = 0.4
PIECE_S = 0.005  # what is filtered at once
QUIETEST_VOICE, BELOW_USUAL_DB = -50.0, 10.0  # what is quieter counts as a pause
REMEMBERS_S = 4.0
RISES_PER_S, SINKS_PER_S = 24.0, 60.0  # decibels
HIGHEST_PEAK = 0.9
LETS_GO_S = 0.08


class Meter:
    """How loud somebody speaks, without the pauses. It hears small pieces of equal length."""

    def __init__(self, rate: int, piece: int):
        self._seconds = piece / rate
        self._filter = _shelf(rate)
        self._heard = np.zeros(len(self._filter) - 1)
        self._power = 0.0  # of the last moments
        self._usual = 0.0  # of the voice
        self._known_s = 0.0  # how much voice `_usual` is made of

    @property
    def loudness(self) -> float | None:
        """None until a voice was heard."""
        return _lufs(self._usual) if self._usual else None

    def listen(self, piece: np.ndarray) -> None:
        heard = np.concatenate([self._heard, piece])
        self._heard = heard[len(piece) :]
        power = np.mean(np.convolve(heard, self._filter, "valid") ** 2)
        self._power += (power - self._power) * self._seconds / WINDOW_S
        level = _lufs(self._power)
        usual = self.loudness
        if level < QUIETEST_VOICE or (usual is not None and level < usual - BELOW_USUAL_DB):
            return
        self._known_s = min(self._known_s + self._seconds, REMEMBERS_S)
        if self._known_s < WINDOW_S:  # the first word is only beginning
            self._usual = max(self._usual, self._power)
            return
        self._usual += (self._power - self._usual) * self._seconds / self._known_s

    def start_again(self) -> None:
        """What comes next sounds different: learn it quickly, from what is known so far."""
        self._known_s = min(self._known_s, WINDOW_S)


class Limiter:
    """Turns the voice down for a moment where it would be too loud, so that it stays clean."""

    def __init__(self, rate: int, piece: int):
        self._recovers = 1 - np.exp(-piece / rate / LETS_GO_S)
        self._share = 1.0

    def apply(self, piece: np.ndarray) -> np.ndarray:
        before = self._share
        allowed = HIGHEST_PEAK / max(np.abs(piece).max(initial=0), HIGHEST_PEAK)
        self._share = min(allowed, before + (1 - before) * self._recovers)
        if before == self._share == 1.0:
            return piece
        return piece * ramp(before, self._share, len(piece))


class Level:
    """For a voice that is just being spoken. It never makes one quieter than it was."""

    def __init__(self, rate: int, piece: int, loudness: float):
        self._wanted = loudness
        self._seconds = piece / rate
        self._untouched, self._changed = Meter(rate, piece), Meter(rate, piece)
        self._limiter = Limiter(rate, piece)
        self._boost_db = 0.0

    def listen(self, untouched: np.ndarray) -> None:
        self._untouched.listen(untouched)

    def start_again(self) -> None:
        self._changed.start_again()

    def apply(self, changed: np.ndarray) -> np.ndarray:
        self._changed.listen(changed)
        before = self._boost_db
        wanted = _boost(self._untouched.loudness, self._changed.loudness, self._wanted)
        rise, sink = RISES_PER_S * self._seconds, SINKS_PER_S * self._seconds
        self._boost_db = min(max(wanted, before - sink), before + rise)
        louder = changed * ramp(10 ** (before / 20), 10 ** (self._boost_db / 20), len(changed))
        return self._limiter.apply(louder)


def level_recording(
    changed: np.ndarray, untouched: np.ndarray, rate: int, piece: int, loudness: float
) -> np.ndarray:
    """The whole recording gets the same boost, so that loud and quiet words stay so."""
    before = loudness_of(untouched, rate)
    boost_db = _boost(before, loudness_of(changed, rate), loudness)
    level = _limited(changed * 10 ** (boost_db / 20), rate, piece)
    # Where many peaks were held back, a little is still missing.
    missing_db = _boost(before, loudness_of(level, rate), loudness)
    if missing_db <= 0:
        return level
    boost_db = min(boost_db + missing_db, MOST_BOOST_DB)
    return _limited(changed * 10 ** (boost_db / 20), rate, piece)


def loudness_of(samples: np.ndarray, rate: int) -> float | None:
    """In LUFS, without the pauses. None when there is no voice."""
    window = max(1, round(rate * WINDOW_S))
    padded = np.concatenate([samples, np.zeros(max(0, window - len(samples)))])
    piece = max(1, round(rate * PIECE_S))
    cut = RumbleCut(rate, piece)
    whole = len(padded) - len(padded) % piece
    padded = np.concatenate([cut.apply(padded[at : at + piece]) for at in range(0, whole, piece)])
    power = np.convolve(padded, _shelf(rate))[: len(padded)] ** 2
    summed = np.concatenate([[0.0], np.cumsum(power)])
    starts = np.arange(0, len(padded) - window + 1, max(1, window // 4))
    powers = (summed[starts + window] - summed[starts]) / window
    powers = powers[powers > _power(QUIETEST_VOICE)]
    if not len(powers):
        return None
    return _lufs(powers[powers >= powers.mean() * 10 ** (-BELOW_USUAL_DB / 10)].mean())


def _limited(samples: np.ndarray, rate: int, piece: int) -> np.ndarray:
    limiter = Limiter(rate, piece)
    pieces = [limiter.apply(samples[at : at + piece]) for at in range(0, len(samples), piece)]
    return np.concatenate(pieces)


def _boost(untouched: float | None, changed: float | None, wanted: float) -> float:
    """In decibels."""
    if changed is None:
        return 0.0
    goal = wanted if untouched is None else max(wanted, untouched)
    return min(goal - changed, MOST_BOOST_DB)


def _shelf(rate: int) -> np.ndarray:
    """A short filter that lifts what is above `SHELF_HZ`."""
    hertz = np.fft.rfftfreq(1024, 1 / rate)
    bright = (hertz / SHELF_HZ) ** 4
    strength = np.sqrt((1 + 10 ** (SHELF_DB / 10) * bright) / (1 + bright))
    half = max(1, round(rate * SHELF_S / 2))
    taps = np.roll(np.fft.irfft(strength), half)[: 2 * half + 1]
    return taps * np.hanning(len(taps) + 2)[1:-1]


def _lufs(power: float) -> float:
    return FULL_SCALE_LUFS + 10 * float(np.log10(power + 1e-12))


def _power(lufs: float) -> float:
    return 10 ** ((lufs - FULL_SCALE_LUFS) / 10)
