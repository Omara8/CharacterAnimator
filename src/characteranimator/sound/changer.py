"""Changes a voice while it is spoken, or a whole recording. Plain sound processing, no AI."""

from collections.abc import Callable

import numpy as np

from characteranimator.sound.colour import Buzz, Loudspeaker, hold_back
from characteranimator.sound.effects import VoiceEffects
from characteranimator.sound.gate import Gate
from characteranimator.sound.glide import Glide
from characteranimator.sound.level import USUAL_LOUDNESS, Level, level_recording
from characteranimator.sound.pitch import WORKING_RATE
from characteranimator.sound.rumble import RumbleCut
from characteranimator.sound.shifter import Shifter
from characteranimator.sound.space import Echo, Room
from characteranimator.sound.tone import Tone

PIECE_S = 0.005
LOOK_AHEAD_S = 0.033  # what the pitch needs to know of the sound that comes next
FADE_OUT_S = 0.01
PIECES_AT_ONCE = 200  # of a recording, between two reports of the progress


class VoiceChanger:
    """Takes a voice in pieces of any size and gives back as many samples each time.

    They come `delay` samples late, about 40 milliseconds, whatever the effects are.
    """

    def __init__(self, rate: int, effects: VoiceEffects, loudness: float | None = USUAL_LOUDNESS):
        """A changed voice is brought to `loudness`, in LUFS. None leaves it as it comes out."""
        step = max(1, round(rate / WORKING_RATE))
        self._piece = step * max(1, round(rate * PIECE_S / step))
        look_ahead = round(rate * LOOK_AHEAD_S)
        self.delay = look_ahead + self._piece
        self._waiting = np.zeros(0)
        self._ready = np.zeros(self._piece)
        self._rumble = RumbleCut(rate, self._piece)
        self._gate = Gate(rate, self._piece, look_ahead)
        self._shifter = Shifter(rate, self._piece, look_ahead)
        self._shifted = Glide(float(_moves_the_pitch(effects)))
        self._changed = Glide(float(not effects.change_nothing))
        self._buzz = Buzz(rate, effects.robot)
        self._tone = Tone(rate, effects)
        self._loudspeaker = Loudspeaker(effects.radio)
        self._echo = Echo(rate, effects.echo)
        self._room = Room(rate, effects.room)
        self._level = None if loudness is None else Level(rate, self._piece, loudness)
        self._effects = effects
        self._tell_all()

    def change(self, effects: VoiceEffects) -> None:
        """Go over to other effects within a few hundredths of a second."""
        if effects == self._effects:
            return
        self._effects = effects
        self._tone.set(effects)
        if self._level:
            self._level.start_again()
        self._tell_all()

    def process(self, samples: np.ndarray) -> np.ndarray:
        """`samples` are one channel, from -1 to 1."""
        waiting = np.concatenate([self._waiting, samples])
        whole = len(waiting) - len(waiting) % self._piece
        self._waiting = waiting[whole:]
        made = [self._next(waiting[at : at + self._piece]) for at in range(0, whole, self._piece)]
        ready = np.concatenate([self._ready, *made])
        self._ready = ready[len(samples) :]
        return ready[: len(samples)].astype(np.float32)

    def _tell_all(self) -> None:
        effects = self._effects
        self._gate.set(effects.quiet_background)
        self._shifter.set(effects.pitch, effects.size, effects.robot, effects.gravel)
        self._buzz.set(effects.robot)
        self._loudspeaker.set(effects.radio)
        self._echo.set(effects.echo)
        self._room.set(effects.room)

    def _next(self, piece: np.ndarray) -> np.ndarray:
        changed = self._changed.toward(float(not self._effects.change_nothing), len(piece))
        piece = piece + changed * (self._rumble.apply(piece) - piece)
        self._gate.listen(piece)
        voice = self._gate.apply(self._shift(piece))
        for effect in (self._buzz, self._tone, self._loudspeaker, self._echo, self._room):
            voice = effect.apply(voice)
        louder = voice
        if self._level:
            self._level.listen(piece)
            louder = self._level.apply(voice)
        if not self._changed.value:
            return voice
        return voice + changed * (hold_back(louder) - voice)

    def _shift(self, piece: np.ndarray) -> np.ndarray:
        """The shifter only works while it is needed, and is faded in and out."""
        target = float(_moves_the_pitch(self._effects))
        if target and not self._shifted.value:
            self._shifter.start()
        untouched = self._shifter.listen(piece)
        if not target and not self._shifted.value:
            return untouched
        share = self._shifted.toward(target, len(piece))
        return untouched + share * (self._shifter.make(len(piece)) - untouched)


def change_voice(
    samples: np.ndarray,
    rate: int,
    effects: VoiceEffects,
    on_progress: Callable[[float], None] | None = None,
    loudness: float = USUAL_LOUDNESS,
) -> np.ndarray:
    """A whole recording of one channel, just as long and with every word at the same time.

    It gets `loudness`, in LUFS, or keeps its own when that is higher.
    `on_progress` is told how much is done, 0 to 1, and may raise to stop.
    """
    if effects.change_nothing or not len(samples):
        return np.array(samples, np.float32)
    changer = VoiceChanger(rate, effects, loudness=None)
    late = np.concatenate([samples, np.zeros(changer.delay, np.float32)])
    at_once = PIECES_AT_ONCE * round(rate * PIECE_S)
    made = []
    for at in range(0, len(late), at_once):
        made.append(changer.process(late[at : at + at_once]))
        if on_progress:
            on_progress(min(1.0, (at + at_once) / len(late)))
    changed = np.concatenate(made)[changer.delay :]
    piece = round(rate * PIECE_S)
    changed = hold_back(level_recording(changed, samples, rate, piece, loudness))
    changed = changed.astype(np.float32)
    fade = min(len(changed), round(rate * FADE_OUT_S))
    changed[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
    return changed


def _moves_the_pitch(effects: VoiceEffects) -> bool:
    return bool(effects.pitch or effects.size or effects.robot or effects.gravel)
