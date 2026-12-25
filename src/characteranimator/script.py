"""The tagged script: `[pose] words...`. A tag holds from its first word until the next tag.

`[camera left]` names a camera. It holds until the next one, beside whatever the other tags say.
"""

import re
from dataclasses import dataclass
from pathlib import Path

TAG = re.compile(r"\[([^\]]*)\]")
# One that a line break split, as happens to text copied from a narrow window.
BROKEN_TAG = re.compile(r"\[[^\[\]\n]{0,60}\n[^\[\]\n]{0,60}\]")
BASE_POSE = "base"
CAMERA_PREFIX = "camera "
SCRIPT_FILE = "script.txt"


class ScriptError(Exception):
    """The script cannot be used. The message says where and how to fix it."""


@dataclass(frozen=True)
class ScriptWord:
    text: str
    tag: str
    line: int
    camera: str = ""  # the name of the one that is asked for


def read_script(video_dir: Path) -> str:
    """The script of a video, or nothing when it is missing or blank."""
    script = video_dir / SCRIPT_FILE
    text = script.read_text(encoding="utf-8") if script.is_file() else ""
    return text if text.strip() else ""


def whole_tags(text: str) -> str:
    """Puts tags that are split over two lines on one. Every other line keeps its number."""
    return BROKEN_TAG.sub(lambda tag: f"{' '.join(tag.group().split())}\n", text)


def camera_named(tag: str) -> str:
    """The camera that a tag asks for, or nothing for any other tag."""
    words = " ".join(tag.lower().split())
    return words.removeprefix(CAMERA_PREFIX) if words.startswith(CAMERA_PREFIX) else ""


def spoken_words(text: str) -> list[str]:
    """The words of a script without its tags."""
    return TAG.sub(" ", text).split()


def parse_script(text: str, valid_poses: list[str] | None = None) -> list[ScriptWord]:
    """Split a script into words, each carrying the pose tag that applies to it.

    Text before the first tag uses `base`. When `valid_poses` is given, a tag that is not one of
    them is an error; without it any tag is accepted.
    """
    words: list[ScriptWord] = []
    current, camera = BASE_POSE, ""
    for line_number, line in enumerate(whole_tags(text).splitlines(), start=1):
        position = 0
        for match in TAG.finditer(line):
            words.extend(_words(line[position : match.start()], current, line_number, camera))
            position = match.end()
            tag = match.group(1).strip()
            if asked := camera_named(tag):
                camera = asked
                continue
            current = tag
            if valid_poses is not None and current not in valid_poses:
                raise ScriptError(
                    f"Line {line_number}: unknown pose '{current}'. "
                    f"Valid poses: {', '.join(valid_poses)}. Change it to one of these."
                )
        words.extend(_words(line[position:], current, line_number, camera))
    if not words:
        raise ScriptError("The script has no words. Write some text, with pose tags like [smug].")
    return words


def _words(fragment: str, tag: str, line: int, camera: str) -> list[ScriptWord]:
    return [ScriptWord(piece, tag, line, camera) for piece in fragment.split()]


def dialog_text(words: list[ScriptWord]) -> str:
    """The plain spoken text with the tags removed (what a voice or Rhubarb should read)."""
    return " ".join(word.text for word in words)
