"""Paths, free space and cleaning up on the drive."""

import errno
import os
import shutil
import sys
import time
from collections.abc import Iterable
from pathlib import Path

from characteranimator.app.errors import AppError

LONG = "\\\\?\\"
FULL = {errno.ENOSPC, errno.EDQUOT} if hasattr(errno, "EDQUOT") else {errno.ENOSPC}
PATIENCE = 3.0  # seconds
PAUSE = 0.05


def long_path(path: Path) -> str:
    """For opening files: Windows refuses paths over 260 characters without this prefix."""
    if sys.platform != "win32":
        return str(path)
    full = os.path.abspath(path)
    if full.startswith("\\\\"):
        return full if full.startswith(LONG) else f"{LONG}UNC{full[1:]}"
    return LONG + full


def is_there(path: Path) -> bool:
    return os.path.lexists(long_path(path))


def file_size(path: Path) -> int | None:
    """None when there is no such file."""
    try:
        return os.path.getsize(long_path(path)) if os.path.isfile(long_path(path)) else None
    except OSError:
        return None


def make_folder(path: Path) -> None:
    os.makedirs(long_path(path), exist_ok=True)


def replace(source: Path, target: Path) -> None:
    """Windows refuses while a file is open, which a virus scanner does for a moment."""
    make_folder(target.parent)
    give_up = time.monotonic() + PATIENCE
    while True:
        try:
            os.replace(long_path(source), long_path(target))
            return
        except PermissionError:
            if time.monotonic() >= give_up:
                raise
            time.sleep(PAUSE)


def existing_part(path: Path) -> Path:
    """The folder itself, or the nearest one above it that exists."""
    return next((each for each in (path, *path.parents) if each.is_dir()), path)


def free_bytes(path: Path) -> int:
    """On the drive where this folder is or will be."""
    try:
        return shutil.disk_usage(existing_part(path)).free
    except OSError as error:
        raise AppError(
            f"The folder {path} cannot be reached",
            "Connect its drive, or choose another folder for the AI models in Settings",
        ) from error


def drive_of(path: Path) -> int:
    """A number that is the same for folders on the same drive."""
    return os.stat(existing_part(path)).st_dev


def remove_tree(path: Path) -> None:
    if is_there(path):
        shutil.rmtree(long_path(path))


def remove_file(path: Path) -> None:
    if is_there(path):
        os.unlink(long_path(path))


def remove_empty_folders(folders: Iterable[Path], top: Path) -> None:
    """Each of these and those above it, `top` included, as long as nothing is left in them."""
    for folder in sorted(set(folders), key=lambda each: len(each.parts), reverse=True):
        for each in (folder, *folder.parents):
            if each != top and top not in each.parents:
                break
            try:
                os.rmdir(long_path(each))
            except FileNotFoundError:
                continue
            except OSError:
                break


def drive_error(error: OSError, path: Path) -> AppError:
    """What went wrong while writing, moving or deleting files."""
    if error.errno in FULL:
        return AppError(
            f"The drive with {path} is full", "Make space or choose another drive, then try again"
        )
    if isinstance(error, PermissionError):
        return AppError(
            f"A file in {path} is still in use",
            "Wait a minute and try again. If that does not help, close other programs that could "
            "be using it",
        )
    return AppError(
        f"The files in {path} could not be changed: {error.strerror or error}",
        "Check that the drive is connected, then try again",
    )
