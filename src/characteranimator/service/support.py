"""Whether this system can have the live character: other programs get its picture through Spout."""

import sys

from characteranimator.app.errors import AppError

LIVE_IS_SUPPORTED: bool = sys.platform == "win32"


def not_supported() -> AppError:
    return AppError(
        "The live character works only on Windows",
        "Everything else works here: open the app to make videos",
    )
