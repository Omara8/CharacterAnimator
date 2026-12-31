"""The hotkeys' own small process. It hears them in every program, with the app closed as well.

It only waits, and loads neither Qt nor graphics, so it costs next to nothing while it does.
"""

import logging
import os
import subprocess
import threading
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future
from typing import Protocol

from characteranimator.app.errors import AppError
from characteranimator.app.hotkey_settings import Hotkey
from characteranimator.app.hotkeys import wanted_keys
from characteranimator.app.key_names import Keys
from characteranimator.app.settings_store import SettingsStore
from characteranimator.config import CONFIG_FILE
from characteranimator.service.client import LiveClient
from characteranimator.service.held_keys import HeldKeys, KeySource
from characteranimator.service.key_actions import KeyActions, KeyWorker
from characteranimator.service.keys_door import ANSWER_S, answer_callers, held_port
from characteranimator.service.keys_windows import WindowsKeys
from characteranimator.service.starting import start_reminder

LOOK_AGAIN_MS = 2000  # for changed settings, and for keys that became free

logger = logging.getLogger(__name__)


class PressedKeys(KeySource, Protocol):
    def next_pressed(self, wait_ms: int) -> Keys | None: ...
    def wake(self) -> None: ...


def listen_to_keys() -> None:
    """Returns when hotkeys are turned off, or at once when another one listens already."""
    held = held_port()
    if held is None:
        return
    settings = SettingsStore(CONFIG_FILE)
    worker = KeyWorker(KeyActions(LiveClient(), settings).do)
    listener = KeyListener(WindowsKeys(), settings, worker.ask, ReminderSwitch())
    threading.Thread(target=answer_callers, args=(held, listener), daemon=True).start()
    listener.run(held.close)


class ReminderSwitch:
    """The slim list at the side of the screen, a process that only lives while it is shown."""

    def __init__(self, start: Callable[[], subprocess.Popen] = start_reminder):
        self._start = start
        self._process: subprocess.Popen | None = None

    def press(self) -> None:
        if self._process and self._process.poll() is None:
            self.close()
            return
        try:
            self._process = self._start()
        except AppError:
            logger.exception("The list of hotkeys could not be shown")

    def close(self) -> None:
        if self._process:
            self._process.terminate()  # it only shows something, so there is nothing to save
            self._process = None


class KeyListener:
    """`run` belongs to the thread that made the keys; everything else may come from others."""

    def __init__(
        self,
        source: PressedKeys,
        settings: SettingsStore,
        ask: Callable[[Hotkey], object],
        reminder: ReminderSwitch,
    ):
        self._source, self._settings = source, settings
        self._ask, self._reminder = ask, reminder
        self._keys = HeldKeys(source)
        self._meaning: dict[Keys, Hotkey | None] = {}  # None is the reminder
        self._read: tuple[int, ...] | None = None  # which state of the settings file
        self._is_on = True
        self._errands: deque[Callable[[], None]] = deque()
        self._ended = threading.Event()

    def run(self, at_the_end: Callable[[], object]) -> None:
        """Until the settings say that hotkeys are off, or `stop` is called."""
        self._read_settings()
        while self._is_on:
            pressed = self._source.next_pressed(LOOK_AGAIN_MS)
            if pressed in self._meaning:
                self._press(self._meaning[pressed])
            while self._errands:
                self._errands.popleft()()
            self._read_settings()
            self._keys.refresh()
        self._keys.want(())
        self._reminder.close()
        at_the_end()
        self._ended.set()

    def look(self) -> list[str]:
        """The keys that other programs have, by the settings as they are now."""
        return self._on_its_thread(self._look_now)

    def rest(self) -> None:
        self._on_its_thread(self._keys.rest)

    def go_on(self) -> None:
        self._on_its_thread(self._keys.go_on)

    def stop(self) -> None:
        self._on_its_thread(self._leave)
        self._ended.wait(ANSWER_S)

    def _press(self, hotkey: Hotkey | None) -> None:
        if hotkey is None:
            self._reminder.press()
        else:
            self._ask(hotkey)

    def _look_now(self) -> list[str]:
        self._read = None
        self._read_settings()
        self._keys.refresh()
        return [str(keys) for keys in self._keys.taken]

    def _leave(self) -> None:
        self._is_on = False

    def _read_settings(self) -> None:
        """Only when the file changed. While it cannot be read, the keys stay as they were."""
        state = _state_of(self._settings.path)
        if state == self._read:
            return
        try:
            hotkeys = self._settings.effective().hotkeys
        except AppError:
            return
        self._read = state
        self._is_on = self._is_on and hotkeys.on
        self._meaning = wanted_keys(hotkeys)
        self._keys.want(self._meaning)

    def _on_its_thread[Answer](self, work: Callable[[], Answer]) -> Answer:
        answer: Future[Answer] = Future()

        def do() -> None:
            try:
                answer.set_result(work())
            except Exception as error:
                answer.set_exception(error)

        self._errands.append(do)
        self._source.wake()
        return answer.result()


def _state_of(path: os.PathLike) -> tuple[int, ...]:
    try:
        found = os.stat(path)
    except OSError:
        return ()
    return found.st_mtime_ns, found.st_size, found.st_ino
