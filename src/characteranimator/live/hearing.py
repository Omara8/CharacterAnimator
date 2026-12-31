"""Listens to a voice as it arrives: how loud it is, which mouth fits it, and where it leans.

There are no words to go by, so the mouth follows the sound itself. A hiss shows the teeth, a dark
vowel rounds the lips and a bright one widens them.
"""

from dataclasses import dataclass

import numpy as np

WINDOW_S = 0.046  # the newest bit of sound that is looked at
LOUD_IN_S, LOUD_OUT_S = 0.4, 12.0  # how fast it gets used to a louder and to a softer voice
MISSED_OUT_S = 3.0  # the same for a voice that a loud noise before it made too soft to notice
# While nobody speaks it hardly forgets the voice. Otherwise soft sounds, such as what leaks from
# headphones into the microphone, would soon be taken for a soft voice.
QUIET_OUT_S = 600.0
USUAL_VOICE = 0.035  # of full scale: what it expects before anyone has spoken
QUIETEST_VOICE = 0.012  # of full scale: softer than this is taken for the room
CLOSED_BELOW = 0.13
LOW, MIDDLE, HISS = (150, 850), (850, 3200), (4200, 9000)  # hertz
HISSING = 0.5  # share of the sound that must be hiss
DARK, BRIGHT = 0.10, 0.42  # share of the middle band in "oo" and in "ee"
STRESS_RISE, STRESS_LEVEL, STRESS_GAP_S = 0.30, 0.62, 1.1
SLOW_S = 0.35


@dataclass(frozen=True)
class Heard:
    level: float  # 0 to 1, compared with this speaker's own loud voice
    mouth: dict[str, float]  # mouth letter -> how much of it; the shares add up to 1
    is_stressed: bool  # the speaker leans on something right now


SILENCE = Heard(0.0, {"X": 1.0}, False)


class Ear:
    """Call `listen` once per frame with the sound that came in since the last call."""

    def __init__(self, rate: int, fps: int):
        self._rate, self._fps = rate, fps
        size = round(WINDOW_S * rate)
        self._latest = np.zeros(size)
        self._window = np.hanning(size)
        self._pitches = np.fft.rfftfreq(size, 1 / rate)
        self._loud = USUAL_VOICE
        self._usual = 0.0
        self._since_stress = STRESS_GAP_S

    def listen(self, samples: np.ndarray) -> Heard:
        size = len(self._latest)
        self._latest = np.concatenate([self._latest, samples])[-size:]
        level = self._level()
        stressed = self._is_stressed(level)
        if level < CLOSED_BELOW:
            return Heard(level, SILENCE.mouth, stressed)
        return Heard(level, self._mouth(level), stressed)

    def _level(self) -> float:
        strength = float(np.sqrt(np.mean(self._latest**2)))
        seconds = LOUD_IN_S if strength > self._loud else self._forgets_in(strength)
        self._loud += (strength - self._loud) * (1 - np.exp(-1 / self._fps / seconds))
        self._loud = max(self._loud, QUIETEST_VOICE)
        return _loudness(strength, self._loud)

    def _forgets_in(self, strength: float) -> float:
        """How slowly it gets used to a sound that is softer than the voice so far."""
        if _loudness(strength, self._loud) >= CLOSED_BELOW:
            return LOUD_OUT_S
        return MISSED_OUT_S if strength >= QUIETEST_VOICE else QUIET_OUT_S

    def _is_stressed(self, level: float) -> bool:
        self._since_stress += 1 / self._fps
        rise = level - self._usual
        self._usual += rise * (1 - np.exp(-1 / self._fps / SLOW_S))
        stressed = rise > STRESS_RISE and level > STRESS_LEVEL and self._since_stress > STRESS_GAP_S
        if stressed:
            self._since_stress = 0.0
        return stressed

    def _mouth(self, level: float) -> dict[str, float]:
        power = np.abs(np.fft.rfft(self._latest * self._window)) ** 2
        low, middle, hiss = (
            float(power[(self._pitches >= start) & (self._pitches < end)].sum())
            for start, end in (LOW, MIDDLE, HISS)
        )
        if hiss > HISSING * (low + middle + hiss):
            return {"B": 1.0}
        brightness = np.sqrt(middle / max(low + middle, 1e-12))
        bright = float(np.clip((brightness - DARK) / (BRIGHT - DARK), 0, 1))
        wide = float(np.clip((level - CLOSED_BELOW) / 0.5, 0, 1))
        return {
            "E": wide * max(0.0, 1 - 2 * bright),
            "D": wide * (1 - abs(2 * bright - 1)),
            "C": wide * max(0.0, 2 * bright - 1),
            "F": (1 - wide) * (1 - bright),
            "B": (1 - wide) * bright,
        }


def _loudness(strength: float, loud: float) -> float:
    return min(1.0, 0.8 * strength / loud)
