"""Makes CharacterAnimator.exe from the Python that the app runs on.

It is a copy of Python's own windowless starter with the DLLs it needs, under our name and icon.
The program is made and tried in a folder of its own first, so an old one is only replaced by one
that works.
"""

import shutil
import subprocess
import sys
from pathlib import Path

from characteranimator.app.errors import AppError
from characteranimator.core.processes import NO_WINDOW
from characteranimator.places import IS_PACKAGED
from characteranimator.programs.program import FILE_NAME, NAME, program_folder
from characteranimator.programs.stamp import stamp
from characteranimator.programs.start_file import write_start_file
from characteranimator.programs.version_words import version_block
from characteranimator.version import app_version

ICON = Path(__file__).resolve().parents[3] / "installer" / "characteranimator.ico"
STARTER = "pythonw.exe"
NEEDED_DLLS = ("python3*.dll", "vcruntime*.dll")
LICENCE = "LICENSE.txt"
NOTICE = f"""{FILE_NAME} is a copy of {STARTER} from Python {{version}}, and the DLL files beside it
are Python's own. Only the name, the icon and the description of {FILE_NAME} were changed.
Python's licence follows.

"""
ANSWERS_WITHIN_S = 60
QUESTION = "import sitecustomize; print(sitecustomize.__file__)"


def make_program() -> Path:
    if sys.platform != "win32":
        raise AppError(
            f"{FILE_NAME} is only for Windows, so nothing was made.",
            "Start the app with: python -m characteranimator.window",
        )
    if IS_PACKAGED:
        raise AppError("This app is already a program, so nothing was made.", "Just open it")
    if sys.prefix == sys.base_prefix:
        raise AppError(
            "This Python is not the app's own, so nothing was made.", "Run installer\\install.cmd"
        )
    folder = program_folder()
    _assert_closed(folder)
    start_file = write_start_file()
    new = folder.with_name("program-being-made")
    shutil.rmtree(new, ignore_errors=True)  # left behind when an earlier run was cut off
    new.mkdir()
    try:
        _fill(new, Path(sys.base_prefix))
        _try_out(new / FILE_NAME, start_file)
        _assert_closed(folder)
        folder.mkdir(exist_ok=True)
        for file in new.iterdir():
            file.replace(folder / file.name)
    finally:
        shutil.rmtree(new, ignore_errors=True)
    return folder / FILE_NAME


def _assert_closed(folder: Path) -> None:
    """Windows lets nobody write to a program, or its DLLs, while it runs."""
    for file in folder.glob("*"):
        try:
            file.open("r+b").close()
        except PermissionError as error:
            raise AppError(
                "CharacterAnimator is open, its live character is, or its hotkeys are on. "
                "Nothing was replaced.",
                "Close the app and the character, turn the hotkeys off, then run this again",
            ) from error


def _fill(folder: Path, python: Path) -> None:
    needed = [file for pattern in NEEDED_DLLS for file in python.glob(pattern)]
    program = folder / FILE_NAME
    version = app_version()
    words = {
        "CompanyName": NAME,
        "FileDescription": NAME,
        "FileVersion": version,
        "InternalName": NAME,
        "LegalCopyright": f"Contains Python, see {LICENCE}",
        "OriginalFilename": FILE_NAME,
        "ProductName": NAME,
        "ProductVersion": version,
    }
    try:
        for file in needed:
            shutil.copyfile(file, folder / file.name)
        shutil.copyfile(python / STARTER, program)
        licence = (python / LICENCE).read_text(encoding="utf-8")
        notice = NOTICE.format(version=sys.version.split()[0])
        (folder / LICENCE).write_text(notice + licence, encoding="utf-8")
        stamp(program, ICON, version_block(version, words))
    except OSError as error:
        raise AppError(
            f"{FILE_NAME} could not be made: {error}",
            "A virus scanner may be holding the file. Run this again, and if it keeps failing "
            "install Python from python.org",
        ) from error


def _try_out(program: Path, start_file: Path) -> None:
    """Starts it as plain Python, which opens no window, and asks which start file it found."""
    try:
        answer = subprocess.run(
            [program, "-c", QUESTION],
            capture_output=True,
            text=True,
            timeout=ANSWERS_WITHIN_S,
            creationflags=NO_WINDOW,
            check=True,
        ).stdout.strip()
        works = Path(answer).samefile(start_file)
    except (OSError, subprocess.SubprocessError) as error:
        raise AppError(
            f"The new {FILE_NAME} does not start: {error}",
            "A virus scanner or a rule of this PC may block it: it is made here, so nobody has "
            "signed it. Allow it there, then run this again",
        ) from error
    if not works:
        raise AppError(
            f"{FILE_NAME} would not run the app: {answer} comes before {start_file}.",
            "Remove the first file if you do not need it, then run this again",
        )
