"""The script and the sound of one layer: which ones the user gave, and which ones were made.

While all layers share one script, each layer gets its part of it as files of its own. What the
user gave the layer before that waits in its `apart` folder and is never overwritten.
"""

import hashlib
import os
from pathlib import Path

from pydantic import BaseModel

from characteranimator.app.files import (
    copy_file_safely,
    move,
    move_to_trash,
    read_text,
    write_text_safely,
)
from characteranimator.app.json_file import read_json, write_json
from characteranimator.app.video_file import SCRIPT_FILE, VIDEO_FILE
from characteranimator.app.videos import RECORDING_FILES

APART_FOLDER = "apart"
MADE_FILE = "made_from_script.json"
SOUND_FILE = RECORDING_FILES[".wav"]
RECORDINGS = tuple(RECORDING_FILES.values())
PARTS = (SCRIPT_FILE, *RECORDINGS)
KEPT_MARKS = 2  # the file that is there, and the one about to replace it


class Made(BaseModel):
    """What was made for a layer from the shared script."""

    part: str = ""  # tells one state of the shared script and its voices from another
    marks: dict[str, list[str]] = {}  # file name -> what its content adds up to


class LayerFiles:
    def __init__(self, folder: Path):
        self._folder = folder
        self._apart = folder / APART_FOLDER

    @property
    def made_part(self) -> str:
        """The state of the shared script that the files belong to. Empty when none were made."""
        return self._made().part

    def own_recording(self) -> Path | None:
        """The recording the user gave the layer, not a sound that was made for it."""
        made = self._made()
        return next((self._folder / n for n in RECORDINGS if self._is_own(n, made)), None)

    @property
    def has_waiting_recording(self) -> bool:
        """Whether `bring_back` would give the layer a recording that it does not use now."""
        is_waiting = any((self._apart / name).is_file() for name in RECORDINGS)
        return is_waiting and self.own_recording() is None

    def park(self) -> None:
        """Put away what the user gave, to make place for a part of the shared script."""
        made = self._made()
        for name in PARTS:
            if self._is_own(name, made):
                self._park(name)
        self._remove_made()

    def bring_back(self) -> None:
        """Take out what was made, and put back what the user gave. Something newer wins."""
        self._remove_made()
        has_recording = self.own_recording() is not None
        for name in PARTS:
            parked = self._apart / name
            if not parked.is_file():
                continue
            if (self._folder / name).is_file() or (name in RECORDINGS and has_recording):
                move_to_trash(parked)
                continue
            move(parked, self._folder / name)
            os.utime(self._folder / name)  # the steps that read it look at its date

    def give(self, script: str, sound: Path | None, part: str) -> None:
        """Give the layer its part of the shared script. Files that stay the same are not touched.

        Without a `sound`, the layer speaks its script or uses the user's recording.
        """
        self._give_script(script)
        if sound:
            self._give_sound(sound)
        else:
            self._remove_made_file(SOUND_FILE)
        self._write_made(self._made().model_copy(update={"part": part}))

    def _give_script(self, script: str) -> None:
        if not script:
            self._remove_made_file(SCRIPT_FILE)
            return
        path = self._folder / SCRIPT_FILE
        if self._is_own(SCRIPT_FILE, self._made()):
            self._park(SCRIPT_FILE)
        if not path.is_file() or read_text(path) != script:
            self._mark(SCRIPT_FILE, _mark_of(script.encode("utf-8")))
            write_text_safely(path, script)

    def _give_sound(self, sound: Path) -> None:
        path, mark = self._folder / SOUND_FILE, _mark_in(sound)
        if not path.is_file() or _mark_in(path) != mark:
            self._mark(SOUND_FILE, mark)
            copy_file_safely(sound, path)

    def _park(self, name: str) -> None:
        if (self._apart / name).is_file():
            move_to_trash(self._apart / name)
        move(self._folder / name, self._apart / name)

    def _remove_made(self) -> None:
        for name in PARTS:
            self._remove_made_file(name)
        (self._folder / MADE_FILE).unlink(missing_ok=True)

    def _remove_made_file(self, name: str) -> None:
        path = self._folder / name
        if path.is_file() and not self._is_own(name, self._made()):
            path.unlink()

    def _is_own(self, name: str, made: Made) -> bool:
        path = self._folder / name
        return path.is_file() and _mark_in(path) not in made.marks.get(name, [])

    def _mark(self, name: str, mark: str) -> None:
        """Comes before the file is written, so that a crash never makes it look like the user's."""
        made = self._made()
        marks = [*made.marks.get(name, []), mark][-KEPT_MARKS:]
        self._write_made(made.model_copy(update={"marks": made.marks | {name: marks}}))

    def _made(self) -> Made:
        return read_json(self._folder / MADE_FILE, Made)

    def _write_made(self, made: Made) -> None:
        write_json(self._folder / MADE_FILE, made)


def copy_layer_files(source: Path, target: Path) -> None:
    """Copy everything the user chose or wrote for a layer, but no result."""
    names = (VIDEO_FILE, MADE_FILE, *PARTS, *(f"{APART_FOLDER}/{name}" for name in PARTS))
    for name in names:
        if (source / name).is_file():
            copy_file_safely(source / name, target / name)


def _mark_in(file: Path) -> str:
    """A script is read as text, because systems end its lines in different ways."""
    is_script = file.name == SCRIPT_FILE
    return _mark_of(read_text(file).encode("utf-8") if is_script else file.read_bytes())


def _mark_of(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()
