"""The small file that makes CharacterAnimator.exe run the app instead of a script.

Python loads `sitecustomize` by itself at the end of its start, when every library can be found.
"""

import sysconfig
from pathlib import Path

from characteranimator.app.errors import AppError
from characteranimator.programs.program import FILE_NAME

MARK = "Made by characteranimator.programs"
WORDS = f'''"""Lets {FILE_NAME} run the app. {MARK}."""

import sys

if sys.executable.lower().endswith("\\\\{FILE_NAME.lower()}"):
    from characteranimator.programs.start import take_over

    take_over()
'''


def write_start_file() -> Path:
    file = Path(sysconfig.get_path("purelib")) / "sitecustomize.py"
    if file.exists() and MARK not in file.read_text(encoding="utf-8", errors="replace"):
        raise AppError(
            f"{file} belongs to something else, so {FILE_NAME} cannot be made.",
            "Move that file away, then run this again",
        )
    file.write_text(WORDS, encoding="utf-8")
    return file
