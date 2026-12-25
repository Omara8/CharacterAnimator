"""Where DaVinci Resolve and its scripting files are on each system, when installed as usual."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path, PurePath, PurePosixPath


@dataclass(frozen=True)
class ResolvePlaces:
    program: PurePath
    modules: PurePath  # the folder with DaVinciResolveScript.py
    library: PurePath  # what that module loads to talk to Resolve


def resolve_places(system: str = sys.platform) -> ResolvePlaces:
    if system == "win32":
        maker = "Blackmagic Design"
        programs = Path(os.environ.get("PROGRAMFILES", ""))
        data = Path(os.environ.get("PROGRAMDATA", ""))
        folder = programs / maker / "DaVinci Resolve"
        support = data / maker / "DaVinci Resolve" / "Support"
        return ResolvePlaces(
            folder / "Resolve.exe",
            support / "Developer" / "Scripting" / "Modules",
            folder / "fusionscript.dll",
        )
    if system == "darwin":
        inside = PurePosixPath("/Applications/DaVinci Resolve/DaVinci Resolve.app/Contents")
        support = PurePosixPath("/Library/Application Support/Blackmagic Design/DaVinci Resolve")
        return ResolvePlaces(
            inside / "MacOS/Resolve",
            support / "Developer/Scripting/Modules",
            inside / "Libraries/Fusion/fusionscript.so",
        )
    folder = PurePosixPath("/opt/resolve")
    return ResolvePlaces(
        folder / "bin/resolve",
        folder / "Developer/Scripting/Modules",
        folder / "libs/Fusion/fusionscript.so",
    )
