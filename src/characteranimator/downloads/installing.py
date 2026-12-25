"""Downloads what an item lacks, unpacks it beside its folder, and then moves it in."""

import os
from collections.abc import Callable, Iterable
from pathlib import Path

from characteranimator.app.errors import AppError
from characteranimator.app.files import unused_path
from characteranimator.downloads.catalogue import Piece
from characteranimator.downloads.contents import Contents
from characteranimator.downloads.drive import (
    drive_error,
    file_size,
    is_there,
    make_folder,
    remove_empty_folders,
    remove_file,
    remove_tree,
    replace,
)
from characteranimator.downloads.fetching import fetch
from characteranimator.downloads.fingerprints import CheckStop, digest_of, is_as_recorded, is_whole
from characteranimator.downloads.items import Progress
from characteranimator.downloads.records import Record, read_record, record_file, write_record
from characteranimator.downloads.unpacking import Files, make_executable, unpack

LONG_STEP = 100_000_000  # bytes: checking or unpacking less than this is not worth a word
OnProgress = Callable[[Progress], None]


class Installation:
    """The work for one item. It can be stopped at any time and made again to go on."""

    def __init__(self, contents: Contents, on_progress: OnProgress, check_stop: CheckStop):
        self._contents = contents
        self._plan = contents.plan
        self._on_progress = on_progress
        self._check_stop = check_stop
        self._unpacked_record = record_file(contents.unpacked, self._plan.item_id)

    @property
    def folder(self) -> Path:
        return self._contents.folder

    def space_needed(self) -> tuple[int, int]:
        """Bytes that will be used in the end, and the most that is needed on top meanwhile."""
        pieces = [piece for piece in self._absent() if piece.key not in self._unpacked().pieces]
        stays = sum(piece.disk for piece in pieces) - sum(self._have(piece) for piece in pieces)
        archives = [piece.size for piece in pieces if piece.kind != "file"]
        return max(0, stays), max(archives, default=0)

    def run(self) -> None:
        try:
            if is_there(self._contents.moving):
                self._move_in()
            absent = self._absent()
            if absent:
                self._get(absent)
            record = self._contents.record
            if absent or (record and record.plan != self._plan.key):
                self._start_moving(absent)
        except OSError as error:
            raise drive_error(error, self._contents.folder) from error

    def _absent(self) -> list[Piece]:
        return [piece for piece in self._plan.pieces if not self._contents.has(piece)]

    # Downloading and unpacking

    def _unpacked(self) -> Record:
        """What an earlier try has unpacked already."""
        record = read_record(self._unpacked_record)
        return record if record and record.plan == self._plan.key else Record(self._plan.key)

    def _part(self, piece: Piece) -> Path:
        return self._contents.downloads / f"{piece.fingerprint[:32]}.part"

    def _have(self, piece: Piece) -> int:
        return min(file_size(self._part(piece)) or 0, piece.size)

    def _get(self, absent: list[Piece]) -> None:
        self._drop_other_downloads(absent)
        make_folder(self._contents.downloads)
        unpacked = self._unpacked()
        record = Record(self._plan.key, dict(unpacked.pieces))
        kept = self._plan.download_bytes - sum(piece.size for piece in absent)
        done = kept + sum(piece.size for piece in absent if piece.key in record.pieces)
        for piece in absent:
            self._check_stop()
            if piece.key in record.pieces:
                continue
            self._download(piece, done)
            record.add(piece, self._unpack(piece))
            write_record(self._unpacked_record, record)
            remove_file(self._part(piece))
            done += piece.size

    def _drop_other_downloads(self, absent: list[Piece]) -> None:
        """Removes what was downloaded or unpacked for another version."""
        contents = self._contents
        if is_there(contents.unpacked) and not self._unpacked().pieces:
            remove_tree(contents.unpacked)
        if contents.downloads.is_dir():
            wanted = {self._part(piece).name for piece in absent}
            for path in contents.downloads.iterdir():
                if path.name not in wanted:
                    remove_file(path)

    def _download(self, piece: Piece, before: int) -> None:
        part = self._part(piece)
        total = self._plan.download_bytes
        news = self._counter("Downloading", total, before + self._have(piece))
        fetch(piece.url, piece.size, part, news, self._check_stop)
        checking = self._long_counter("Checking", piece.size)
        if not is_whole(part, piece, checking, self._check_stop):
            remove_file(part)
            raise AppError(
                f"{piece.name} did not arrive as it should, so it was not used",
                "Try again. If it happens again, look for a newer version of this app",
            )

    def _unpack(self, piece: Piece) -> Files:
        part, root = self._part(piece), self._contents.unpacked
        if piece.kind != "file":
            news = self._long_counter("Unpacking", piece.disk)
            return unpack(piece, part, root, news, self._check_stop)
        sha256 = piece.sha256 or digest_of(part)
        path = piece.markers[0]
        replace(part, root / path)
        if piece.executable:
            make_executable(root / path)
        return {path: (piece.size, sha256)}

    def _counter(self, step: str, total: int, done: int = 0) -> Callable[[int], None]:
        """Adds up bytes and reports them."""

        def add(more: int) -> None:
            nonlocal done
            done += more
            self._on_progress(Progress(self._plan.item_id, step, min(done, total), total))

        add(0)
        return add

    def _long_counter(self, step: str, total: int) -> Callable[[int], None]:
        return self._counter(step, total) if total >= LONG_STEP else lambda _more: None

    # Moving in

    def _start_moving(self, absent: list[Piece]) -> None:
        """The record of the new version is made first, and moves in last."""
        self._check_stop()
        contents = self._contents
        total = self._plan.download_bytes
        self._on_progress(Progress(self._plan.item_id, "Finishing", total, total))
        old = contents.record or Record()
        fresh = {piece.key for piece in absent}
        staying = old.kept(piece.key for piece in self._plan.pieces if piece.key not in fresh)
        record = Record(self._plan.key, staying | self._unpacked().kept(fresh))
        write_record(self._unpacked_record, record)
        if is_there(contents.folder):
            replace(contents.unpacked, contents.moving)
            self._move_in()
        else:
            replace(contents.unpacked, contents.folder)
            remove_tree(contents.work)

    def _move_in(self) -> None:
        """Also finishes an earlier try: files that were moved already are passed over."""
        contents, item_id = self._contents, self._plan.item_id
        old = (contents.record or Record()).files
        new = read_record(record_file(contents.moving, item_id))
        if new is None:
            raise AppError(
                f"The files in {contents.moving} cannot be used", "Delete that folder and try again"
            )
        for path, value in new.files.items():
            source, target = contents.moving / path, contents.folder / path
            if not is_there(source):
                continue
            if path not in old and is_there(target):
                _set_aside(target, *value)
            replace(source, target)
        remove_files(contents.folder, old.keys() - new.files.keys())
        replace(record_file(contents.moving, item_id), contents.record_file)
        remove_tree(contents.work)


def _set_aside(path: Path, size: int, fingerprint: str) -> None:
    """Gives the user's own file another name, unless it is the same as the new one."""
    if not is_as_recorded(path, size, fingerprint):
        os.rename(path, unused_path(path.parent, f"{path.stem}-old", path.suffix))


def remove_files(folder: Path, paths: Iterable[str]) -> None:
    """These files, what Python made from them, and folders that are empty then."""
    touched = set()
    for path in paths:
        file = folder / path
        remove_file(file)
        touched.add(file.parent)
        if file.suffix == ".py":
            compiled = file.parent / "__pycache__"
            for made in _made_from(file.stem, compiled):
                remove_file(made)
            touched.add(compiled)
    remove_empty_folders(touched, folder)


def _made_from(module: str, compiled: Path) -> list[Path]:
    try:
        return [compiled / name for name in os.listdir(compiled) if name.startswith(f"{module}.")]
    except OSError:
        return []
