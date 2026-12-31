"""The voices a user added: sound files with a name, whose voice can read scripts."""

from dataclasses import dataclass
from itertools import chain, count
from pathlib import Path

from pydantic import BaseModel

from characteranimator.app.errors import AppError
from characteranimator.app.files import copy_file_safely, move_to_trash, unused_path
from characteranimator.app.json_file import read_json, write_json

VOICES_FOLDER = "voices"
NAMES_FILE = "voices.json"
SOUND_FILES = (".wav", ".mp3")


class VoiceNote(BaseModel):
    name: str = ""
    text: str | None = None  # what is said in the file, when it is known


class VoiceNotes(BaseModel):
    voices: dict[str, VoiceNote] = {}  # by file name


@dataclass(frozen=True)
class NamedVoice:
    id: str  # the file name: it never changes, so videos and characters can refer to it
    name: str
    file: Path
    text: str | None = None


class VoiceLibrary:
    def __init__(self, project_root: Path):
        self._folder = project_root / VOICES_FOLDER

    def all(self) -> list[NamedVoice]:
        """By name. A file without a note goes by its file name."""
        if not self._folder.is_dir():
            return []
        notes = self._notes().voices
        found = [
            NamedVoice(
                id=file.name,
                name=notes.get(file.name, VoiceNote()).name or file.stem,
                file=file,
                text=notes.get(file.name, VoiceNote()).text,
            )
            for file in self._folder.iterdir()
            if file.suffix.lower() in SOUND_FILES and file.name[0] != "." and file.is_file()
        ]
        return sorted(found, key=lambda voice: voice.name.casefold())

    def get(self, voice_id: str) -> NamedVoice:
        for voice in self.all():
            if voice.id == voice_id:
                return voice
        raise AppError("This voice is no longer there", "Choose another one, or add it again")

    def of_file(self, sample: str | None) -> NamedVoice | None:
        """The voice that a `voice.sample` setting means; None for any other file."""
        if not sample:
            return None
        chosen = Path(sample)
        return next(
            (
                voice
                for voice in self.all()
                if chosen in (voice.file, Path(VOICES_FOLDER, voice.id))
            ),
            None,
        )

    def add(self, sound: Path, name: str = "") -> NamedVoice:
        """Copy a sound file in. Without a name it takes the file's name. When another voice has
        that name, it gets a number."""
        if not sound.is_file() or sound.suffix.lower() not in SOUND_FILES:
            raise AppError(
                f"{sound.name} cannot be used as a voice",
                "Choose a sound file ending in .wav or .mp3",
            )
        target = unused_path(self._folder, sound.stem, sound.suffix.lower())
        free = self.free_name(name.strip() or sound.stem)
        copy_file_safely(sound, target)
        self._note(target.name, name=free, text=None)
        return self.get(target.name)

    def rename(self, voice_id: str, name: str) -> None:
        wanted = name.strip()
        if not wanted:
            raise AppError("A voice needs a name")
        if self.free_name(wanted, besides=voice_id) != wanted:
            raise AppError(f"There is already a voice called “{wanted}”", "Choose another name")
        self._note(self.get(voice_id).id, name=wanted)

    def free_name(self, name: str, besides: str | None = None) -> str:
        """`name`, with a number when a voice other than `besides` has it."""
        taken = {voice.name.casefold() for voice in self.all() if voice.id != besides}
        numbered = (f"{name} {number}" for number in count(2))
        return next(one for one in chain([name], numbered) if one.casefold() not in taken)

    def remove(self, voice_id: str) -> Path:
        """Move the file to the `.trash` folder. Returns where it went."""
        return move_to_trash(self.get(voice_id).file)

    def _notes(self) -> VoiceNotes:
        return read_json(self._folder / NAMES_FILE, VoiceNotes)

    def _note(self, voice_id: str, **changes: str | None) -> None:
        notes = self._notes()
        note = notes.voices.get(voice_id, VoiceNote()).model_copy(update=changes)
        write_json(self._folder / NAMES_FILE, VoiceNotes(voices={**notes.voices, voice_id: note}))
