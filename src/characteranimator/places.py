"""Where the program's own files are, and where the user's files go."""

import os
import sys
from pathlib import Path

NAME = "CharacterAnimator"
IS_PACKAGED = bool(getattr(sys, "frozen", False))
SOURCE_ROOT = Path(__file__).resolve().parents[2]
# Read only: pipeline_defs and other files that come with the program.
PROGRAM_ROOT = Path(getattr(sys, "_MEIPASS", SOURCE_ROOT)) if IS_PACKAGED else SOURCE_ROOT


def user_folder(system: str = sys.platform, home: Path | None = None) -> Path:
    """The folder this system gives a program for its settings and files."""
    home = home or Path.home()
    if system == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or home / "AppData/Local") / NAME
    if system == "darwin":
        return home / "Library/Application Support" / NAME
    return Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share") / NAME


# config.yaml, characters, helper programs. When run from the source folder, all of it is there.
DATA_ROOT = user_folder() if IS_PACKAGED else SOURCE_ROOT
