"""The app's own place in the Windows taskbar."""

import ctypes
import sys

APP_ID = "CharacterAnimator.Window"


def use_own_button() -> None:
    """Without this Windows takes the app for Python and may show Python's icon."""
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
