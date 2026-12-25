"""What was removed to a `.trash` folder, and putting it back."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from characteranimator.app.errors import AppError
from characteranimator.app.files import TRASH_NAME, move, unused_path


@dataclass(frozen=True)
class Deleted:
    id: str  # its folder name in the trash
    name: str
    when: datetime


class Trash:
    """The removed folders of one shelf."""

    def __init__(self, shelf_folder: Path):
        self._shelf_folder = shelf_folder
        self._folder = shelf_folder / TRASH_NAME

    def items(self, name_of: Callable[[Path], str] = lambda folder: folder.name) -> list[Deleted]:
        """The last one removed first. `name_of` finds the name people know a folder by."""
        return [
            Deleted(path.name, name_of(path), datetime.fromtimestamp(_removed_at(path)))
            for path in sorted(self._folders(), key=_removed_at, reverse=True)
        ]

    def restore(self, item_id: str) -> str:
        """Put it back. Returns its name, which gains a number when the old one is taken."""
        source = next((path for path in self._folders() if path.name == item_id), None)
        if source is None:
            raise AppError(f"'{item_id}' is no longer among the deleted ones")
        target = unused_path(self._shelf_folder, item_id)
        move(source, target)
        return target.name

    def _folders(self) -> list[Path]:
        if not self._folder.is_dir():
            return []
        return [path for path in self._folder.iterdir() if path.is_dir()]


def _removed_at(folder: Path) -> float:
    """Moving to the trash stamps the folder with that moment."""
    return folder.stat().st_mtime
