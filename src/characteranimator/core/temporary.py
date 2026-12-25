"""Files that are needed only for a moment, and what a crash or a power cut leaves of them."""

import re
import shutil
import time
from collections.abc import Iterable
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir

NAME = "characteranimator-"  # everything of this app in the system's temporary folder
UNFINISHED = re.compile(r"\.(tmp|coming)-[a-z0-9_]{8}(\.\w+)?")  # as `tempfile` names them
ABANDONED_AFTER_S = 24 * 60 * 60  # another copy of the app may still use a younger one


def work_folder() -> "TemporaryDirectory[str]":
    """A folder that goes with the end of its `with` block. What another program still holds open
    stays, and is removed by `remove_abandoned` later."""
    return TemporaryDirectory(prefix=NAME, ignore_cleanup_errors=True)


def temporary_file(name: str) -> Path:
    """A file that the next one of the same name replaces."""
    return Path(gettempdir()) / f"{NAME}{name}"


def remove_abandoned(folders: Iterable[Path]) -> None:
    """Removes old temporary files of this app, and unfinished copies directly in `folders`."""
    left = list(Path(gettempdir()).glob(f"{NAME}*"))
    for folder in folders:
        left += [path for path in folder.glob(".*") if UNFINISHED.fullmatch(path.name)]
    for path in left:
        with suppress(OSError):  # in use, or already gone
            if time.time() - path.stat().st_mtime > ABANDONED_AFTER_S:
                _remove(path)


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()
