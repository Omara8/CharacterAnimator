"""Turns a video folder into what the engine needs: its character and its final settings."""

from pathlib import Path

from characteranimator.app.errors import AppError
from characteranimator.app.settings_model import merged, problems_in
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.video_file import VideoDetails, read_details
from characteranimator.config import tool_paths
from characteranimator.core.stage import StageContext

NOTHING_ELSE = VideoDetails()


class VideoContexts:
    def __init__(self, project_root: Path, characters_folder: Path, settings: SettingsStore):
        self._project_root = project_root
        self._characters_folder = characters_folder
        self._settings = settings

    def build(self, video_folder: Path, once: VideoDetails = NOTHING_ELSE) -> StageContext:
        """The video's own choices win over config.yaml, and choices for this `once` over both."""
        details = read_details(video_folder)
        config = merged(merged(self._settings.load(), details.overrides), once.overrides)
        problems = problems_in(config)
        if problems:
            raise AppError("; ".join(problems), "Correct this in Settings")
        character = once.character or details.character or config.get("puppet")
        return StageContext(
            video_dir=video_folder,
            project_root=self._project_root,
            config=config,
            tool_paths=tool_paths(config),
            puppet_dir=self._characters_folder / character if character else None,
        )
