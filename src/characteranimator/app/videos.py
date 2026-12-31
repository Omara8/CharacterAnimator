"""The videos a user has: list, create, copy, rename, remove, and what goes into each."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from characteranimator.app.errors import AppError
from characteranimator.app.files import (
    copy_file_safely,
    move,
    move_to_trash,
    read_text,
    write_text_safely,
)
from characteranimator.app.settings_model import VideoSettings, problems_in
from characteranimator.app.shelf import Shelf
from characteranimator.app.sound_shape import sound_seconds
from characteranimator.app.stage_status import StageStatus
from characteranimator.app.trash import Deleted
from characteranimator.app.video_file import (
    SCRIPT_FILE,
    VideoDetails,
    read_details,
    write_details,
)
from characteranimator.transcribing.heard_text import HeardText, read_heard_text

RECORDING_FILES = {".wav": "recording.wav", ".mp3": "recording.mp3"}

# Given a video folder, says how far each step is.
StatusReader = Callable[[Path], list[StageStatus]]


@dataclass(frozen=True)
class Video:
    name: str
    folder: Path
    details: VideoDetails
    has_script: bool
    recording: Path | None
    stages: list[StageStatus]
    problem: str = ""  # why its details or progress could not be read


class VideoLibrary:
    def __init__(self, folder: Path, read_status: StatusReader, noun: str = "video"):
        """`noun` is what one of them is called in messages."""
        self._shelf = Shelf(folder, noun)
        self._read_status = read_status

    def all(self) -> list[Video]:
        return [self.get(name) for name in self.names()]

    def names(self) -> list[str]:
        return self._shelf.names()

    def get(self, name: str) -> Video:
        folder = self._shelf.path(name)
        details, stages, problem = VideoDetails(), [], ""
        try:
            details = read_details(folder)
            stages = self._read_status(folder)
        except AppError as error:
            problem = str(error)
        return Video(
            name=name,
            folder=folder,
            details=details,
            has_script=(folder / SCRIPT_FILE).is_file(),
            recording=recording_in(folder),
            stages=stages,
            problem=problem,
        )

    def folder(self, name: str) -> Path:
        return self._shelf.path(name)

    def create(self, name: str, character: str | None = None) -> Video:
        """Start an empty video. The name can gain a number when it is already in use."""
        folder = self._shelf.free_path(name)
        write_details(folder, VideoDetails(character=character))
        return self.get(folder.name)

    def duplicate(self, name: str) -> Video:
        """A new video with the same script, recording, character and settings, not yet run."""
        source = self._shelf.path(name)
        copy = self._shelf.free_path(name)
        write_details(copy, read_details(source))
        for file_name in (SCRIPT_FILE, *RECORDING_FILES.values()):
            if (source / file_name).is_file():
                copy_file_safely(source / file_name, copy / file_name)
        return self.get(copy.name)

    def rename(self, name: str, new_name: str) -> Video:
        return self.get(self._shelf.rename(name, new_name))

    def remove(self, name: str) -> Path:
        """Move the video to the `.trash` folder. Returns where it went."""
        return self._shelf.remove(name)

    def deleted(self) -> list[Deleted]:
        """Removed videos, the last one removed first."""
        return self._shelf.trash.items()

    def restore(self, item_id: str) -> str:
        """Put a removed video back. Returns its name."""
        return self._shelf.trash.restore(item_id)

    def heard(self, name: str) -> HeardText | None:
        """What was heard in the video's recording, once it has been listened to."""
        folder = self._shelf.path(name)
        recording = recording_in(folder)
        return read_heard_text(folder, recording) if recording else None

    def remove_script(self, name: str) -> None:
        """Move the script, if there is one, to the video's `.trash`."""
        path = self._shelf.path(name) / SCRIPT_FILE
        if path.is_file():
            move_to_trash(path)

    def script(self, name: str) -> str:
        path = self._shelf.path(name) / SCRIPT_FILE
        return read_text(path) if path.is_file() else ""

    def save_script(self, name: str, text: str) -> None:
        """An empty script removes the file: the video then runs on its recording alone."""
        path = self._shelf.path(name) / SCRIPT_FILE
        if not text.strip():
            path.unlink(missing_ok=True)
        elif text != self.script(name):
            write_text_safely(path, text)

    def set_recording(self, name: str, sound_file: Path) -> Path:
        """Copy a sound file in. A recording it replaces goes to the video's `.trash`."""
        folder = self._shelf.path(name)
        file_name = RECORDING_FILES.get(sound_file.suffix.lower())
        if file_name is None or not sound_file.is_file():
            raise AppError(
                f"{sound_file.name} cannot be used as a recording",
                "Choose a sound file ending in .wav or .mp3",
            )
        target = folder / file_name
        if target.is_file() and target.samefile(sound_file):
            return target
        if not sound_seconds(sound_file):
            raise AppError(
                f"There is no sound in {sound_file.name}, or it is damaged",
                "Choose another file, or save the recording again as .wav or .mp3",
            )
        incoming = folder / f".incoming{sound_file.suffix.lower()}"
        copy_file_safely(sound_file, incoming)
        self.remove_recording(name)
        move(incoming, target)
        return target

    def recording(self, name: str) -> Path | None:
        return recording_in(self._shelf.path(name))

    def remove_recording(self, name: str) -> None:
        """Move the video's recording, if it has one, to the video's `.trash`."""
        folder = self._shelf.path(name)
        for file_name in RECORDING_FILES.values():
            if (folder / file_name).is_file():
                move_to_trash(folder / file_name)

    def details(self, name: str) -> VideoDetails:
        return read_details(self._shelf.path(name))

    def choose_character(self, name: str, character: str | None) -> None:
        """None goes back to the character named in the general settings."""
        self._update_details(name, {"character": character})

    def set_overrides(self, name: str, overrides: dict) -> None:
        """Settings for this video only, by section. An empty dict removes them all."""
        problems = problems_in(overrides, VideoSettings)
        if problems:
            raise AppError("; ".join(problems), "Correct this in the video's settings")
        self._update_details(name, {"overrides": overrides})

    def _update_details(self, name: str, changes: dict) -> None:
        folder = self._shelf.path(name)
        write_details(folder, read_details(folder).model_copy(update=changes))


def recording_in(folder: Path) -> Path | None:
    """The recording the engine will use when there are both kinds: the .wav."""
    candidates = (folder / file_name for file_name in RECORDING_FILES.values())
    return next((path for path in candidates if path.is_file()), None)
