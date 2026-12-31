"""Finds everything that uses a voice preset, and puts it back to the normal voice."""

from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass

from characteranimator.app.errors import AppError
from characteranimator.app.hotkey_settings import Hotkey
from characteranimator.app.layers import Layers
from characteranimator.app.settings_model import value_at, with_value
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.videos import VideoLibrary
from characteranimator.sound.effects import NORMAL

VIDEO_PRESET, LIVE_PRESET, HOTKEY_SETS = "sound.preset", "live_preset", "hotkeys.sets"


@dataclass(frozen=True)
class _User:
    """A video, or one layer of a video."""

    video: str
    library: VideoLibrary  # the one that holds it
    name: str
    overrides: dict


class PresetUses:
    def __init__(self, settings: SettingsStore, videos: VideoLibrary):
        self._settings = settings
        self._videos = videos

    def places(self, preset_id: str) -> list[str]:
        """Where a preset is used, in words for the user. Each video is named once."""
        users = dict.fromkeys(user.video for user in self._users(preset_id))
        places = [f"Video “{video}”" for video in users]
        if self._settings.value(VIDEO_PRESET) == preset_id:
            places.append("Videos without a preset of their own")
        if self._settings.value(LIVE_PRESET) == preset_id:
            places.append("Live")
        if any(_switches_to(preset_id, key) for keys in self._sets().values() for key in keys):
            places.append("Hotkeys")
        return places

    def forget(self, preset_id: str) -> None:
        """All of it goes back to the normal voice, and hotkeys for the preset are taken out."""
        for user in list(self._users(preset_id)):
            user.library.set_overrides(user.name, with_value(user.overrides, VIDEO_PRESET, NORMAL))
        for setting in (VIDEO_PRESET, LIVE_PRESET):
            if self._settings.value(setting) == preset_id:
                self._settings.change(setting, None)
        sets = self._sets()
        kept = {
            name: [key for key in keys if not _switches_to(preset_id, key)]
            for name, keys in sets.items()
        }
        if kept != sets:
            self._settings.change(
                HOTKEY_SETS,
                {name: [key.model_dump() for key in keys] for name, keys in kept.items()},
            )

    def _users(self, preset_id: str) -> Iterator[_User]:
        """A video whose details cannot be read is passed over."""
        for video in self._videos.names():
            layers = Layers(self._videos.folder(video), lambda _folder: [])
            with suppress(AppError):
                for library, names in ((self._videos, [video]), (layers, layers.names())):
                    for name in names:
                        overrides = library.details(name).overrides
                        if value_at(overrides, VIDEO_PRESET) == preset_id:
                            yield _User(video, library, name, overrides)

    def _sets(self) -> dict[str, list[Hotkey]]:
        return self._settings.effective().hotkeys.sets


def _switches_to(preset_id: str, key: Hotkey) -> bool:
    return key.action == "preset" and key.value == preset_id
