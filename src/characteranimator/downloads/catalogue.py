"""Everything that can be downloaded: its words for the user, and its files for each system.

The files are in the folder `catalogue`, made by packaging/refresh_downloads.py.
"""

import hashlib
import json
import platform
import sys
from dataclasses import dataclass, field
from functools import cache, cached_property
from pathlib import Path

from characteranimator.downloads.items import Item

FOLDER = Path(__file__).parent / "catalogue"
MACHINES = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}
SYSTEMS = {"win32": "windows", "darwin": "macos", "linux": "linux"}
NOT_HERE = "This cannot be used on this computer: its makers have no version for it"
NO_VOICES = "Voices made from a script are not available on Macs with an Intel processor"
ONLY_LIVE = "This is for the live character, which works only on Windows"


@dataclass(frozen=True)
class About:
    """What the user reads about an item, and how it relates to the others."""

    name: str
    purpose: str
    licence: str
    needs_agreement: bool = False
    required: bool = False
    needs: tuple[str, ...] = ()
    only_live: bool = False  # only the live character uses it


ABOUT = {
    "engine": About(
        "Voice engine",
        "Runs the voice models, which make a voice from your script.",
        "Free for any use: Python (PSF licence) and PyTorch (BSD licence). Except on a Mac it "
        "includes NVIDIA's CUDA files, which have a licence of their own.",
    ),
    "qwen3-tts-1.7b": About(
        "Qwen3-TTS 1.7B",
        "The standard voice model. Speaks your script in a copied voice, in 10 languages.",
        "Free for any use, also for videos that earn money (Apache 2.0).",
        needs=("engine",),
    ),
    "omnivoice": About(
        "OmniVoice",
        "Another voice model, for many more languages.",
        "Only for non-commercial use (CC-BY-NC): not for videos that earn money.",
        needs_agreement=True,
        needs=("engine",),
    ),
    "faster-whisper-small": About(
        "Speech model, small",
        "Finds when each word is spoken. One speech model is enough.",
        "Free for any use (MIT).",
        required=True,
    ),
    "faster-whisper-large-v3": About(
        "Speech model, large",
        "Finds when each word is spoken, more exactly than the small one. Best with a graphics "
        "card.",
        "Free for any use (MIT).",
    ),
    "ffmpeg": About(
        "FFmpeg",
        "Reads your recordings and writes the finished videos.",
        "Free for any use, also for videos that earn money. The program itself is under the GPL 3.",
        required=True,
    ),
    "rhubarb": About(
        "Rhubarb Lip Sync",
        "Finds the mouth shapes that go with the voice.",
        "Free for any use (MIT).",
        required=True,
    ),
    "mediapipe-face": About(
        "Camera tracking",
        "Lets the live character copy your face, body and hands from a webcam or a phone.",
        "Free for any use (Apache 2.0).",
        only_live=True,
    ),
    "phone-camera": About(
        "Phone camera (scrcpy)",
        "Makes an Android phone on a USB cable the camera that films you.",
        "Free for any use (Apache 2.0).",
        needs=("mediapipe-face",),
        only_live=True,
    ),
    "adb": About(
        "Android link (adb)",
        "Connects this PC to the phone. Not needed when Android Studio is here.",
        "Free to use, under the terms of Google's Android SDK.",
        only_live=True,
    ),
}


@dataclass(frozen=True)
class Piece:
    """One file to download, and what becomes of it."""

    kind: str  # "file", "archive", or "wheel" for a Python package
    name: str
    url: str
    size: int
    disk: int  # bytes on the drive when it is unpacked
    markers: tuple[str, ...]  # files that show that it is there, from the item's folder
    take: dict[str, str] = field(default_factory=dict, hash=False)
    """What to unpack, and where to put it: a file, or a folder when it ends with a slash."""
    packages: str = ""  # for a wheel: the folder of Python packages, from the item's folder
    sha256: str = ""
    git_sha1: str = ""  # Git's fingerprint, when no SHA-256 is published
    list_sha256: str = ""  # of the list of contents at the end of a zip file, `list_bytes` long
    list_bytes: int = 0
    executable: bool = False
    optional: bool = False  # the item is complete without it, such as a README

    @property
    def fingerprint(self) -> str:
        return self.sha256 or self.git_sha1 or self.list_sha256

    @property
    def key(self) -> str:
        """The same only for the same contents in the same place."""
        return f"{self.fingerprint[:16]} {self.markers[0]}"


@dataclass(frozen=True)
class Plan:
    """All files of one item for one system."""

    item_id: str
    pieces: tuple[Piece, ...]
    watch: tuple[dict, ...] = field(default=(), hash=False)  # where its makers publish new versions

    @cached_property
    def key(self) -> str:
        """Changes whenever a file does."""
        keys = "\n".join(sorted(piece.key for piece in self.pieces))
        return hashlib.sha256(keys.encode()).hexdigest()[:16]

    @property
    def download_bytes(self) -> int:
        return sum(piece.size for piece in self.pieces)

    @property
    def disk_bytes(self) -> int:
        return sum(piece.disk for piece in self.pieces)


def this_system() -> str:
    system = SYSTEMS.get(sys.platform, sys.platform)
    machine = platform.machine().lower()
    return f"{system}-{MACHINES.get(machine, machine)}"


@cache
def plan_for(item_id: str, system: str, packages: str, folder: Path) -> Plan | None:
    """None when the item cannot be used on this system. `packages` is where wheels go."""
    data = json.loads((folder / f"{item_id}.json").read_text(encoding="utf-8"))
    if system not in data["systems"]:
        return None
    here = [entry for entry in data["pieces"] if system in entry.get("systems", [system])]
    watch = [entry for entry in data.get("watch", []) if system in entry.get("systems", [system])]
    return Plan(item_id, tuple(_piece(entry, packages) for entry in here), tuple(watch))


def _piece(entry: dict, packages: str) -> Piece:
    values = {name: value for name, value in entry.items() if name != "systems"}
    markers = values.pop("markers")
    if values["kind"] == "wheel":
        values["packages"] = packages
        markers = [f"{packages}/{marker}" for marker in markers]
    return Piece(**values, markers=tuple(markers))


def item_for(item_id: str, plan: Plan | None, required: bool) -> Item:
    about = ABOUT[item_id]
    return Item(
        id=item_id,
        name=about.name,
        purpose=about.purpose,
        download_bytes=plan.download_bytes if plan else 0,
        disk_bytes=plan.disk_bytes if plan else 0,
        licence=about.licence,
        needs_agreement=about.needs_agreement,
        required=required and plan is not None,
        needs=about.needs,
    )


def why_not_here(item_id: str, system: str) -> str:
    if ABOUT[item_id].only_live:
        return ONLY_LIVE
    is_voice = item_id == "engine" or "engine" in ABOUT[item_id].needs
    return NO_VOICES if is_voice and system == "macos-x64" else NOT_HERE
