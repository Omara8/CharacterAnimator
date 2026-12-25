"""The app's own voice engine. It needs no other program, and starts when there is text to speak."""

import base64
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import Lock, Timer, local

import numpy as np

from characteranimator.ai_folder import AiFolder
from characteranimator.voices.engine import (
    Speech,
    Voice,
    VoiceEngine,
    VoiceError,
    VoiceModel,
    VoiceProgramNotRunning,
    VoiceRequest,
)
from characteranimator.voices.speaking_models import speaking_models
from characteranimator.voices.speaking_process import SpeakingProcess
from characteranimator.voices.spoken_text import spoken_text

# The first start after the PC was switched on can take minutes; later ones take seconds.
START_SECONDS = 900
WAIT_SECONDS = 0.2  # how often someone who waits for a turn looks for a wish to stop
SPEAK_SECONDS = 1500  # one sentence, on a PC without a graphics card
# The same number every time, so that running again gives the same take.
SEED = 7
MOST_LINES = 8  # sent to the engine at a time
STEPS = 64  # the model's best quality; fewer is quicker and rougher
FIX_NOT_FOUND = (
    "Download the voice engine in Settings, under Models, or choose the folder that has it. "
    "Your own recording works without it"
)
FIX_MEMORY = "Close other programs that use the graphics card, then try again"


class OwnEngine(VoiceEngine):
    """Several parts of the app may use it at once. They take turns with one running engine."""

    def __init__(self, start: Callable[[AiFolder, str], SpeakingProcess] = SpeakingProcess):
        self._start = start
        self._user = local()  # `log` and `check_stop` of whoever uses it in this thread
        self._lock = Lock()  # guards the next three, and is never held for long
        self._users = 0
        self._folder: AiFolder | None = None
        self._stop_later: Timer | None = None
        # Held while the engine works. Without a user nobody works, so then it may be stopped.
        self._turn = Lock()
        self._process: SpeakingProcess | None = None
        self._model = ""  # the one the process has loaded

    @contextmanager
    def awake(
        self,
        folder: AiFolder,
        log: Callable[[str], None],
        check_stop: Callable[[], None] = lambda: None,
        linger: float = 0,
    ) -> Iterator[None]:
        self._enter(folder)
        self._user.log, self._user.check_stop = log, check_stop
        try:
            yield
        finally:
            self._leave(linger)

    def list_models(self) -> list[VoiceModel]:
        return speaking_models(self._folder)

    def list_voices(self) -> list[Voice]:
        """None: a voice is copied from a sound file."""
        return []

    def speak(self, text: str, request: VoiceRequest) -> Speech:
        return next(self.speak_lines([text], request))

    def speak_lines(self, lines: list[str], request: VoiceRequest) -> Iterator[Speech]:
        """As many at the same time as the model and the free memory allow."""
        rest = list(lines)
        while rest:
            sounds = self._speak_some(rest, request)
            del rest[: len(sounds)]
            yield from sounds

    def _speak_some(self, lines: list[str], request: VoiceRequest) -> list[Speech]:
        """The first of these lines: at least one."""
        with self._my_turn():
            answer = self._ask(
                request.model,
                {
                    "texts": [spoken_text(line, request.language) for line in lines[:MOST_LINES]],
                    "language": request.language,
                    "speed": request.speed,
                    "sample": str(request.sample),
                    "sample_text": request.sample_text,
                    "seed": SEED,
                    "steps": STEPS,
                },
            )
        return [
            Speech(np.frombuffer(base64.b64decode(sound), "<f4"), answer["sample_rate"])
            for sound in answer["sounds"]
        ]

    @contextmanager
    def _my_turn(self) -> Iterator[None]:
        while not self._turn.acquire(timeout=WAIT_SECONDS):
            self._user.check_stop()
        try:
            yield
        finally:
            self._turn.release()

    def _ask(self, model: str, request: dict) -> dict:
        try:
            self._load(model)
            self._process.send(request)
            answer = self._process.answer(self._user.check_stop, SPEAK_SECONDS)
        except BaseException:
            self._stop()  # its answer may still come, and would be taken for the next one
            raise
        return self._checked(answer)

    def _load(self, model: str) -> None:
        if self._process and (self._process.has_ended() or self._model != model):
            self._stop()
        if self._process:
            return
        self._user.log("voice: starting the voice engine. The first time can take a few minutes")
        self._process, self._model = self._start(self._folder, model), model
        ready = self._checked(self._process.answer(self._user.check_stop, START_SECONDS))["ready"]
        self._user.log(f"voice: the voice engine runs on the {ready}")

    def _enter(self, folder: AiFolder) -> None:
        if not folder.has_engine:
            raise VoiceProgramNotRunning(
                f"There is no voice engine in {folder.path}", FIX_NOT_FOUND
            )
        with self._lock:
            if self._stop_later:
                self._stop_later.cancel()
                self._stop_later = None
            if folder != self._folder:
                if self._users:
                    raise VoiceError("The voice engine is busy", "Wait until it is done")
                self._stop()
                self._folder = folder
            self._users += 1

    def _leave(self, linger: float) -> None:
        with self._lock:
            self._users -= 1
            if self._users or not self._process:
                return
            if not linger:
                self._stop()
                return
            self._stop_later = Timer(linger, self.stop_unused)
            self._stop_later.daemon = True
            self._stop_later.start()

    def stop_unused(self) -> None:
        """Ends an engine that only waits for its next user, so that its files are free."""
        with self._lock:
            if not self._users:
                self._stop()

    def _stop(self) -> None:
        if self._process:
            self._process.stop()
            self._process = None

    def _checked(self, answer: dict) -> dict:
        if "error" not in answer:
            return answer
        problem = answer["error"]
        lacks_memory = "memory" in problem.casefold()
        fix = FIX_MEMORY if lacks_memory else f"Try again, or look in {self._process.log_file}"
        raise VoiceError(f"The voice engine could not do it: {problem}", fix)


# One for the whole app, because two would not fit in the graphics memory.
SHARED_ENGINE = OwnEngine()
