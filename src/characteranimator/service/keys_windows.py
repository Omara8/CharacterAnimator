"""Asks Windows for single key combinations. What else is typed never comes here."""

import ctypes
from ctypes import wintypes

from characteranimator.app.key_names import Keys

FLAGS = {"Alt": 0x1, "Ctrl": 0x2, "Shift": 0x4}
ONLY_ONCE = 0x4000  # holding the keys down counts as one press
HOTKEY, WAKE = 0x0312, 0x8000  # the kinds of messages that come in
TAKE_OUT = 1
ANY_INPUT = 0x04FF


class WindowsKeys:
    """Only the thread that made it may use it, except for `wake`."""

    def __init__(self):
        self._user = ctypes.WinDLL("user32")
        self._user.RegisterHotKey.argtypes = (
            wintypes.HWND,
            ctypes.c_int,
            wintypes.UINT,
            wintypes.UINT,
        )
        self._user.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
        self._user.PostThreadMessageW.argtypes = (
            wintypes.DWORD,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        )
        self._thread = ctypes.WinDLL("kernel32").GetCurrentThreadId()
        self._held: dict[int, Keys] = {}
        self._next_message()  # Windows makes the line for messages at the first look

    def take(self, keys: Keys) -> bool:
        """False when another program, or Windows itself, has these keys."""
        flags = sum(FLAGS[name] for name in keys.held)
        number = _number(keys)
        if not self._user.RegisterHotKey(None, number, flags | ONLY_ONCE, keys.code):
            return False
        self._held[number] = keys
        return True

    def give_back(self, keys: Keys) -> None:
        number = _number(keys)
        self._user.UnregisterHotKey(None, number)
        self._held.pop(number, None)

    def next_pressed(self, wait_ms: int) -> Keys | None:
        """None when nothing was pressed for so long, or `wake` was called."""
        message = self._next_message()
        if message is None:
            self._user.MsgWaitForMultipleObjects(0, None, False, wait_ms, ANY_INPUT)
            message = self._next_message()
        if message is None or message.message != HOTKEY:
            return None
        return self._held.get(message.wParam)

    def wake(self) -> None:
        """Ends the waiting. May be called from any thread."""
        self._user.PostThreadMessageW(self._thread, WAKE, 0, 0)

    def _next_message(self) -> wintypes.MSG | None:
        message = wintypes.MSG()
        found = self._user.PeekMessageW(ctypes.byref(message), None, 0, 0, TAKE_OUT)
        return message if found else None


def _number(keys: Keys) -> int:
    """A different one for every combination, and small enough for Windows."""
    return sum(FLAGS[name] for name in keys.held) << 8 | keys.code
