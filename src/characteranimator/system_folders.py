"""The folder each system keeps the user's videos in."""

import ctypes
import os
import re
import sys
import uuid
from pathlib import Path

WINDOWS_VIDEOS = uuid.UUID("18989b1d-99b5-455b-841c-ab7c74e4ddfc")  # FOLDERID_Videos
LINUX_VIDEOS = "XDG_VIDEOS_DIR"


def system_videos_folder(system: str = sys.platform, home: Path | None = None) -> Path:
    """Where the user's videos go on this system. It need not exist yet."""
    home = home or Path.home()
    if system == "win32":
        return _windows_videos() or home / "Videos"
    if system == "darwin":
        return home / "Movies"
    return _linux_videos(home) or home / "Videos"


def _windows_videos() -> Path | None:
    """Asks Windows, because the user can move this folder to another drive."""
    windll = getattr(ctypes, "windll", None)
    if windll is None:
        return None
    folder_id = (ctypes.c_byte * 16).from_buffer_copy(WINDOWS_VIDEOS.bytes_le)
    found = ctypes.c_wchar_p()
    failed = windll.shell32.SHGetKnownFolderPath(
        ctypes.byref(folder_id), 0, None, ctypes.byref(found)
    )
    path = found.value
    windll.ole32.CoTaskMemFree(found)
    return Path(path) if path and not failed else None


def _linux_videos(home: Path) -> Path | None:
    """The environment variable, or the entry in user-dirs.dirs. The home folder means not set."""
    chosen = os.environ.get(LINUX_VIDEOS) or _in_user_dirs(home)
    if not chosen:
        return None
    path = Path(chosen.replace("${HOME}", str(home)).replace("$HOME", str(home)))
    return path if path.is_absolute() and path != home else None


def _in_user_dirs(home: Path) -> str | None:
    settings = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "user-dirs.dirs"
    try:
        lines = settings.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    entry = re.search(rf'^\s*{LINUX_VIDEOS}\s*=\s*"(.*)"', lines, re.MULTILINE)
    return entry.group(1) if entry else None
