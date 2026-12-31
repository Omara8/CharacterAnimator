"""The live character itself: listens, acts and draws at a steady pace. All in one thread."""

import logging
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

import moderngl
import numpy as np
from PIL import Image
from PySide6.QtCore import QObject, Qt, QTimer, Signal

from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.errors import AppError
from characteranimator.app.settings_model import problems_in
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.character_kind import MODEL_FILE, CharacterKind
from characteranimator.config import LiveViewSettings, with_camera_choice
from characteranimator.figure.character import Character, load_character
from characteranimator.figure.glb import ModelError
from characteranimator.figure.view import FigureView
from characteranimator.live.listener import Listener
from characteranimator.live.pace import FPS, Pace
from characteranimator.live.performer import LivePerformer
from characteranimator.performance.moods import CALM, MOODS
from characteranimator.performance.moves import MOVES, move_named
from characteranimator.service.broadcast import HEIGHT, WIDTH, Broadcast
from characteranimator.service.client import (
    CharacterName,
    Listening,
    LiveChoices,
    LiveState,
    Watching,
)
from characteranimator.service.eyes import (
    NO_CAMERA,
    Eyes,
    UsualCamera,
    in_words,
    webcam_names,
)
from characteranimator.service.sounds import (
    LiveSound,
    MicrophoneSound,
    RecordingSound,
    microphone_names,
)
from characteranimator.service.voice_out import VoiceOut
from characteranimator.service.voice_path import VoicePath
from characteranimator.sound.effects import NORMAL

logger = logging.getLogger(__name__)

GROUNDS = {
    "green": (0.0, 1.0, 0.0, 1.0),
    "blue": (0.0, 0.0, 1.0, 1.0),
    "clear": (0.0, 0.0, 0.0, 0.0),
}
NOTHING = Listening("nothing")
SIDES = ("front", "back")  # of a phone
WEAKEST, STRONGEST = 0.3, 2.0  # how far the face of the character follows
SHADOW_SIZE = 2048  # half as fine as in videos, to leave more graphics memory to a game
AGAIN_MS = 3000  # after the microphone was lost
SEE_CHOICES = "Look in the list of choices for every name"


@dataclass(frozen=True)
class Loaded:
    """A character that is ready to come on stage."""

    id: str
    figure: Character
    performer: LivePerformer


@dataclass(frozen=True)
class _OnStage:
    id: str
    performer: LivePerformer
    view: FigureView


