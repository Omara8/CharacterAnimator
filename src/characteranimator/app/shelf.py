"""A folder of named folders (the characters, the videos), with a `.trash` for removed ones."""

import re
from pathlib import Path

from characteranimator.app.errors import AppError
from characteranimator.app.files import move, move_to_trash, unused_path
from characteranimator.app.trash import Trash

FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)
LONGEST_NAME = 80


class Shelf:
    def __init__(self, folder: Path, noun: str):
        """`noun` is what one item is called in messages, for example "video"."""
        self.folder = folder
        self._noun = noun
        self.trash = Trash(folder)

    def names(self) -> list[str]:
        """Every item's folder name, in alphabetical order. Hidden folders are not items."""
        if not self.folder.is_dir():
            return []
        found = (p.name for p in self.folder.iterdir() if p.is_dir() and p.name[0] != ".")
        return sorted(found, key=str.casefold)

    def path(self, name: str) -> Path:
        if name not in self.names():
            raise AppError(f"There is no {self._noun} called '{name}'")
        return self.folder / name

    def free_path(self, wanted: str) -> Path:
        """Where a new item can go: a safe folder name close to `wanted`, not used yet."""
        return unused_path(self.folder, self._safe_name(wanted))

    def rename(self, name: str, wanted: str) -> str:
        """Returns the name it got, which can differ from `wanted` by forbidden characters."""
        source = self.path(name)
        new_name = self._safe_name(wanted)
        target = self.folder / new_name
        if target.exists() and not target.samefile(source):
            raise AppError(
                f"There is already a {self._noun} called '{new_name}'", "Choose another name"
            )
        move(source, target)
        return new_name

    def remove(self, name: str) -> Path:
        """Nothing is deleted: the folder moves to `.trash`. Returns where it went."""
        return move_to_trash(self.path(name))

    def _safe_name(self, wanted: str) -> str:
        """`wanted` as a folder name Windows accepts."""
        name = " ".join(FORBIDDEN.sub(" ", wanted).split())[:LONGEST_NAME].strip(" .")
        if not name:
            raise AppError(f"A {self._noun} needs a name", "Use at least one letter or number")
        return f"{name}_" if RESERVED.fullmatch(name) else name
