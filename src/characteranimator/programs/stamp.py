"""Gives a copy of a program its own icon and words, with the calls Windows has for it."""

import ctypes
import struct
from collections.abc import Iterator
from ctypes import wintypes
from pathlib import Path

from characteranimator.programs.version_words import ENGLISH

ICON, ICON_LIST, VERSION, MANIFEST = 3, 14, 16, 24
FIRST = 1
AS_DATA = 0x2  # looked at only, never run

Resource = tuple[int, int, bytes]  # kind, number, contents


def stamp(program: Path, icon: Path, version: bytes) -> None:
    """The manifest is kept: it tells Windows which versions and long paths Python is made for."""
    windows = _windows()
    resources = [
        (MANIFEST, FIRST, _read(windows, program, MANIFEST)),
        (VERSION, FIRST, version),
        *_icons(icon.read_bytes()),
    ]
    update = windows.BeginUpdateResourceW(str(program), True)  # True: drops what was in there
    if not update:
        raise ctypes.WinError(ctypes.get_last_error())
    for kind, number, contents in resources:
        if not windows.UpdateResourceW(update, kind, number, ENGLISH, contents, len(contents)):
            error = ctypes.WinError(ctypes.get_last_error())
            windows.EndUpdateResourceW(update, True)  # True: gives up, the file stays as it was
            raise error
    if not windows.EndUpdateResourceW(update, False):
        raise ctypes.WinError(ctypes.get_last_error())


def _icons(file: bytes) -> Iterator[Resource]:
    """An .ico is a list of pictures by place; in a program that list names them by number."""
    listed, count = file[:6], struct.unpack_from("<H", file, 4)[0]
    for number in range(FIRST, FIRST + count):
        entry = file[16 * number - 10 : 16 * number + 6]
        size, place = struct.unpack_from("<2I", entry, 8)
        listed += entry[:12] + struct.pack("<H", number)
        yield ICON, number, file[place : place + size]
    yield ICON_LIST, FIRST, listed


def _read(windows: "ctypes.WinDLL", program: Path, kind: int) -> bytes:
    module = windows.LoadLibraryExW(str(program), None, AS_DATA)
    if not module:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        found = windows.FindResourceW(module, FIRST, kind)
        if not found:
            raise ctypes.WinError(ctypes.get_last_error())
        contents = windows.LockResource(windows.LoadResource(module, found))
        return ctypes.string_at(contents, windows.SizeofResource(module, found))
    finally:
        windows.FreeLibrary(module)


def _windows() -> "ctypes.WinDLL":
    windows = ctypes.WinDLL("kernel32", use_last_error=True)
    handle, number, yes = wintypes.HANDLE, ctypes.c_void_p, wintypes.BOOL
    calls = {
        "BeginUpdateResourceW": (handle, wintypes.LPCWSTR, yes),
        "UpdateResourceW": (
            *(yes, handle, number, number),
            *(wintypes.WORD, ctypes.c_char_p, wintypes.DWORD),
        ),
        "EndUpdateResourceW": (yes, handle, yes),
        "LoadLibraryExW": (handle, wintypes.LPCWSTR, handle, wintypes.DWORD),
        "FindResourceW": (handle, handle, number, number),
        "LoadResource": (handle, handle, handle),
        "SizeofResource": (wintypes.DWORD, handle, handle),
        "LockResource": (ctypes.c_void_p, handle),
        "FreeLibrary": (yes, handle),
    }
    for name, (result, *arguments) in calls.items():
        call = getattr(windows, name)
        call.restype, call.argtypes = result, arguments
    return windows
