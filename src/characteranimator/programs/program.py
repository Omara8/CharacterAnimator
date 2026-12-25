"""Where the app's own program is."""

import sys
from pathlib import Path

from characteranimator.app.errors import AppError
from characteranimator.places import IS_PACKAGED

NAME = "CharacterAnimator"
FILE_NAME = f"{NAME}.exe"


def program_folder() -> Path:
    """Apart from the Scripts folder: pip keeps the typed command `characteranimator.exe` there,
    and Windows sees no difference between that name and ours."""
    return Path(sys.prefix) / "program"


def program_place() -> Path:
    """Where the program belongs. The packaged app is itself the program."""
    return Path(sys.executable) if IS_PACKAGED else program_folder() / FILE_NAME


def program_path() -> Path:
    """Raises AppError when the program is not there."""
    program = program_place()
    if not program.is_file():
        raise AppError(
            f"{FILE_NAME} was not found in {program.parent}.",
            "Run installer\\install.cmd again. If it disappears again, look in the list of "
            "blocked files of your virus scanner",
        )
    return program