class LiveEngine(QObject):
    """Only `state`, `camera_picture`, `load` and `voice_out` may be used from another thread.
    Every wish raises AppError when it is refused."""

    leaving = Signal()
    _voice_failed = Signal(str)

    def __init__(
        self,
        broadcast: Broadcast,
        characters: CharacterLibrary,
        eyes: Eyes,
        presets: PresetLibrary,
        voice_out: VoiceOut,
    ):
        super().__init__()
        self._broadcast, self._characters = broadcast, characters
        self._on_stage: _OnStage | None = None
        self._mood, self._ground = CALM, "clear"
        self._view = LiveViewSettings()
        self._listener, self._level = Listener(FPS), 0.0
        self._listening, self._sound = NOTHING, None
        self._presets, self._preset, self._is_muted = presets, NORMAL, False
        self.voice_out = voice_out
        self._voice = VoicePath(voice_out, self._listener.take)
        # Queued, because a sound cannot be put away while it is passing on a piece.
        self._voice_failed.connect(self._sound_ended, Qt.ConnectionType.QueuedConnection)
        self._again = QTimer(self, singleShot=True, interval=AGAIN_MS)
        self._again.timeout.connect(lambda: self._keep_listening(self._listening))
        self._watching, self._eyes = NO_CAMERA, eyes
        self._had_camera = False
        self._mirror, self._strength = True, 1.0
        self._problems: dict[str, str] = {}  # what it is about -> what is wrong
        self._is_shown = False
        self._pace = Pace(time.perf_counter())
        self._timer = QTimer(self, singleShot=True, timerType=Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._next_picture)

    @property
    def state(self) -> LiveState:
        on_stage = self._on_stage
        return LiveState(
            character=on_stage.id if on_stage else None,
            mood=self._mood,
            listening=self._listening,
            ground=self._ground,
            shown=self._is_shown,
            pictures_per_second=self._pace.pictures_per_second if self._is_shown else 0,
            problem=" ".join(filter(None, (*tuple(self._problems.values()), self._eyes.problem))),
            watching=self._watching,
            sees_face=self._eyes.seen is not None,
            view=self._view.model_dump(),
            preset=self._preset,
            muted=self._is_muted,
            sends_sound=self._sends_sound,
            level=self._level,
        )

    @property
    def _sends_sound(self) -> bool:
        """A recording is only played on the speakers."""
        is_on = self._is_shown and self._sound is not None and not self._is_muted
        return is_on and self._listening.to == "microphone" and self.voice_out.is_heard

    @property
    def camera_picture(self) -> bytes | None:
        return self._eyes.picture

    def small_picture(self) -> Image.Image | None:
        """What other programs receive now, or None while there is nobody to see."""
        if not self._is_shown or self._on_stage is None:
            return None
        return self._broadcast.small_picture()

    def choices(self) -> LiveChoices:
        return LiveChoices(
            moves=(*self._own_moves, *(m.name for m in MOVES if m.name not in self._own_moves)),
            moods=MOODS,
            characters=tuple(
                CharacterName(character.id, character.name)
                for character in self._characters.all()
                if character.kind is CharacterKind.MODEL
            ),
            microphones=tuple(microphone_names()),
            webcams=tuple(webcam_names()),
        )

    def begin(
        self,
        find_character: Callable[[], str],
        find_microphone: Callable[[], str | None],
        find_camera: Callable[[], UsualCamera] = UsualCamera,
        find_view: Callable[[], LiveViewSettings] = LiveViewSettings,
        find_preset: Callable[[], str | None] = lambda: None,
    ) -> None:
        """Goes on air, brings a character on and lets it listen to the microphone, with the usual
        voice preset, and watch through the camera.

        When one of them is missing the service goes on without it, and says why.
        """
        self.show(True)
        with suppress(AppError):  # settings that cannot be read are told about below
            self._view = find_view()
        try:
            self.bring_on(self.load(find_character()))
        except AppError as error:
            self._problems["character"] = _in_words(error)
        try:
            self.use_preset(find_preset() or NORMAL)
        except AppError as error:
            self._problems["preset"] = _in_words(error)
        with suppress(AppError):  # settings that cannot be read are told about above
            self._keep_listening(Listening("microphone", find_microphone()))
        try:
            usual = find_camera()
            self.follow_face(usual.mirror, usual.strength)
            self.watch(usual.watching.to, usual.watching.name)
        except AppError as error:
            self._problems["camera"] = _in_words(error)

    def play(self, move: str) -> None:
        if move_named(move) is None and move.lower() not in self._own_moves:
            raise AppError(f"There is no move called '{move}'", SEE_CHOICES)
        if self._on_stage is None:
            raise AppError("There is no character on stage", "Choose a character first")
        self._on_stage.performer.play(move)

    def set_mood(self, mood: str) -> None:
        if mood not in MOODS:
            raise AppError(f"There is no mood called '{mood}'", SEE_CHOICES)
        self._mood = mood
        if self._on_stage:
            self._on_stage.performer.set_mood(mood)

    def load(self, character_id: str) -> Loaded:
        """The slow part. In another thread the one on stage goes on acting meanwhile."""
        character = self._characters.get(character_id)
        if character.kind is not CharacterKind.MODEL:
            raise AppError(f"{character.name} is a 2D puppet", "Only 3D characters can go live")
        try:
            figure = load_character(character.folder / MODEL_FILE)
        except ModelError as error:
            raise AppError(str(error), error.fix) from error
        except OSError as error:
            raise AppError(
                f"{character.name} could not be opened: {error.strerror}", "Try again"
            ) from error
        return Loaded(character_id, figure, LivePerformer(figure, FPS))

    def bring_on(self, coming: Loaded) -> None:
        """The one on stage stays when the new one cannot be drawn."""
        try:
            view = FigureView(
                self._broadcast.gpu, coming.figure, WIDTH, HEIGHT, shadow_size=SHADOW_SIZE
            )
        except ModelError as error:
            raise AppError(str(error), error.fix) from error
        except moderngl.Error as error:
            raise AppError(
                f"The graphics card cannot draw {coming.id}: {error}", "Choose another character"
            ) from error
        coming.performer.set_mood(self._mood)
        coming.performer.show_view(self._view)
        coming.performer.follow(self._mirror, self._strength)
        self._leave_stage()
        self._on_stage = _OnStage(coming.id, coming.performer, view)
        self._problems.pop("character", None)

    def listen(self, to: str, name: str | None) -> None:
        self._stop_listening()
        self._problems.pop("sound", None)
        if to == NOTHING.to:
            return
        try:
            sound = self._make_sound(to, name)
            sound.mute(self._is_muted)
            if self._is_shown:
                sound.start()
        except AppError as error:
            self._problems["sound"] = _in_words(error)
            raise
        self._sound, self._listening = sound, Listening(to, name)

    def use_preset(self, preset_id: str) -> None:
        """It is read anew, so that asking for the same one again takes over its changes."""
        self._voice.change(self._presets.effects(preset_id))
        self._preset = preset_id
        self._problems.pop("preset", None)

    def mute(self, is_muted: bool) -> None:
        self._is_muted = is_muted
        if self._sound:
            self._sound.mute(is_muted)

    def watch(self, to: str, name: str | None) -> None:
        """Returns at once. What goes wrong with the camera later is told in `state`."""
        watching = _chosen_camera(to, name)
        self._problems.pop("camera", None)
        if watching != self._watching and self._on_stage:
            self._on_stage.performer.forget_camera()
        self._watching = watching
        if self._is_shown:
            self._eyes.watch(watching)

    def follow_face(self, mirror: bool, strength: float) -> None:
        if not WEAKEST <= strength <= STRONGEST:
            raise AppError(
                f"The face cannot follow with a strength of {strength}",
                f"Use a number from {WEAKEST} to {STRONGEST}",
            )
        self._mirror, self._strength = mirror, float(strength)
        if self._on_stage:
            self._on_stage.performer.follow(self._mirror, self._strength)

    def _notice_a_lost_camera(self, performer: LivePerformer) -> None:
        has_camera = self._eyes.is_open
        if self._had_camera and not has_camera:
            performer.forget_camera()
        self._had_camera = has_camera

    def look_straight(self) -> None:
        if self._on_stage is None:
            raise AppError("There is no character on stage", "Choose a character first")
        if self._eyes.seen is None:
            raise AppError("The camera does not see a face", "Look at the camera, then try again")
        self._on_stage.performer.look_straight()

    def change_view(self, changes: dict[str, object]) -> None:
        """Only the named settings change; a blank one goes back to its default."""
        wanted = {
            name: value
            for name, value in {**self._view.model_dump(), **with_camera_choice(changes)}.items()
            if value is not None
        }
        if problems := problems_in(wanted, LiveViewSettings):
            raise AppError("; ".join(problems), "Choose another value")
        self._view = LiveViewSettings.model_validate(wanted)
        if self._on_stage:
            self._on_stage.performer.show_view(self._view)

    def set_ground(self, name: str) -> None:
        if name not in GROUNDS:
            raise AppError(f"There is no ground called '{name}'", "Use green, blue or clear")
        self._ground = name

    def show(self, shown: bool) -> None:
        """While hidden nothing is heard, seen, computed or drawn."""
        if shown == self._is_shown:
            return
        self._is_shown = shown
        if not shown:
            self._timer.stop()
            self._broadcast.stop()
            self._again.stop()
            self._level = 0.0
            self._eyes.watch(NO_CAMERA)
            if self._sound:
                self._sound.stop()
            return
        self._pace = Pace(time.perf_counter())
        self._next_picture()
        self._eyes.watch(self._watching)
        if self._listening != NOTHING:
            self._keep_listening(self._listening)

    def quit(self) -> None:
        self._is_shown = False
        self._timer.stop()
        self._stop_listening()
        self._leave_stage()
        self._broadcast.stop()
        self._eyes.close()
        self.leaving.emit()

    @property
    def _own_moves(self) -> tuple[str, ...]:
        return self._on_stage.performer.own_moves if self._on_stage else ()

    def _leave_stage(self) -> None:
        if self._on_stage:
            leaving, self._on_stage = self._on_stage, None
            leaving.view.release()

    def _make_sound(self, to: str, name: str | None) -> LiveSound:
        if to == "microphone":
            sound = MicrophoneSound(name, self)
            sound.heard.connect(self._take_voice)
            self._voice.start_over()
        elif to != "recording":
            raise AppError(f"It cannot listen to '{to}'", "Use microphone, recording or nothing")
        elif name is None or not Path(name).is_absolute():
            raise AppError("It is not clear which recording to play", "Give its full path")
        else:
            sound = RecordingSound(Path(name), self)
            sound.heard.connect(self._listener.take)
        sound.ended.connect(self._sound_ended)
        return sound

    def _take_voice(self, rate: int, samples: np.ndarray) -> None:
        try:
            self._voice.take(rate, samples)
        except Exception as error:
            logger.exception("The voice failed")
            self._voice_failed.emit(f"The voice stopped: {error}. It starts again by itself")

    def _keep_listening(self, wanted: Listening) -> None:
        """Without its microphone it tries again until that is back or something else is wanted."""
        try:
            self.listen(wanted.to, wanted.name)
        except AppError:  # `listen` keeps what went wrong
            self._try_again_for(wanted)

    def _try_again_for(self, wanted: Listening) -> None:
        if wanted.to == "microphone":
            self._listening = wanted
            self._again.start()

    def _stop_listening(self) -> None:
        self._again.stop()
        if self._sound:
            self._sound.stop()
            self._sound.deleteLater()
        self._listening, self._sound = NOTHING, None

    def _sound_ended(self, why: str) -> None:
        ended = self._listening
        self._stop_listening()
        if why:
            self._problems["sound"] = f"{why}."
            self._try_again_for(ended)

    def _next_picture(self) -> None:
        try:
            self._draw()
        except Exception as error:
            logger.exception("The live character stopped")
            self._leave_stage()
            self._problems["character"] = f"The character stopped: {error}."
        wait = self._pace.wait_after_picture(time.perf_counter())
        self._timer.start(round(wait * 1000))

    def _draw(self) -> None:
        canvas, ground = self._broadcast.canvas, GROUNDS[self._ground]
        heard = self._listener.heard()
        self._level = heard.level
        if self._on_stage:
            self._notice_a_lost_camera(self._on_stage.performer)
            state = self._on_stage.performer.act(heard, self._eyes.seen, self._eyes.body)
            self._on_stage.view.draw(state, canvas, ground, microphone=self._view.microphone_side)
        else:
            canvas.clear(*ground)
        self._broadcast.send()


def _in_words(error: AppError) -> str:
    return in_words(str(error), error.fix)


def _chosen_camera(to: str, name: str | None) -> Watching:
    if to == "nothing":
        return NO_CAMERA
    if to == "phone":
        if name not in (None, *SIDES):
            raise AppError(f"A phone has no camera called '{name}'", "Use front or back")
        return Watching("phone", name or SIDES[0])
    if to != "webcam":
        raise AppError(f"It cannot watch through '{to}'", "Use webcam, phone or nothing")
    name = name or next(iter(webcam_names()), None)
    if name is None:
        raise AppError("There is no webcam", "Connect one, then choose it again")
    return Watching("webcam", name)
