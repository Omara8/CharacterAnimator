"""Compares files with the fingerprints that belong to them."""

import base64
import csv
import hashlib
import os
from collections.abc import Callable
from pathlib import Path

from characteranimator.downloads.catalogue import Piece
from characteranimator.downloads.drive import file_size, long_path

BLOCK = 1 << 20
LINK = "link:"  # in place of a fingerprint: a symbolic link, and where it points

OnBytes = Callable[[int], None]  # how many more bytes are done
CheckStop = Callable[[], None]


def nothing(*_arguments) -> None:
    """For callers that need no news."""


def digest_of(
    path: Path,
    digest=None,
    start: int = 0,
    on_bytes: OnBytes = nothing,
    check_stop: CheckStop = nothing,
) -> str:
    """SHA-256 unless another digest is given, from `start` to the end of the file."""
    digest = digest or hashlib.sha256()
    with open(long_path(path), "rb") as file:
        file.seek(start)
        while block := file.read(BLOCK):
            digest.update(block)
            on_bytes(len(block))
            check_stop()
    return digest.hexdigest()


def is_whole(
    path: Path, piece: Piece, on_bytes: OnBytes = nothing, check_stop: CheckStop = nothing
) -> bool:
    """Whether this is exactly the file that belongs to the piece."""
    if file_size(path) != piece.size:
        return False
    if piece.sha256:
        return digest_of(path, None, 0, on_bytes, check_stop) == piece.sha256
    if piece.git_sha1:
        # Git puts this in front of a file's contents.
        digest = hashlib.sha1(b"blob %d\0" % piece.size, usedforsecurity=False)
        return digest_of(path, digest, 0, on_bytes, check_stop) == piece.git_sha1
    start = piece.size - piece.list_bytes
    return digest_of(path, None, start, on_bytes, check_stop) == piece.list_sha256


def is_as_recorded(
    path: Path,
    size: int,
    fingerprint: str,
    on_bytes: OnBytes = nothing,
    check_stop: CheckStop = nothing,
) -> bool:
    if fingerprint.startswith(LINK):
        full = long_path(path)
        return os.path.islink(full) and os.readlink(full) == fingerprint.removeprefix(LINK)
    if file_size(path) != size:
        return False
    return digest_of(path, None, 0, on_bytes, check_stop) == fingerprint


def wheel_files(packages: Path, name: str) -> dict[str, str]:
    """The files of an installed Python package with their SHA-256, from its own list.

    Empty when the package has no list. Files outside the packages folder and files that Python
    makes by itself are left out.
    """
    found = {}
    for folder in packages.glob("*.dist-info"):
        path = folder / "RECORD"
        if _plain(folder.name.split("-")[0]) != _plain(name) or not path.is_file():
            continue
        with open(path, encoding="utf-8", newline="") as file:
            for line in csv.reader(file):
                if len(line) > 1 and line[1].startswith("sha256=") and _is_inside(line[0]):
                    text = line[1].removeprefix("sha256=")
                    found[line[0]] = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)).hex()
    return found


def _is_inside(name: str) -> bool:
    return not (name.endswith(".pyc") or ".." in Path(name).parts or Path(name).is_absolute())


def _plain(name: str) -> str:
    return name.lower().replace("-", "_").replace(".", "_")
