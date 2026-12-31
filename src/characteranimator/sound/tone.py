"""The colour of a voice: bass, treble, the metal of a robot and the narrow sound of a radio."""

import numpy as np

from characteranimator.sound.effects import VoiceEffects

DESIGN = 8192  # points of the curve that is worked out
FILTER_S = 0.03
BASS_BELOW_HZ, TREBLE_ABOVE_HZ = 220, 3000
RADIO_FROM_HZ, RADIO_TO_HZ = 420, 2900
RADIO_STEEPNESS = 6
RADIO_DEPTH_DB = 60.0
METAL_S, METAL = 0.0034, 0.6  # the length of the tube, and how much it rings
SPEECH_FROM_HZ, SPEECH_FADES_HZ = 90, 600  # where most of a voice's energy is
NOTHING = 1e-5


class Tone:
    def __init__(self, rate: int, effects: VoiceEffects):
        self._rate = rate
        self._length = round(rate * FILTER_S)
        self._heard = np.zeros(self._length - 1)
        self._filter = self._design(effects)
        self._former: np.ndarray | None = None
        self._goes_over = False

    def set(self, effects: VoiceEffects) -> None:
        if not self._goes_over:
            self._former, self._goes_over = self._filter, True
        self._filter = self._design(effects)

    def apply(self, piece: np.ndarray) -> np.ndarray:
        """After a change, one piece goes over from the former tone to the new one."""
        heard = np.concatenate([self._heard, piece])
        self._heard = heard[len(piece) :]
        coloured = self._filtered(heard, self._filter, piece)
        if not self._goes_over:
            return coloured
        former = self._filtered(heard, self._former, piece)
        self._former, self._goes_over = None, False
        return former + (coloured - former) * np.arange(1, len(piece) + 1) / len(piece)

    @staticmethod
    def _filtered(heard: np.ndarray, taps: np.ndarray | None, piece: np.ndarray) -> np.ndarray:
        return piece if taps is None else np.convolve(heard, taps, "valid")

    def _design(self, effects: VoiceEffects) -> np.ndarray | None:
        """None when nothing is to be coloured."""
        if not (effects.bass or effects.treble or effects.robot or effects.radio):
            return None
        hertz = np.fft.rfftfreq(DESIGN, 1 / self._rate)
        strength = _curve(hertz, effects)
        speech = (hertz > SPEECH_FROM_HZ) / (1 + (hertz / SPEECH_FADES_HZ) ** 2)
        strength *= np.sqrt(speech.sum() / (speech @ strength**2))  # as loud as before
        return _shortest_filter(strength)[: self._length]


def _curve(hertz: np.ndarray, effects: VoiceEffects) -> np.ndarray:
    """How strongly each frequency comes through."""
    low = 1 / (1 + (hertz / BASS_BELOW_HZ) ** 2)
    high = 1 - 1 / (1 + (hertz / TREBLE_ABOVE_HZ) ** 2)
    outside = (RADIO_FROM_HZ / np.maximum(hertz, 1)) ** RADIO_STEEPNESS
    outside += (hertz / RADIO_TO_HZ) ** RADIO_STEEPNESS
    muffled = np.minimum(10 * np.log10(1 + outside), RADIO_DEPTH_DB) * min(1, 2 * effects.radio)
    decibels = effects.bass * low + effects.treble * high - muffled
    ring = METAL * effects.robot * np.exp(-2j * np.pi * hertz * METAL_S)
    return 10 ** (decibels / 20) / np.abs(1 - ring)


def _shortest_filter(strength: np.ndarray) -> np.ndarray:
    """The filter with this curve that answers at once (minimum phase, through the cepstrum)."""
    cepstrum = np.fft.irfft(np.log(np.maximum(strength, NOTHING)))
    half = len(cepstrum) // 2
    cepstrum[1:half] *= 2
    cepstrum[half + 1 :] = 0
    return np.fft.irfft(np.exp(np.fft.rfft(cepstrum)))
