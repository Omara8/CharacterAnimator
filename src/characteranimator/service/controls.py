"""Hands wishes from other threads to the one thread in which the character lives."""

from collections.abc import Callable, Iterator
from concurrent.futures import Future
from threading import Lock

from PySide6.QtCore import QObject, Qt, Signal

from characteranimator.service.client import LiveChoices, LiveState, Pixels
from characteranimator.service.engine import LiveEngine

PATIENCE_S = 25  # loading a large character takes a while


class LiveControls(QObject):
    """Same methods as LiveClient. Each waits until the wish is done, and raises its AppError."""

    _wanted = Signal(object, object)

    def __init__(self, engine: LiveEngine):
        super().__init__()
        self._engine, self._loading = engine, Lock()
        self._wanted.connect(self._do, Qt.ConnectionType.QueuedConnection)

    def state(self) -> LiveState:
        """Answers at once, even while a character is being loaded."""
        return self._engine.state

    def choices(self) -> LiveChoices:
        return self._ask(self._engine.choices)

    def play(self, move: str) -> None:
        self._ask(lambda: self._engine.play(move))

    def set_mood(self, mood: str) -> None:
        self._ask(lambda: self._engine.set_mood(mood))

    def use_character(self, character_id: str) -> None:
        """Loads it in the caller's thread. Of two callers the last one wins."""
        with self._loading:
            character = self._engine.load(character_id)
            self._ask(lambda: self._engine.bring_on(character))

    def listen(self, to: str, name: str | None) -> None:
        self._ask(lambda: self._engine.listen(to, name))

    def use_preset(self, preset_id: str) -> None:
        self._ask(lambda: self._engine.use_preset(preset_id))

    def mute(self, muted: bool) -> None:
        self._ask(lambda: self._engine.mute(muted))

    def voice(self) -> Iterator[bytes]:
        """What `VoiceOut.listen` gives. The caller waits for each piece in its own thread."""
        return self._engine.voice_out.listen()

    def watch(self, to: str, name: str | None = None) -> None:
        self._ask(lambda: self._engine.watch(to, name))

    def follow_face(self, mirror: bool, strength: float) -> None:
        self._ask(lambda: self._engine.follow_face(mirror, strength))

    def look_straight(self) -> None:
        self._ask(self._engine.look_straight)

    def change_view(self, /, **changes: object) -> None:
        self._ask(lambda: self._engine.change_view(changes))

    def camera_picture(self) -> bytes | None:
        """Answers at once, like `state`."""
        return self._engine.camera_picture

    def preview(self) -> Pixels | None:
        """The rows are put in order in the caller's thread, so the character hardly waits."""
        small = self._ask(self._engine.small_picture)
        return Pixels(*small.size, small.tobytes()) if small else None

    def set_ground(self, name: str) -> None:
        self._ask(lambda: self._engine.set_ground(name))

    def show(self, shown: bool) -> None:
        self._ask(lambda: self._engine.show(shown))

    def quit(self) -> None:
        """Does not wait: nobody is left to answer."""
        self._wanted.emit(Future(), self._engine.quit)

    def _ask[Answer](self, wish: Callable[[], Answer]) -> Answer:
        answer: Future[Answer] = Future()
        self._wanted.emit(answer, wish)
        try:
            return answer.result(PATIENCE_S)
        except TimeoutError:
            answer.cancel()
            raise

    def _do(self, answer: Future, wish: Callable[[], object]) -> None:
        if not answer.set_running_or_notify_cancel():
            return
        try:
            answer.set_result(wish())
        except Exception as error:
            answer.set_exception(error)
