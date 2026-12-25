"""Decides which stretch of the voice is worth reading for words, and when."""

from dataclasses import dataclass

import numpy as np

FIRST_S = 0.5  # of voice before the first reading
STEP_S = 0.45  # of new sound before the same stretch is read again
PAUSE_S = 0.6  # this long without a voice ends a stretch
LONGEST_S = 5.5  # a longer stretch is cut at its quietest place
CUT_WITHIN_S = 1.5  # which is looked for this near to the end
LEAD_S = 0.3  # kept from before the voice, because its first sound is soft
QUIET_WINDOW_S = 0.12


@dataclass(frozen=True)
class Stretch:
    rate: int  # samples per second
    samples: np.ndarray
    is_whole: bool  # the speaker is done with it: no later stretch begins with the same sound


class Attention:
    def __init__(self, fps: int):
        self._fps = fps
        self._start_over(0, np.zeros(0))

    def take(self, rate: int, samples: np.ndarray) -> None:
        if rate != self._rate:
            self._start_over(rate, samples)
        else:
            self._pieces.append(samples)
            self._length += len(samples)

    def notice(self, is_voice: bool) -> None:
        """Call once per picture."""
        if not self._length:  # the voice was there before the first sound was taken
            return
        if is_voice:
            if not self._has_voice:
                self._read_again_at = self._length + round(FIRST_S * self._rate)
            self._has_voice = self._has_new_voice = True
            self._quiet_pictures = 0
            return
        self._quiet_pictures += 1
        if not self._has_voice and self._length > 2 * LEAD_S * self._rate:
            self._start_over(self._rate, self._sound()[-round(LEAD_S * self._rate) :])

    def next_stretch(self) -> Stretch | None:
        """Everything since the last whole stretch, or None when there is too little new in it."""
        if not self._has_voice:
            return None
        if self._quiet_pictures >= PAUSE_S * self._fps:
            return self._finish(self._length)
        if self._length > LONGEST_S * self._rate:
            return self._finish(self._quietest_place())
        if self._length < self._read_again_at or not self._has_new_voice:
            return None
        self._has_new_voice = False
        self._read_again_at = self._length + round(STEP_S * self._rate)
        return Stretch(self._rate, self._sound(), is_whole=False)

    def _start_over(self, rate: int, samples: np.ndarray) -> None:
        self._rate, self._pieces, self._length = rate, [samples], len(samples)
        self._read_again_at = round(FIRST_S * rate)
        self._has_voice = self._has_new_voice = False
        self._quiet_pictures = 0

    def _sound(self) -> np.ndarray:
        self._pieces = [np.concatenate(self._pieces)]
        return self._pieces[0]

    def _finish(self, end: int) -> Stretch:
        rate, sound, goes_on = self._rate, self._sound(), end < self._length
        self._start_over(rate, sound[end:])
        self._has_voice = self._has_new_voice = goes_on
        return Stretch(rate, sound[:end], is_whole=True)

    def _quietest_place(self) -> int:
        window = round(QUIET_WINDOW_S * self._rate)
        first = self._length - round(CUT_WITHIN_S * self._rate)
        ending = self._sound()[first:]
        power = np.convolve(ending**2, np.ones(window), "valid")
        return first + int(np.argmin(power)) + window // 2
