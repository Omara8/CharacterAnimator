"""Makes the icon files for macOS, Linux and the README from the Windows icon."""

import sys
from pathlib import Path

from PIL import Image

ICON = Path(__file__).parents[1] / "installer" / "characteranimator.ico"


def write_icon(file: Path) -> Path:
    """The ending of `file` says which kind: .png, or .icns, which gets every size of macOS."""
    file.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(ICON) as icon:
        icon.convert("RGBA").save(file)  # the largest picture in the file
    return file


if __name__ == "__main__":
    write_icon(Path(sys.argv[1]))
