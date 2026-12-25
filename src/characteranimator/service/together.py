"""Lets the live character come on together with Streamlabs, also after Windows starts again."""

import sys
from collections.abc import Callable
from contextlib import suppress

from characteranimator.app.errors import AppError
from characteranimator.programs import program_path
from characteranimator.service.follow import stop_following
from characteranimator.service.starting import start_following

if sys.platform == "win32":
    import winreg

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"  # what Windows starts for this user
NAME = "CharacterAnimator Live"


class Together:
    def __init__(
        self,
        start: Callable[[], object] = start_following,
        stop: Callable[[], object] = stop_following,
        key: str = KEY,
    ):
        self._start = start
        self._stop = stop
        self._key = key

    def is_on(self) -> bool:
        with suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._key) as key:
            return bool(winreg.QueryValueEx(key, NAME)[0])
        return False

    def turn_on(self) -> None:
        """From now on, and each time the user signs in to Windows."""
        command = f'"{program_path()}" live follow'
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self._key) as key:
                winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command)
        except OSError as error:
            raise AppError("Windows did not allow this", "Try again") from error
        self._start()

    def turn_off(self) -> None:
        """A character that is live now stays so."""
        with (
            suppress(OSError),
            winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._key, 0, winreg.KEY_SET_VALUE) as key,
        ):
            winreg.DeleteValue(key, NAME)
        self._stop()
