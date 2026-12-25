"""Writing, copying and moving files so that a crash or a full disk never costs the old one."""

import os
import shutil
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from characteranimator.app.errors import AppError

TRASH_NAME = ".trash"
PATIENCE = 1.0  # seconds: how long a file in use may hold up a move
PAUSE = 0.02


def write_text_safely(path: Path, text: str) -> None:
    """Write next to the target, then swap: readers see the old file or the new one, no mix."""
    _replace_safely(path, lambda temporary: temporary.write_text(text, encoding="utf-8"))


def copy_file_safely(source: Path, target: Path) -> None:
    """Copy a file. The copy gets today's date, so steps that read it know that it is new."""
    _replace_safely(target, lambda temporary: shutil.copyfile(source, temporary))


def _replace_safely(target: Path, fill: Callable[[Path], object]) -> None:
    temporary: Path | None = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=target.parent, prefix=".tmp-", suffix=target.suffix)
        os.close(handle)
        temporary = Path(name)
        fill(temporary)
        _when_free(lambda: os.replace(temporary, target))
    except OSError as error:
        raise AppError(
            f"Could not write {target}: {error.strerror or error}",
            "Check that there is free space and that no other program has the file open",
        ) from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise AppError(
            f"{path.name} is not saved in a way the app can read",
            "Open it in Notepad and save it again with the encoding UTF-8",
        ) from error
    except OSError as error:
        raise AppError(f"Could not open {path}: {error.strerror or error}") from error


def move(source: Path, target: Path) -> None:
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        _when_free(lambda: source.rename(target))
    except OSError as error:
        raise AppError(
            f"Could not move '{source.name}': {error.strerror or error}",
            "Close any program that is using it (a video player, for example) and try again",
        ) from error


def _when_free(change: Callable[[], object]) -> None:
    """Windows refuses while a file is open, for example because another thread reads it."""
    give_up = time.monotonic() + PATIENCE
    while True:
        try:
            change()
            return
        except PermissionError:
            if time.monotonic() >= give_up:
                raise
            time.sleep(PAUSE)


def move_to_trash(item: Path) -> Path:
    """Move a file or folder into the `.trash` folder beside it. Returns where it went.

    It keeps its name, so that putting it back changes nothing. An older one gives way.
    """
    target = item.parent / TRASH_NAME / item.name
    if target.exists():
        name, suffix = (item.stem, item.suffix) if item.is_file() else (item.name, "")
        move(target, unused_path(target.parent, name, suffix))
    move(item, target)
    os.utime(target)  # its date now says when it was removed
    return target


def unused_path(folder: Path, name: str, suffix: str = "") -> Path:
    """`name`, or `name 2`, `name 3` ... when that is taken. A folder's name takes no suffix."""
    candidate = folder / f"{name}{suffix}"
    number = 2
    while candidate.exists():
        candidate = folder / f"{name} {number}{suffix}"
        number += 1
    return candidate
