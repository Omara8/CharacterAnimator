"""What one video is made with: its character and its own settings over the general ones."""

from typing import Any

from characteranimator.app.settings_model import AppSettings, merged, with_defaults, with_value
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.videos import VideoLibrary


class VideoChoices:
    def __init__(self, videos: VideoLibrary, settings: SettingsStore):
        self._videos = videos
        self._settings = settings

    def settings(self, video: str) -> AppSettings:
        """Every setting as this video will use it."""
        own = self._videos.details(video).overrides
        return with_defaults(merged(self._settings.load(), own))

    def character(self, video: str) -> str | None:
        return self._videos.details(video).character or self.settings(video).puppet

    def change(self, video: str, key: str, value: Any) -> None:
        """Set one value for this video only, by dotted key such as `performance.view`."""
        own = self._videos.details(video).overrides
        self._videos.set_overrides(video, with_value(own, key, value))
