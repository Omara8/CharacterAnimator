"""Turns a video folder into what the engine needs: its character and its final settings."""

from pathlib import Path

from characteranimator.app.default_voice import DefaultVoices
from characteranimator.app.errors import AppError
from characteranimator.app.settings_model import merged, problems_in
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.video_file import VideoDetails, read_details
from characteranimator.app.video_parts import has_own_recording
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.config import sound_settings, tool_paths
from characteranimator.core.stage import StageContext

NOTHING_ELSE = VideoDetails()


class VideoContexts:
    def __init__(self, project_root: Path, characters_folder: Path, settings: SettingsStore):
        self._project_root = project_root
        self._characters_folder = characters_folder
        self._settings = settings
        self._presets = PresetLibrary(settings)
        self._default_voices = DefaultVoices(project_root)

    def build(self, video_folder: Path, once: VideoDetails = NOTHING_ELSE) -> StageContext:
        """The video's own choices win over config.yaml, and choices for this `once` over both.

        `voice_effects` in the settings is what the chosen voice preset does.
        """
        details = read_details(video_folder)
        own = merged(details.overrides, once.overrides)
        general = self._settings.load()
        config = merged(general, own)
        problems = problems_in(config)
        if problems:
            raise AppError("; ".join(problems), "Correct this in Settings")
        character = once.character or details.character or config.get("puppet")
        if not has_own_recording(video_folder):
            config = self._default_voices.fill_in(general, own, character)
        effects = self._presets.effects(sound_settings(config).preset)
        return StageContext(
            video_dir=video_folder,
            project_root=self._project_root,
            config={**config, "voice_effects": effects.model_dump()},
            tool_paths=tool_paths(config),
            puppet_dir=self._characters_folder / character if character else None,
        )
