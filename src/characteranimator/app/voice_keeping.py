"""Where a choice of voice is kept: in the general settings, or in one video."""

from pathlib import Path
from typing import Any, Protocol

from characteranimator.app.files import copy_file_safely, unused_path
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.video_choices import VideoChoices
from characteranimator.config import VoiceSettings


class VoiceKeeper(Protocol):
    def read(self) -> VoiceSettings: ...

    def write(self, values: dict[str, Any]) -> None:
        """Change some of the voice settings, by name."""


class UsualVoice:
    """The voice of every video that has no choice of its own."""

    def __init__(self, settings: SettingsStore):
        self._settings = settings

    def read(self) -> VoiceSettings:
        return self._settings.effective().voice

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

    def write(self, values: dict[str, Any]) -> None:
        """The first voice ever chosen also becomes the usual one."""
        usual = self._usual.read()
        if not (usual.voice or usual.sample):
            self._usual.write(values)
        for name, value in values.items():
            self._choices.change(self.video, f"voice.{name}", value)


def keep_sample(sound: Path, name: str, folder: Path) -> Path:
    """Copy a sound file to `folder`, so that it stays when the video it came from goes."""
    target = unused_path(folder, name, sound.suffix.lower())
    copy_file_safely(sound, target)
    return target
