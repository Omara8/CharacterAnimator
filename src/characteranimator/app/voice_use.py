"""Where each voice is used, and what removing one means for characters and videos."""

from dataclasses import dataclass
from pathlib import Path

from characteranimator.app.characters import Character, CharacterLibrary
from characteranimator.app.default_voice import DefaultVoices, names_a_voice
from characteranimator.app.errors import AppError
from characteranimator.app.jobs import JobRunner
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.video_parts import VideoPart, has_own_recording, parts_of
from characteranimator.app.videos import VideoLibrary
from characteranimator.app.voice_library import VoiceLibrary


@dataclass(frozen=True)
class VoicePlaces:
    """Where one voice is used."""

    characters: tuple[str, ...]  # the names of those whose default voice it is
    videos: tuple[str, ...]
    is_usual: bool  # it reads for everyone without a voice of their own

    def __bool__(self) -> bool:
        return bool(self.characters or self.videos or self.is_usual)


class VoiceUse:
    def __init__(
        self,
        voices: VoiceLibrary,
        characters: CharacterLibrary,
        videos: VideoLibrary,
        settings: SettingsStore,
        jobs: JobRunner,
    ):
        self._voices = voices
        self._characters = characters
        self._videos = videos
        self._settings = settings
        self._jobs = jobs
        self._default_voices = DefaultVoices(settings.path.parent)

    @property
    def usual(self) -> str | None:
        """The voice in the general settings, when it is one of the library."""
        return self._id_of(self._settings.effective().voice.sample)

    def characters_with(self, voice_id: str) -> list[Character]:
        """Those whose default voice it is."""
        return [each for each in self._characters.all() if each.credits.voice == voice_id]

    def places(self, voice_id: str) -> VoicePlaces:
        usual, current = self.usual, self._settings.value("puppet")
        using = [
            part.video
            for part in parts_of(self._videos)
            if self._voice_of(part, current, usual) == voice_id
        ]
        return VoicePlaces(
            characters=tuple(character.name for character in self.characters_with(voice_id)),
            videos=tuple(dict.fromkeys(using)),
            is_usual=usual == voice_id,
        )

    def remove(self, voice_id: str) -> Path:
        """Move it to the `.trash` folder. Refused while one of its videos is being made.

        Whoever used it still names it, so that putting it back changes nothing.
        """
        busy = [video for video in self.places(voice_id).videos if self._jobs.is_busy_with(video)]
        if busy:
            raise AppError(f"'{busy[0]}' is being made with this voice", "Stop it first")
        return self._voices.remove(voice_id)

    def _voice_of(self, part: VideoPart, current: str | None, usual: str | None) -> str | None:
        """The voice that reads the script of a video or layer; None when a recording speaks."""
        own = part.details.overrides.get("voice") or {}
        if names_a_voice(own):
            return self._id_of(own.get("sample"))
        if has_own_recording(part.folder):
            return None
        default = self._default_voices.of(part.details.character or current)
        return default.id if default and default.voice else usual

    def _id_of(self, sample: str | None) -> str | None:
        voice = self._voices.of_file(sample)
        return voice.id if voice else None
