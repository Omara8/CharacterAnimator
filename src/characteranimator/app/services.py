"""Puts the real parts together for the window."""

from dataclasses import dataclass
from pathlib import Path

from characteranimator.app.characters import CharacterCheck, CharacterLibrary
from characteranimator.app.data_folder import CHARACTERS_FOLDER, ready_characters_folder
from characteranimator.app.engine import PipelineEngine, VideoMaker
from characteranimator.app.errors import AppError
from characteranimator.app.job_events import JobListener
from characteranimator.app.jobs import JobRunner
from characteranimator.app.layered_engine import LayeredEngine
from characteranimator.app.layered_videos import LayeredVideos
from characteranimator.app.line_voices import LineVoices
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.stage_status import StageStatus, StageStatusReader
from characteranimator.app.video_context import VideoContexts
from characteranimator.app.video_file import read_details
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
    layered: LayeredVideos  # the same videos, for those with several characters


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
    characters = build_characters(project_root, settings, check_model)

    def steps_of(folder: Path) -> list[StageStatus]:
        return status.read(contexts.build(folder))

    def read_status(folder: Path) -> list[StageStatus]:
        is_layered = read_details(folder).kind == "layered"
        return layered.stages(folder) if is_layered else steps_of(folder)

    def name_of(character: str) -> str:
        try:
            return characters.get(character).name
        except AppError:
            return character  # it is no longer there

    videos = VideoLibrary(videos_dir(settings.load(), project_root), read_status)
    layered = LayeredVideos(videos, steps_of, name_of)
    layers = LayeredEngine(
        layered,
        VideoMaker(pipeline_for, registry),
        contexts.build,
        LineVoices(pipeline_for, registry),
    )
    engine = PipelineEngine(
        pipeline_for, registry, lambda video: contexts.build(videos.folder(video)), layers
    )
    jobs = JobRunner(engine, listener)
    return AppServices(settings, characters, videos, engine, jobs, layered)
