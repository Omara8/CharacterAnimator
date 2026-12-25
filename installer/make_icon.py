"""Draws characteranimator.ico again. Run it after the logo was changed."""

import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QGuiApplication, QImage

from characteranimator.window.logo import ICON_SIZES, logo_image

ICON = Path(__file__).with_name("characteranimator.ico")


def icon_bytes() -> bytes:
    """All sizes in one file: a list of them first, then the pictures as PNG or bitmap."""
    pictures = [_png(size) if size >= 256 else _bitmap(size) for size in ICON_SIZES]
    place = 6 + 16 * len(pictures)
    listed = struct.pack("<3H", 0, 1, len(pictures))
    for size, picture in zip(ICON_SIZES, pictures, strict=True):
        side = size % 256  # 256 is written as 0
        listed += struct.pack("<4B2H2I", side, side, 0, 0, 1, 32, len(picture), place)
        place += len(picture)
    return listed + b"".join(pictures)


def _png(size: int) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    logo_image(size).save(buffer, "PNG")
    return bytes(buffer.data())


def _bitmap(size: int) -> bytes:
    """Rows from the bottom up, then the old black-and-white mask, which stays empty."""
    image = logo_image(size).convertToFormat(QImage.Format.Format_ARGB32).flipped()
    mask = bytes((size + 31) // 32 * 4 * size)
    header = struct.pack("<3I2H6I", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    return header + bytes(image.constBits()) + mask


if __name__ == "__main__":
    application = QGuiApplication([])
    ICON.write_bytes(icon_bytes())
