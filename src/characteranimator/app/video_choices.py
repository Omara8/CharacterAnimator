"""What one video is made with: its character and its own settings over the general ones."""

from typing import Any

from characteranimator.app.default_voice import DefaultVoice, DefaultVoices, names_a_voice
from characteranimator.app.settings_model import AppSettings, with_defaults, with_value
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.videos import VideoLibrary


class VideoChoices:
    def __init__(self, videos: VideoLibrary, settings: SettingsStore):
        """The settings file stands in the folder that also has the characters and voices."""
        self._videos = videos
        self._settings = settings
        self._default_voices = DefaultVoices(settings.path.parent)

    def settings(self, video: str) -> AppSettings:
        """Every setting as this video will use it."""
        details, general = self._videos.details(video), self._settings.load()
        character = details.character or general.get("puppet")
        return with_defaults(self._default_voices.fill_in(general, details.overrides, character))

    def character(self, video: str) -> str | None:
        return self._videos.details(video).character or self._settings.value("puppet")

    def default_voice(self, video: str) -> DefaultVoice | None:
        """The one its character brings along, whether the video uses it or not."""
        return self._default_voices.of(self.character(video))

    def has_own_voice(self, video: str) -> bool:
        """Whether a voice was chosen for this video itself."""
        return names_a_voice(self._videos.details(video).overrides.get("voice") or {})

    def change(self, video: str, key: str, value: Any) -> None:
        """Set one value for this video only, by dotted key such as `performance.view`."""
        own = self._videos.details(video).overrides
        self._videos.set_overrides(video, with_value(own, key, value))
