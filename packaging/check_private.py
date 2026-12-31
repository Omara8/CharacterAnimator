"""Fails when something private would be published.

    python packaging/check_private.py                  what Git would publish from this folder
    python packaging/check_private.py --build FOLDER   a finished program

It says where something was found and what kind of thing it is, but never shows the thing itself:
the results can be read by everybody when this runs on GitHub.
"""

import marshal
import re
import struct
import subprocess
import sys
import zlib
from collections.abc import Iterable, Iterator
from pathlib import Path
from types import CodeType

ROOT = Path(__file__).parents[1]
APP = "characteranimator"

USER_FOLDER = re.compile(
    rb"(?:[A-Z]:|/[a-z])[\\/]+Users[\\/]+([^\\/\s\"'<>|:*?\0{}]+)", re.IGNORECASE
)
ADDRESS = re.compile(rb"([A-Z0-9._%+-]+)@((?:[A-Z0-9-]+\.)+[A-Z]{2,})", re.IGNORECASE)

SHARED_USERS = {b"public", b"default", b"you", b"name"}
BUILD_MACHINES = {"runneradmin", "runner"}  # the user names on GitHub's computers
NOBODY = {b"noreply", b"no-reply"}
NO_PERSONS = (b"users.noreply.github.com", b"example.com", b"example.org", b"example.net")
PICTURES = (b".png", b".svg", b".webp")  # icon@2x.png is a file, not an address

PRIVATE_FOLDERS = {"puppets", "videos", "ai models"}
PRIVATE_FILES = {"config.yaml", "rig.json"}
OTHER_PROGRAMS = {"ffmpeg", "ffprobe", "ffplay", "rhubarb", "adb", "scrcpy-server"}
PERSONAL_KINDS = {".glb", ".vrm", ".gguf", ".safetensors", ".wav", ".mp3", ".mp4", ".mov"}
MODEL_FILES = {
    *("model.bin", "face_landmarker.task", "pose_landmarker_lite.task", "hand_landmarker.task")
}
PUBLIC_SAMPLES = {
    "samples/sample_boy.glb",
    "samples/sample_boy_voice.wav",
    "samples/sample_boy_demo.mp4",
}
NOT_PUBLISHED = {
    *(".git", ".venv", ".idea", ".claude", ".pytest_cache", ".ruff_cache", "__pycache__"),
    *("puppets", "videos", "bin", "build", "dist", "AI Models", "config.yaml"),
}

READABLE = re.compile(rb"[ -~]{12,}")  # packed pictures and sound hold shorter runs by chance

PACKED_CODE = b"PYZ\0"
PACKAGE_FOLDER = 3  # how PyInstaller marks a folder without code

Problem = tuple[str, str]  # where, what


def own_problems(data: bytes) -> set[str]:
    """What is wrong in a file of this project."""
    data = _with_wide_letters(data)
    found = set()
    if any(user.lower() not in SHARED_USERS for user in USER_FOLDER.findall(data)):
        found.add("the folder of a Windows user")
    if any(_is_personal(name, domain) for name, domain in ADDRESS.findall(data)):
        found.add("an email address")
    return found


def library_problems(data: bytes, home: Path | None = None) -> set[str]:
    """What is wrong in a file made by others.

    Their files hold the addresses and folders of their own makers, so only the folders of the
    computer that builds the program are looked for.
    """
    home = home or Path.home()
    data = _with_wide_letters(data)
    found = set()
    if home.name not in BUILD_MACHINES and len(home.parts) > 2:
        parts = [re.escape(part.strip("\\/").encode()) for part in home.parts]
        if re.search(rb"[\\/]+".join(parts) + rb"[\\/]", data, re.IGNORECASE):
            found.add("the user folder of this computer")
    return found


def _with_wide_letters(data: bytes) -> bytes:
    """Adds the text that Windows programs keep with two bytes for each letter."""
    return data + b"\n" + data.replace(b"\0", b"") if b"\0" in data else data


def _readable_text(data: bytes) -> bytes:
    """Only the text inside a packed file, such as names and notes."""
    return b"\n".join(READABLE.findall(_with_wide_letters(data)))


def _is_personal(name: bytes, domain: bytes) -> bool:
    return name.lower() not in NOBODY and not domain.lower().endswith(NO_PERSONS + PICTURES)


def _is_private_file(file: Path) -> bool:
    """`file` is a path inside the folder that is looked at."""
    folders = {part.lower() for part in file.parts[:-1]}
    return file.name != ".gitkeep" and (
        bool(folders & PRIVATE_FOLDERS)
        or file.name.lower() in PRIVATE_FILES | MODEL_FILES
        or file.suffix.lower() in PERSONAL_KINDS
        or file.name.lower().removesuffix(".exe") in OTHER_PROGRAMS
    )


