"""Runs the real pipeline for a job."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Protocol

from characteranimator.app.errors import AppError
from characteranimator.app.job_events import JobRequest
from characteranimator.app.job_hooks import JobHooks
from characteranimator.app.preview import can_be_drawn, draw_preview, steps_before_filming
from characteranimator.app.video_file import SCRIPT_FILE, read_details
from characteranimator.app.videos import recording_in
from characteranimator.character_kind import kind_of
from characteranimator.core.manifest import Manifest
from characteranimator.core.registry import Registry
from characteranimator.core.runner import Runner, RunReport
from characteranimator.core.stage import StageContext


class VideoMaker:
    """Runs the steps of everything that is filmed by itself: a video or a layer."""

    def __init__(self, manifest_for: Callable[[Path | None], Manifest], registry: Registry):
        """`manifest_for` gives the steps for a character folder."""
        self._manifest_for = manifest_for
        self._registry = registry

    def make(self, context: StageContext, request: JobRequest, hooks: JobHooks) -> RunReport:
        refuse_unready(context)
        context = followed_by(hooks, context)
        steps = self._manifest_for(context.puppet_dir)
        if request.preview:
            steps = steps_before_filming(steps)
        runner = Runner(
            steps,
            self._registry,
            context,
            pause_for_approval=request.pause_for_approval,
            observer=hooks,
        )
        report = runner.run(from_stage=request.from_stage, only=request.only)
        if request.preview and can_be_drawn(report, steps):
            return draw_preview(steps, context, hooks)
        return report

    def approve(self, context: StageContext, stage: str) -> None:
        """Accept a step that waits for approval. The next job carries on after it."""
        try:
            Runner(self._manifest_for(context.puppet_dir), self._registry, context).approve(stage)
        except ValueError as error:
            raise AppError("This step is not waiting for approval") from error


class LayersMaker(Protocol):
    """Makes videos with several characters."""

    def run(self, request: JobRequest, hooks: JobHooks) -> RunReport: ...

    def approve(self, video: str, layer: str, stage: str) -> None: ...


class PipelineEngine:
    def __init__(
        self,
        manifest_for: Callable[[Path | None], Manifest],
        registry: Registry,
        context_of: Callable[[str], StageContext],
        layers: LayersMaker | None = None,
    ):
        """`manifest_for` gives the steps for a character folder, `context_of` a video by name.

        Without `layers`, every video counts as one with a single character.
        """
        self._maker = VideoMaker(manifest_for, registry)
        self._context_of = context_of
        self._layers = layers

    def run(self, request: JobRequest, hooks: JobHooks) -> RunReport:
        context = self._context_of(request.video)
        if self._layers and read_details(context.video_dir).kind == "layered":
            return self._layers.run(request, hooks)
        return self._maker.make(context, request, hooks)

    def approve(self, video: str, stage: str, layer: str | None = None) -> None:
        """Accept a step that waits for approval, in a layer when the video has several."""
        if self._layers and layer:
            self._layers.approve(video, layer, stage)
        else:
            self._maker.approve(self._context_of(video), stage)


def followed_by(hooks: JobHooks, context: StageContext) -> StageContext:
    """The context of a run that tells `hooks` how far it is, and stops when they say so."""
    return replace(context, log=hooks.log, progress=hooks.progress, check_stop=hooks.check_stop)


def refuse_unready(context: StageContext) -> None:
    """Raise when a video lacks something no step can make for it."""
    if not _has_words_or_voice(context.video_dir):
        raise AppError(
            "This video has no script and no recording", "Write a script or add a recording"
        )
    if context.puppet_dir is None:
        raise AppError("No character was chosen", "Choose a character for this video")
    if kind_of(context.puppet_dir) is None:
        raise AppError(
            f"The character '{context.puppet_dir.name}' is no longer there",
            "Choose another character for this video",
        )


def _has_words_or_voice(video_folder: Path) -> bool:
    return (video_folder / SCRIPT_FILE).is_file() or recording_in(video_folder) is not None
