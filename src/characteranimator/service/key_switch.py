"""Turns the hotkeys on and off for the app, now and after Windows starts again."""

import time
from collections.abc import Callable

from characteranimator.app.errors import AppError
from characteranimator.app.hotkeys import HotkeyLibrary, wanted_keys
from characteranimator.service.held_keys import HeldKeys, KeySource
from characteranimator.service.keys_door import KeysLine
from characteranimator.service.keys_windows import WindowsKeys
from characteranimator.service.starting import start_keys
from characteranimator.service.with_windows import StartWithWindows

NAME = "CharacterAnimator Hotkeys"
START_S, LOOK_EVERY_S = 20, 0.1


class KeySwitch:
    """Every call may take a while, so none belongs in the window's own thread."""

    def __init__(
        self,
        hotkeys: HotkeyLibrary,
        line: KeysLine | None = None,
        entry: StartWithWindows | None = None,
        start: Callable[[], object] = start_keys,
        make_source: Callable[[], KeySource] = WindowsKeys,
    ):
        self._hotkeys = hotkeys
        self._line = line or KeysLine()
        self._entry = entry or StartWithWindows(NAME, "keys")
        self._start, self._make_source = start, make_source

    def turn_on(self) -> None:
        self._hotkeys.turn(True)
        try:
            self._come_up()
        except AppError:
            self.turn_off()
            raise

    def turn_off(self) -> None:
        self._entry.turn_off()
        self._line.stop()
        self._hotkeys.turn(False)

    def mend(self) -> None:
        """Brings them back when they are on but nothing listens, for example after a crash."""
        if self._hotkeys.now.on and self._line.look() is None:
            self._come_up()

    def taken(self) -> set[str]:
        """The keys of the set in use that other programs have."""
        found = self._line.look()
        return set(self._try_out() if found is None else found)

    def rest(self) -> None:
        """No hotkey counts until `go_on`, so that their keys can be pressed for another one."""
        self._line.rest()

    def go_on(self) -> None:
        self._line.go_on()

    def _come_up(self) -> None:
        self._entry.turn_on()
        self._start()
        end = time.monotonic() + START_S
        while self._line.look() is None:
            if time.monotonic() > end:
                raise AppError("The hotkeys did not start", "Try again, or restart the PC")
            time.sleep(LOOK_EVERY_S)

    def _try_out(self) -> list[str]:
        """Takes the keys for a moment, and gives them back at once."""
        keys = HeldKeys(self._make_source())
        keys.want(wanted_keys(self._hotkeys.now))
        taken = [str(each) for each in keys.taken]
        keys.want(())
        return taken
