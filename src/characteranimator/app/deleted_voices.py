"""The voices that were removed, and putting them back."""

from datetime import datetime
from pathlib import Path

from characteranimator.app.errors import AppError
from characteranimator.app.files import TRASH_NAME, move, unused_path
from characteranimator.app.json_file import read_json
from characteranimator.app.trash import Deleted
from characteranimator.app.voice_library import (
    NAMES_FILE,
    SOUND_FILES,
    VOICES_FOLDER,
    VoiceLibrary,
    VoiceNotes,
)


class DeletedVoices:
    def __init__(self, project_root: Path):
        self._folder = project_root / VOICES_FOLDER
        self._voices = VoiceLibrary(project_root)

    def all(self) -> list[Deleted]:
        """Under the names people saw, the last one removed first."""
        found = [
            Deleted(file.name, self._name_of(file), datetime.fromtimestamp(file.stat().st_mtime))
            for file in self._files()
        ]
        return sorted(found, key=lambda each: each.when, reverse=True)

    def restore(self, voice_id: str) -> str:
        """Put it back. Returns the name people see: a number is added when a newer voice has it."""
        source = next((file for file in self._files() if file.name == voice_id), None)
        if source is None:
            raise AppError("This voice is no longer among the deleted ones")
        name = self._name_of(source)
        target = unused_path(self._folder, source.stem, source.suffix)
        move(source, target)
        name = self._voices.free_name(name, besides=target.name)
        self._voices.rename(target.name, name)
        return name

    def _files(self) -> list[Path]:
        trash = self._folder / TRASH_NAME
        if not trash.is_dir():
            return []
        return [file for file in trash.iterdir() if file.suffix.lower() in SOUND_FILES]

    def _name_of(self, file: Path) -> str:
        """A file with this name that was added since then has its own note, not this one's."""
        note = read_json(self._folder / NAMES_FILE, VoiceNotes).voices.get(file.name)
        if note is None or (self._folder / file.name).exists():
            return file.stem
        return note.name or file.stem
