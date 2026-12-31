"""Starts the live service as a process of its own, which goes on when its starter ends."""

import os
import subprocess
from contextlib import suppress

from characteranimator.app.errors import AppError
from characteranimator.core.processes import NEW_START
from characteranimator.places import IS_PACKAGED
from characteranimator.programs import program_path
from characteranimator.service.support import LIVE_IS_SUPPORTED, not_supported

# Only Windows knows these.
ON_ITS_OWN = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
    subprocess, "CREATE_NEW_PROCESS_GROUP", 0
)
BREAK_AWAY = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)


def start_following() -> None:
    """The one that switches the character on and off together with its eye in Streamlabs."""
    _start_apart(["follow"])


def start_keys() -> None:
    """The one that hears the hotkeys."""
    _start_apart(["keys"])


def start_reminder() -> subprocess.Popen:
    """The list of hotkeys at the side of the screen. It ends with the one that hears them."""
    return _start_apart(["reminder"])


def start_live(character_id: str | None) -> None:
    """Without an id the usual character comes on."""
    _start_apart([] if character_id is None else ["character", character_id])


def _start_apart(words: list[str]) -> subprocess.Popen:
    """The program is started as `CharacterAnimator live ...`, packaged or not."""
    if not LIVE_IS_SUPPORTED:
        raise not_supported()
    program = program_path()
    command = [str(program), "live", *words]
    # Some programs take everything they started down with them, unless it breaks away.
    # Others forbid breaking away.
    for flags in (ON_ITS_OWN | BREAK_AWAY, ON_ITS_OWN):
        with suppress(OSError):
            return subprocess.Popen(
                command,
                creationflags=flags,
                env=os.environ | NEW_START if IS_PACKAGED else None,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    raise AppError(f"{program} could not be started", "Install CharacterAnimator again")
