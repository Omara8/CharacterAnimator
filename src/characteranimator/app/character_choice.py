"""Which character a video without its own choice gets, and what removing one means for videos."""

from pathlib import Path

from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.errors import AppError
from characteranimator.app.jobs import JobRunner
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.video_parts import parts_of
from characteranimator.app.videos import VideoLibrary

SETTING = "puppet"


class CharacterChoice:
    def __init__(
        self,
        characters: CharacterLibrary,
        settings: SettingsStore,
        videos: VideoLibrary,
        jobs: JobRunner,
    ):
        self._characters = characters
        self._settings = settings
        self._videos = videos
        self._jobs = jobs

    @property
    def current(self) -> str | None:
        """The character of every video that names none."""
        return self._settings.value(SETTING)

    def use(self, character_id: str) -> None:
        self._settings.change(SETTING, self._characters.get(character_id).id)

    def videos_by_character(self) -> dict[str, list[str]]:
        """The videos of each character that has any, those that go by `current` as well."""
        current = self.current
        found: dict[str, list[str]] = {}
        for part in parts_of(self._videos):
            character = part.details.character or current
            if character:
                names = found.setdefault(character, [])
                if part.video not in names:
                    names.append(part.video)
        return found

    def videos_using(self, character_id: str) -> list[str]:
        return self.videos_by_character().get(character_id, [])

    def refuse_while_in_use(self, character_id: str) -> None:
        """Raises AppError while one of its videos is being made."""
        busy = [name for name in self.videos_using(character_id) if self._jobs.is_busy_with(name)]
        if busy:
            raise AppError(f"'{busy[0]}' is being made with this character", "Stop it first")

    def remove(self, character_id: str) -> Path:
        """Move it to the `.trash` folder. Refused while one of its videos is being made."""
        self.refuse_while_in_use(character_id)
        place = self._characters.remove(character_id)
        if self.current == character_id:
            self._settings.reset(SETTING)
        return place
