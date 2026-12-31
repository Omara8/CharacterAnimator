"""What Windows starts for this user at every sign-in."""

import sys
from contextlib import suppress

from characteranimator.app.errors import AppError
from characteranimator.programs import program_path

if sys.platform == "win32":
    import winreg

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


class StartWithWindows:
    """One entry: `CharacterAnimator live <word>`, under a name that Windows also shows."""

    def __init__(self, name: str, word: str, key: str = KEY):
        self._name, self._word, self._key = name, word, key

    def is_on(self) -> bool:
        with suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._key) as key:
            return bool(winreg.QueryValueEx(key, self._name)[0])
        return False

    def turn_on(self) -> None:
        """Also corrects the place of the program when it was moved."""
        command = f'"{program_path()}" live {self._word}'
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self._key) as key:
                winreg.SetValueEx(key, self._name, 0, winreg.REG_SZ, command)
        except OSError as error:
            raise AppError("Windows did not allow this", "Try again") from error

    def turn_off(self) -> None:
        with (
            suppress(OSError),
            winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._key, 0, winreg.KEY_SET_VALUE) as key,
        ):
            winreg.DeleteValue(key, self._name)
