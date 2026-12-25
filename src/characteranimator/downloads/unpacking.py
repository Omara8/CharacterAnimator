"""Puts the contents of a downloaded file where they belong, and never outside that folder."""

import hashlib
import os
import re
import stat
import sys
import tarfile
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import IO

from characteranimator.app.errors import AppError
from characteranimator.downloads.catalogue import Piece
from characteranimator.downloads.drive import long_path, make_folder, remove_file
from characteranimator.downloads.fingerprints import LINK, CheckStop, OnBytes

BLOCK = 1 << 20
ZIPS = (".whl", ".zip")
WHEEL_PARTS = re.compile(r"[^/]+\.data/(?:purelib|platlib)/(.+)")
WHEEL_REST = re.compile(r"[^/]+\.data/")

Files = dict[str, tuple[int, str]]  # path from the item's folder: size and SHA-256


@dataclass(frozen=True)
class Member:
    """One file in an archive."""

    path: str  # where it goes, from the item's folder
    contents: IO[bytes] | None  # None for a link
    executable: bool = False
    link: str = ""


def unpack(
    piece: Piece, archive: Path, root: Path, on_bytes: OnBytes, check_stop: CheckStop
) -> Files:
    """Everything of the piece that is wanted. Returns the files that are there now."""
    members = _zip_members if piece.url.endswith(ZIPS) else _tar_members
    files: Files = {}
    try:
        for member in members(piece, archive, root):
            files[member.path] = _write(member, root / member.path, on_bytes, check_stop)
    except (zipfile.BadZipFile, tarfile.TarError, EOFError) as error:
        raise unusable(piece) from error
    if not files:
        raise unusable(piece)
    return files


def unusable(piece: Piece) -> AppError:
    return AppError(f"The file {piece.name} cannot be used", "Look for a newer version of this app")


def place_of(piece: Piece, name: str) -> str | None:
    """Where a file in the archive goes, from the item's folder. None = it is not wanted."""
    if piece.kind == "wheel":
        inner = WHEEL_PARTS.fullmatch(name)
        if not inner and WHEEL_REST.match(name):  # commands and manuals, which nothing here uses
            return None
        return _safe(piece, inner[1] if inner else name, piece.packages)
    for source, target in piece.take.items():
        if name == source:
            return _safe(piece, target)
        if source.endswith("/") and name.startswith(source):
            return _safe(piece, name.removeprefix(source), target)
    return None


def _safe(piece: Piece, path: str, folder: str = "") -> str:
    """Refuses a path that could lead out of the folder on any system."""
    parts = PurePosixPath(path).parts
    if not parts or path.startswith("/") or ".." in parts or re.search(r"[\\:\0]", path):
        raise unusable(piece)
    return str(PurePosixPath(folder, *parts))


def _zip_members(piece: Piece, archive: Path, _root: Path) -> Iterator[Member]:
    with zipfile.ZipFile(long_path(archive)) as contents:
        for info in contents.infolist():
            path = None if info.is_dir() else place_of(piece, info.filename)
            if path is None:
                continue
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise unusable(piece)
            with contents.open(info) as file:
                yield Member(path, file, bool(mode & stat.S_IXUSR))


def _tar_members(piece: Piece, archive: Path, root: Path) -> Iterator[Member]:
    with tarfile.open(long_path(archive)) as contents:
        for info in contents:
            path = None if info.isdir() else place_of(piece, info.name)
            if path is None:
                continue
            # Raises for links that lead outside, and for devices.
            checked = tarfile.data_filter(info.replace(name=path, deep=False), str(root))
            if info.issym():
                yield Member(path, None, link=checked.linkname)
                continue
            with contents.extractfile(info) as file:  # also finds what a hard link stands for
                yield Member(path, file, bool(info.mode & stat.S_IXUSR))


def _write(member: Member, target: Path, on_bytes: OnBytes, check_stop) -> tuple[int, str]:
    make_folder(target.parent)
    remove_file(target)
    if member.contents is None:
        os.symlink(member.link, long_path(target))
        return 0, LINK + member.link
    digest, size = hashlib.sha256(), 0
    with open(long_path(target), "wb") as file:
        while block := member.contents.read(BLOCK):
            file.write(block)
            digest.update(block)
            size += len(block)
            on_bytes(len(block))
            check_stop()
    if member.executable:
        make_executable(target)
    return size, digest.hexdigest()


def make_executable(path: Path) -> None:
    """Allows the system to run a program. Windows needs nothing for that."""
    if sys.platform != "win32":
        os.chmod(path, 0o755)
