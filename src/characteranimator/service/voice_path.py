"""The way of the user's voice: changed and out to other programs, and untouched to the mouth."""

from collections.abc import Callable

import numpy as np

from characteranimator.service.voice_out import BEHIND_PICTURE_S, RATE, VoiceOut
from characteranimator.sound.changer import VoiceChanger
from characteranimator.sound.effects import VoiceEffects


class VoicePath:
    def __init__(self, out: VoiceOut, move_mouth: Callable[[int, np.ndarray], None]):
        """`move_mouth` gets the untouched voice, as late as the changed one reaches a stream."""
        self._out, self._move_mouth = out, move_mouth
        self._effects = VoiceEffects()
        self.start_over()

    def start_over(self) -> None:
        """Forgets the sound so far, for example its echo."""
        self._changer = VoiceChanger(RATE, self._effects)
        self._held = np.zeros(0, np.float32)

    def change(self, effects: VoiceEffects) -> None:
        self._effects = effects
        self._changer.change(effects)

    def take(self, rate: int, samples: np.ndarray) -> None:
        """The next piece of any size, always at `RATE`."""
        voice = samples.astype(np.float32)
        self._out.send(self._changer.process(voice))
        self._held = np.concatenate([self._held, voice])
        behind = self._changer.delay + round(BEHIND_PICTURE_S * rate)
        due = len(self._held) - behind
        if due > 0:
            self._move_mouth(rate, self._held[:due])
            self._held = self._held[due:]