def source_problems(root: Path) -> Iterator[Problem]:
    for file in published_files(root):
        where = file.as_posix()
        data = (root / file).read_bytes()
        if where in PUBLIC_SAMPLES:
            data = _readable_text(data)
        elif _is_private_file(file):
            yield where, "a personal file, a model or another program"
        for what in sorted(own_problems(where.encode() + b"\n" + data)):
            yield where, what


def published_files(root: Path) -> list[Path]:
    """Relative to `root`. Without Git, everything except the folders it would leave out."""
    listed = _git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
    if listed is None:
        files = (file.relative_to(root) for file in root.rglob("*"))
        found = [file for file in files if not NOT_PUBLISHED & set(file.parts)]
    else:
        found = [Path(name) for name in listed.split("\0") if name]
    return sorted(file for file in set(found) if (root / file).is_file())


def git_problems(root: Path) -> Iterator[Problem]:
    """Looks at the commit messages. The address of who made a commit may be seen."""
    messages = _git(root, "log", "--all", "--format=%B") or ""
    for what in sorted(own_problems(messages.encode())):
        yield "a commit message", what


def _git(root: Path, *words: str) -> str | None:
    """None when there is no Git, or nothing to answer."""
    if not (root / ".git").exists():
        return None
    try:
        done = subprocess.run(
            ["git", "-C", str(root), *words], capture_output=True, encoding="utf-8", check=False
        )
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def build_problems(folder: Path) -> Iterator[Problem]:
    has_code = False
    for path in sorted(folder.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        file = path.relative_to(folder)
        data = path.read_bytes()
        if _is_private_file(file):
            yield file.as_posix(), "a personal file, a model or another program"
        look = own_problems if _is_own(file.parts) else library_problems
        for what in sorted(look(data)):
            yield file.as_posix(), what
        for module, code in packed_modules(data):
            has_code = True
            is_own = _is_own(module.split("."))
            found = own_problems(_text_in_code(code)) if is_own else library_problems(code)
            for what in sorted(found):
                yield f"{file.as_posix()}: {module}", what
    if not has_code:
        yield str(folder), "the packed Python code was not found, so it could not be checked"


def _is_own(parts: Iterable[str]) -> bool:
    return any(
        part in (APP, "pipeline_defs", "docs", "self_check") or part.startswith(f"{APP}-")
        for part in parts
    )


def packed_modules(data: bytes) -> Iterator[tuple[str, bytes]]:
    """The Python modules that PyInstaller has put inside a program: name and compiled code."""
    start = data.find(PACKED_CODE)
    while start >= 0:
        yield from _modules_at(data, start)
        start = data.find(PACKED_CODE, start + 1)


def _text_in_code(code: bytes) -> bytes:
    """Every text and name in a compiled module, without the instructions between them, which can
    look like an address by chance. All of it when it cannot be read."""
    try:
        return b"\n".join(_texts(marshal.loads(code)))
    except (ValueError, TypeError, EOFError):
        return code


def _texts(value: object) -> Iterator[bytes]:
    if isinstance(value, CodeType):
        yield from _texts((value.co_filename, value.co_qualname, value.co_names, value.co_consts))
        yield from _texts((value.co_varnames, value.co_cellvars, value.co_freevars))
    elif isinstance(value, tuple | frozenset):
        for part in value:
            yield from _texts(part)
    elif isinstance(value, str):
        yield value.encode("utf-8", "surrogatepass")
    elif isinstance(value, bytes):
        yield value


def _modules_at(data: bytes, start: int) -> Iterator[tuple[str, bytes]]:
    """Nothing when the four letters are there by chance."""
    try:
        (contents,) = struct.unpack_from("!i", data, start + 8)
        listed = marshal.loads(data[start + contents :]) if contents > 0 else []
        for name, (kind, place, length) in listed:
            if kind != PACKAGE_FOLDER:
                yield name, zlib.decompress(data[start + place : start + place + length])
    except (ValueError, TypeError, EOFError, struct.error, zlib.error):
        return


def main(arguments: list[str]) -> int:
    if arguments[:1] == ["--build"] and len(arguments) == 2:
        folder = Path(arguments[1])
        if not folder.is_dir():
            print(f"{folder} is not a folder")
            return 2
        problems = list(build_problems(folder))
    elif not arguments:
        problems = [*source_problems(ROOT), *git_problems(ROOT)]
    else:
        print(__doc__)
        return 2
    for where, what in problems:
        print(f"{where}: {what}")
    print(f"{len(problems)} private things found" if problems else "Nothing private was found")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
