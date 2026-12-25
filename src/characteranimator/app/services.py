"""Puts the real parts together for the window."""

from dataclasses import dataclass
from pathlib import Path

from characteranimator.app.characters import CharacterCheck, CharacterLibrary
from characteranimator.app.data_folder import CHARACTERS_FOLDER, ready_characters_folder
from characteranimator.app.engine import PipelineEngine
from characteranimator.app.job_events import JobListener
from characteranimator.app.jobs import JobRunner
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.stage_status import StageStatusReader
from characteranimator.app.video_context import VideoContexts
from characteranimator.app.videos import VideoLibrary
from characteranimator.character_kind import CharacterKind
from characteranimator.config import videos_dir
from characteranimator.pipeline import build_registry, pipeline_for
from characteranimator.puppet.check import check_puppet


@dataclass(frozen=True)
class AppServices:
    settings: SettingsStore
    characters: CharacterLibrary
    videos: VideoLibrary
    engine: PipelineEngine
    jobs: JobRunner


def build_characters(
    project_root: Path, settings: SettingsStore, check_model: CharacterCheck
) -> CharacterLibrary:
    return CharacterLibrary(
        ready_characters_folder(project_root),
        {
            CharacterKind.MODEL: check_model,
            CharacterKind.PUPPET: lambda folder: check_puppet(folder, settings.effective().output),
        },
    )


def build_services(
    project_root: Path, check_model: CharacterCheck, listener: JobListener
) -> AppServices:
    """Build them again after `videos_folder` changes in the settings."""
    settings = SettingsStore(project_root / "config.yaml")
    contexts = VideoContexts(project_root, project_root / CHARACTERS_FOLDER, settings)
    registry = build_registry()
    status = StageStatusReader(pipeline_for, registry)
    videos = VideoLibrary(
        videos_dir(settings.load(), project_root),
        lambda folder: status.read(contexts.build(folder)),
    )
    engine = PipelineEngine(
        pipeline_for, registry, lambda video: contexts.build(videos.folder(video))
    )
    characters = build_characters(project_root, settings, check_model)
    return AppServices(settings, characters, videos, engine, JobRunner(engine, listener))
