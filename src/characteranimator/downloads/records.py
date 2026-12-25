"""What the app itself put in a folder, so that it never deletes anything else.

The record is a small file in the item's folder. A folder that the user filled has none.
"""

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from characteranimator.app.files import write_text_safely
from characteranimator.downloads.catalogue import Piece
from characteranimator.downloads.unpacking import Files


@dataclass(frozen=True)
class Recorded:
    """One piece as it was put there."""

    markers: tuple[str, ...]
    files: Files


@dataclass
class Record:
    plan: str = ""  # the key of the plan it was made from
    pieces: dict[str, Recorded] = field(default_factory=dict)  # by the key of the piece

    def add(self, piece: Piece, files: Files) -> None:
        self.pieces[piece.key] = Recorded(piece.markers, files)

    @property
    def files(self) -> Files:
        return {
            path: value for piece in self.pieces.values() for path, value in piece.files.items()
        }

    @property
    def markers(self) -> set[str]:
        return {marker for piece in self.pieces.values() for marker in piece.markers}

    def kept(self, keys: Iterable[str]) -> dict[str, Recorded]:
        return {key: self.pieces[key] for key in keys if key in self.pieces}


def record_file(folder: Path, item_id: str) -> Path:
    return folder / f".{item_id}.json"


def read_record(file: Path) -> Record | None:
    """None when the app put nothing there. Do not change what is returned: it is shared."""
    try:
        when = file.stat()
    except OSError:
        return None
    try:
        return _read(file, when.st_mtime_ns, when.st_size)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


@lru_cache(maxsize=16)
def _read(file: Path, _changed: int, _size: int) -> Record:
    data = json.loads(file.read_text(encoding="utf-8"))
    pieces = {
        key: Recorded(
            tuple(piece["markers"]),
            {path: (size, sha256) for path, (size, sha256) in piece["files"].items()},
        )
        for key, piece in data["pieces"].items()
    }
    return Record(data["plan"], pieces)


def write_record(file: Path, record: Record) -> None:
    pieces = {
        key: {"markers": piece.markers, "files": piece.files}
        for key, piece in record.pieces.items()
    }
    write_text_safely(file, json.dumps({"plan": record.plan, "pieces": pieces}))
