"""Finding and running external tools such as FFmpeg and Rhubarb."""

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from characteranimator.core.processes import NO_WINDOW

EXECUTABLE_SUFFIX = ".exe" if sys.platform == "win32" else ""
COMMAND_TIMEOUT_SECONDS = 20
# Homebrew's folders. An app that is opened from the Finder does not get them in its PATH.
USUAL_FOLDERS = ("/opt/homebrew/bin", "/usr/local/bin") if sys.platform == "darwin" else ()


class ToolPathError(Exception):
    """config.yaml names a path for a tool and nothing is there."""


@dataclass(frozen=True)
class FoundTool:
    path: Path
    source: str


def _find_in(folder: Path, name: str) -> Path | None:
    candidate = folder / (name + EXECUTABLE_SUFFIX)
    return candidate if candidate.is_file() else None


def locate(name: str, configured: str | None, project_root: Path) -> FoundTool | None:
    """Search order: the path in config.yaml, then the project bin/ folder, then PATH,
    then the usual folders of this system.

    Only exact folders are searched, never the current directory.
    """
    if configured:
        path = Path(configured)
        if not path.is_file():
            raise ToolPathError(f"config.yaml says {name} is at {path}, but no file is there")
        return FoundTool(path, "config.yaml")
    bin_folder = project_root / "bin"
    for folder in (bin_folder, bin_folder / name):
        hit = _find_in(folder, name)
        if hit:
            return FoundTool(hit, "project bin/")
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        hit = _find_in(Path(entry), name) if entry else None
        if hit:
            return FoundTool(hit, "PATH")
    for folder in USUAL_FOLDERS:
        hit = _find_in(Path(folder), name)
        if hit:
            return FoundTool(hit, folder)
    return None


def run_process(
    path: Path, *arguments: str, timeout: float = COMMAND_TIMEOUT_SECONDS
) -> subprocess.CompletedProcess | None:
    """Run a program, decoding its output as UTF-8. None if it could not start or timed out."""
    try:
        return subprocess.run(
            [str(path), *arguments],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def run_tool(path: Path, *arguments: str) -> str | None:
    """Run a tool and return its output, or None if it failed to run or exited with an error."""
    process = run_process(path, *arguments)
    return process.stdout if process and process.returncode == 0 else None


def first_line(text: str) -> str:
    return text.strip().splitlines()[0] if text.strip() else ""
