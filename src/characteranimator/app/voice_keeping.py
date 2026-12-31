"""Where a choice of voice is kept: in the general settings, or in one video."""

from pathlib import Path
from typing import Any, Protocol

from characteranimator.app.default_voice import NO_VOICE, DefaultVoice, names_a_voice, settings_of
from characteranimator.app.files import copy_file_safely, unused_path
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.video_choices import VideoChoices
from characteranimator.config import VoiceSettings


class VoiceKeeper(Protocol):
    def read(self) -> VoiceSettings: ...

    def default(self) -> DefaultVoice | None:
        """The voice that is used until one is chosen, if there is one."""

    def missing_default(self) -> str:
        """Why the default voice cannot be used where it is needed; empty when it can."""

    def write(self, values: dict[str, Any]) -> None:
        """Change some of the voice settings, by name."""


class UsualVoice:
    """The voice of every video that has no choice of its own."""

    def __init__(self, settings: SettingsStore):
        self._settings = settings

    def read(self) -> VoiceSettings:
        return self._settings.effective().voice

    def default(self) -> DefaultVoice | None:
        return None

    def missing_default(self) -> str:
        return ""

    def write(self, values: dict[str, Any]) -> None:
        self._settings.change("voice", values)


class VideoVoice:
    """The voice of the video named in `video`."""

    def __init__(self, choices: VideoChoices, usual: UsualVoice):
        self._choices = choices
        self._usual = usual
        self.video = ""

    def read(self) -> VoiceSettings:
        return self._choices.settings(self.video).voice

    def default(self) -> DefaultVoice | None:
        return self._choices.default_voice(self.video)

    def missing_default(self) -> str:
        default = self.default()
        if default is None or default.voice or self._choices.has_own_voice(self.video):
            return ""
        return f"{default.note} is no longer there. Choose a voice here, or add it again."

    def write(self, values: dict[str, Any]) -> None:
        """The first voice ever chosen also becomes the usual one.

        Picking the default voice follows it, also when the character gets another one.
        """
        if "sample_text" in values:  # the words belong to one sound file, so both are kept
            now = self.read()
            values = {"voice": now.voice, "sample": now.sample} | values
        default = self.default()
        if default and default.voice and values == settings_of(default.voice):
            values = NO_VOICE
        usual = self._usual.read()
        if names_a_voice(values) and not (usual.voice or usual.sample):
            self._usual.write(values)
        for name, value in values.items():
            self._choices.change(self.video, f"voice.{name}", value)


def keep_sample(sound: Path, name: str, folder: Path) -> Path:
    """Copy a sound file to `folder`, so that it stays when the video it came from goes."""
    target = unused_path(folder, name, sound.suffix.lower())
    copy_file_safely(sound, target)
    return target
