"""Collects the licence texts of everything that a package contains, into one folder."""

import re
import shutil
import subprocess
import sys
from collections.abc import Iterable
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).parents[1]
TEXTS = Path(__file__).with_name("licences")
APP = "characteranimator"
NOT_PACKED = {"av"}
STARTER = "pyinstaller"  # its small starter becomes part of the program
IS_LICENCE = re.compile(r"licen[cs]e|copying|notice|authors", re.IGNORECASE)
NOT_CHOSEN = "LicenseRef-Qt-Commercial"  # Qt is used under the LGPL
QT = ("LGPL-3.0.txt", "GPL-3.0.txt", "LGPL-2.1.txt")
# For parts that do not bring their own text.
OWN_TEXTS = {
    "ctranslate2": ("CTranslate2.txt",),
    "flatbuffers": ("Apache-2.0.txt",),
    "tokenizers": ("Apache-2.0.txt",),
    "pyside6-addons": QT,
    "pyside6-essentials": QT,
    "shiboken6": QT,
}


def packed_parts() -> list[str]:
    """The app's libraries, with the ones they need themselves on this system."""
    found: set[str] = set()
    waiting = [f"{APP}[window]"]
    while waiting:
        wanted = Requirement(waiting.pop())
        name = _plain(wanted.name)
        if name in found or name in NOT_PACKED:
            continue
        found.add(name)
        for line in metadata.requires(name) or []:
            needed = Requirement(line)
            extras = [{"extra": extra} for extra in wanted.extras or {""}]
            if not needed.marker or any(needed.marker.evaluate(extra) for extra in extras):
                waiting.append(line)
    return sorted(found - {APP})


def collect(folder: Path) -> Path:
    """Stops the build when the licence of a part is not known."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    shutil.copyfile(ROOT / "LICENSE", folder / "CharacterAnimator.txt")
    for text in TEXTS.glob("*GPL-*.txt"):
        shutil.copyfile(text, folder / text.name)
    shutil.copyfile(_licence_of_python(), folder / "Python.txt")
    lines = [f"Python {sys.version.split()[0]}: PSF-2.0, https://www.python.org"]
    for name in [*packed_parts(), STARTER]:
        about = metadata.distribution(name)
        texts = _own_files(about) or [TEXTS / text for text in OWN_TEXTS.get(name, ())]
        if not texts:
            sys.exit(f"{name} has no licence text. Add one to {TEXTS.name} and to licences.py")
        for number, text in enumerate(texts):
            place = folder / name / (text.name if number == 0 else f"{number} {text.name}")
            place.parent.mkdir(exist_ok=True)
            shutil.copyfile(text, place)
        lines.append(
            f"{about.name} {about.version}: {_says(about)}, https://pypi.org/project/{name}"
        )
    notice = (TEXTS / "NOTICE.txt").read_text(encoding="utf-8")
    (folder / "NOTICE.txt").write_text(notice + "\n".join(lines) + "\n", encoding="utf-8")
    return folder


def system_licences(libraries: Iterable[str]) -> dict[str, Path]:
    """Debian and Ubuntu: the licence of each system package that packed libraries come from."""
    found = {}
    for library in libraries:
        # The same file is listed with or without /usr in front.
        for path in (library, library.removeprefix("/usr"), f"/usr{library}"):
            asked = subprocess.run(
                ["dpkg-query", "--search", path], capture_output=True, text=True, check=False
            )
            if asked.returncode == 0:
                package = asked.stdout.split(":")[0]
                found[package] = Path("/usr/share/doc") / package / "copyright"
                break
        else:
            sys.exit(f"No system package is known for {library}, so its licence is not known.")
    missing = [package for package, text in found.items() if not text.is_file()]
    if missing:
        sys.exit(f"No licence text was found for {missing}")
    return found


def _own_files(about: metadata.Distribution) -> list[Path]:
    files = [
        Path(about.locate_file(file))
        for file in about.files or []
        if IS_LICENCE.search(file.name) and file.suffix not in (".py", ".pyc", ".pyi")
    ]
    return [file for file in files if file.is_file() and NOT_CHOSEN not in file.name]


def _says(about: metadata.Distribution) -> str:
    known = about.metadata.get("License-Expression") or about.metadata.get("License")
    return known.strip().splitlines()[0] if known else "see its licence text"


def _licence_of_python() -> Path:
    base = Path(sys.base_prefix)
    library = f"lib/python{sys.version_info.major}.{sys.version_info.minor}"
    for file in (base / "LICENSE.txt", base / library / "LICENSE.txt", base / "LICENSE"):
        if file.is_file():
            return file
    sys.exit("The licence text of Python was not found.")


def _plain(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()
