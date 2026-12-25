"""What is in an item's folder now, compared with what belongs there."""

import json
from dataclasses import dataclass
from pathlib import Path

from characteranimator.app.files import write_text_safely
from characteranimator.downloads.catalogue import Piece, Plan
from characteranimator.downloads.drive import file_size, is_there, remove_empty_folders, remove_file
from characteranimator.downloads.fingerprints import (
    CheckStop,
    OnBytes,
    is_as_recorded,
    is_whole,
    wheel_files,
)
from characteranimator.downloads.items import State
from characteranimator.downloads.records import Record, read_record, record_file

STOPPED = "The download is not finished"
DAMAGED = "Some of its files are damaged"


@dataclass(frozen=True)
class Contents:
    plan: Plan
    folder: Path

    @property
    def work(self) -> Path:
        """Beside the folder: downloads, and what is not in its place yet."""
        return self.folder.parent / f".{self.plan.item_id}-new"

    @property
    def downloads(self) -> Path:
        return self.work / "downloads"

    @property
    def unpacked(self) -> Path:
        return self.work / "unpacked"

    @property
    def moving(self) -> Path:
        """What `unpacked` is called once its files are being moved into the folder."""
        return self.work / "moving"

    @property
    def record_file(self) -> Path:
        return record_file(self.folder, self.plan.item_id)

    @property
    def record(self) -> Record | None:
        return read_record(self.record_file)

    @property
    def own_files(self) -> set[str]:
        """What the app put in the folder, also when it was stopped while moving files in."""
        files = set(self.record.files) if self.record else set()
        coming = read_record(record_file(self.moving, self.plan.item_id))
        if coming:
            files.update(path for path in coming.files if not is_there(self.moving / path))
        return files

    @property
    def has_download(self) -> bool:
        """Whether something of a stopped download is there."""
        return any(is_there(path) for path in (self.downloads, self.unpacked, self.moving))

    def look(self) -> tuple[State, str]:
        """The state, and why when it is not ready. Quick: no file is read completely."""
        if is_there(self.moving):
            return State.INCOMPLETE, STOPPED
        needed = [piece for piece in self.plan.pieces if not piece.optional]
        absent = [piece for piece in needed if not self.has(piece)]
        if self._damaged:
            return State.INCOMPLETE, DAMAGED
        record = self.record
        if record and record.plan != self.plan.key and self._is_older_whole(record, absent):
            return State.UPDATE, ""
        if not absent:
            return State.READY, ""
        is_stopped = is_there(self.unpacked) or any(self.downloads.glob("*"))
        if len(absent) == len(needed) and not is_stopped:
            return State.MISSING, ""
        return State.INCOMPLETE, STOPPED if is_stopped else f"{absent[0].name} is missing"

    def has(self, piece: Piece) -> bool:
        """Whether this version of a piece is there, or one that the user put there."""
        if piece.key in self._damaged:
            return False
        record = self.record
        if not all(is_there(self.folder / marker) for marker in piece.markers):
            return False
        if record and piece.key in record.pieces:
            return True
        if record and record.markers.intersection(piece.markers):
            return False
        if piece.kind != "file" or piece.optional:  # a README may be of another version
            return True
        return file_size(self.folder / piece.markers[0]) == piece.size

    def _is_older_whole(self, record: Record, absent: list[Piece]) -> bool:
        """Whether everything of an older version is there, and only newer files are absent."""
        if not all(is_there(self.folder / marker) for marker in record.markers):
            return False
        return bool(absent) or bool(
            record.pieces.keys() - {piece.key for piece in self.plan.pieces}
        )

    # Checking every file

    def bytes_to_check(self) -> int:
        record = self.record or Record()
        own = sum(size for size, _print in record.files.values())
        return own + sum(piece.disk for piece in self.plan.pieces if piece.key not in record.pieces)

    def find_damage(self, on_bytes: OnBytes, check_stop: CheckStop) -> list[str]:
        """The names of the parts with files that are not as they should be. `look` remembers."""
        damaged = {}
        recorded = (self.record or Record()).pieces
        names = {piece.key: piece.name for piece in self.plan.pieces}
        for key, piece in recorded.items():
            if not all(
                is_as_recorded(self.folder / path, *value, on_bytes, check_stop)
                for path, value in piece.files.items()
            ):
                damaged[key] = names.get(key, piece.markers[0])
        for piece in self.plan.pieces:
            if self._is_from_user(piece) and not self._is_sound(piece, on_bytes, check_stop):
                damaged[piece.key] = piece.name
        if damaged:
            write_text_safely(self._damage_file, json.dumps(list(damaged)))
        else:
            self.forget_damage()
        return list(damaged.values())

    def forget_damage(self) -> None:
        remove_file(self._damage_file)
        remove_empty_folders([self.work], self.work)

    @property
    def _damage_file(self) -> Path:
        return self.work / "damaged.json"

    @property
    def _damaged(self) -> set[str]:
        """The keys of pieces of this version, or of the one that is there now."""
        if not self._damage_file.is_file():
            return set()
        known = {piece.key for piece in self.plan.pieces}
        if record := self.record:
            known.update(record.pieces)
        try:
            return known.intersection(json.loads(self._damage_file.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return set()

    def _is_from_user(self, piece: Piece) -> bool:
        ours = self.record.markers if self.record else set()
        return any(
            marker not in ours and is_there(self.folder / marker) for marker in piece.markers
        )

    def _is_sound(self, piece: Piece, on_bytes: OnBytes, check_stop: CheckStop) -> bool:
        """For what the user put there: there is no record of it."""
        if piece.kind == "file":
            path = self.folder / piece.markers[0]
            return piece.optional or is_whole(path, piece, on_bytes, check_stop)
        if piece.kind == "wheel":
            packages = self.folder / piece.packages
            listed = wheel_files(packages, piece.name.split(" ")[0])
            return all(
                (size := file_size(packages / path)) is not None
                and is_as_recorded(packages / path, size, sha256, on_bytes, check_stop)
                for path, sha256 in listed.items()
            )
        return all(is_there(self.folder / marker) for marker in piece.markers)
