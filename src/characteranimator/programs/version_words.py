"""The words Windows shows about a program, in the form that is kept inside an .exe."""

import re
import struct

ENGLISH, UNICODE = 0x409, 1200
SIGNATURE, FORM = 0xFEEF04BD, 0x10000
ALL_FLAGS, WINDOWS_NT, IS_PROGRAM = 0x3F, 0x40004, 1


def version_block(version: str, words: dict[str, str]) -> bytes:
    """`words` are Windows' own names, such as FileDescription, and what to show for them."""
    parts = [int(part) for part in re.findall(r"\d+", version)[:4]]
    major, minor, patch, build = parts + [0] * (4 - len(parts))
    number = (major << 16 | minor, patch << 16 | build)
    fixed = struct.pack(
        "<13I", SIGNATURE, FORM, *number, *number, ALL_FLAGS, 0, WINDOWS_NT, IS_PROGRAM, 0, 0, 0
    )
    shown = b"".join(_text(name, text) for name, text in words.items())
    table = _block(f"{ENGLISH:04X}{UNICODE:04X}", inside=shown)
    language = _block("Translation", struct.pack("<2H", ENGLISH, UNICODE))
    inside = _block("StringFileInfo", inside=table) + _block("VarFileInfo", inside=language)
    return _block("VS_VERSION_INFO", fixed, inside)


def _text(name: str, text: str) -> bytes:
    value = f"{text}\0".encode("utf-16-le")
    return _block(name, value, length=len(value) // 2, is_text=1)


def _block(
    name: str, value: bytes = b"", inside: bytes = b"", length: int | None = None, is_text: int = 0
) -> bytes:
    """Sizes, name, value, then the blocks inside it. Each starts at a multiple of four."""
    sizes = struct.calcsize("<3H")
    body = _padded(bytes(sizes) + f"{name}\0".encode("utf-16-le"))
    body = (_padded(body + value) + inside)[sizes:]
    length = len(value) if length is None else length
    return _padded(struct.pack("<3H", sizes + len(body), length, is_text) + body)


def _padded(data: bytes) -> bytes:
    return data + bytes(-len(data) % 4)
