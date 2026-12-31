"""What happens when a hotkey is pressed: the live character is asked for it."""

import logging
import queue
import threading
from collections.abc import Callable

from characteranimator.app.errors import AppError
from characteranimator.app.hotkey_settings import Action, Hotkey
from characteranimator.app.settings_store import SettingsStore
from characteranimator.config import camera_places
from characteranimator.service.client import LiveClient, LiveState, NotRunning
from characteranimator.sound.effects import NORMAL

logger = logging.getLogger(__name__)
NOTHING, WEBCAM = "nothing", "webcam"


class KeyActions:
    def __init__(self, client: LiveClient, settings: SettingsStore):
        self._client, self._settings = client, settings
        self._ways: dict[Action, Callable[[LiveState, str], None]] = {
            "live": self._start_or_stop,
            "character": self._change_character,
            "face": self._copy_face_or_not,
            "straight": lambda _state, _value: client.look_straight(),
            "mute": lambda state, _value: client.mute(not state.muted),
            "preset": lambda _state, preset: client.use_preset(preset or NORMAL),
            "move": lambda _state, move: client.play(move),
            "mood": lambda _state, mood: client.set_mood(mood),
            "camera": self._go_to_camera,
            "ground": lambda _state, ground: client.set_ground(ground),
        }

    def do(self, hotkey: Hotkey) -> None:
        """While nobody is live, only the key that starts it does something."""
        try:
            state = self._client.state()
        except NotRunning:
            if hotkey.action == "live":
                self._client.start()
            return
        self._ways[hotkey.action](state, hotkey.value or "")

    def _start_or_stop(self, state: LiveState, _value: str) -> None:
        if state.shown:
            self._client.quit()
        else:
            self._client.show(True)

    def _change_character(self, state: LiveState, character: str) -> None:
        """Without an id the next one comes, and after the last one the first."""
        if not character:
            everyone = [one.id for one in self._client.choices().characters]
            if not everyone:
                return
            place = everyone.index(state.character) if state.character in everyone else -1
            character = everyone[(place + 1) % len(everyone)]
        if character != state.character:
            self._client.use_character(character)

    def _copy_face_or_not(self, state: LiveState, _value: str) -> None:
        """Through the camera chosen in the app, or else through the webcam."""
        if state.watching.to != NOTHING:
            self._client.watch(NOTHING)
            return
        chosen = self._settings.effective()
        if chosen.live_camera == "phone":
            self._client.watch("phone", chosen.live_phone_side)
        else:
            self._client.watch(WEBCAM, chosen.live_webcam)

    def _go_to_camera(self, _state: LiveState, name: str) -> None:
        place = camera_places(self._settings.load()).get(name)
        if place is None:
            raise AppError(f"There is no camera called '{name}'", "Choose another one")
        self._client.change_view(**place.model_dump())


class KeyWorker:
    """Does what the keys ask for one after the other, while the keys go on being heard."""

    def __init__(self, do: Callable[[Hotkey], None]):
        self._do = do
        self._line: queue.SimpleQueue[Hotkey] = queue.SimpleQueue()
        self._waiting: set[Hotkey] = set()
        threading.Thread(target=self._work, daemon=True).start()

    def ask(self, hotkey: Hotkey) -> None:
        """Pressing it again before it is done, such as while the character starts, adds nothing."""
        if hotkey not in self._waiting:
            self._waiting.add(hotkey)
            self._line.put(hotkey)

    def _work(self) -> None:
        while True:
            hotkey = self._line.get()
            try:
                self._do(hotkey)
            except Exception:
                logger.exception("The hotkey for %s did nothing", hotkey.action)
            finally:
                self._waiting.discard(hotkey)
