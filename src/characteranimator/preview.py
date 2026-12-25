"""A quick 540p preview with the voice, for checking motion and sync before the full video."""

import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import moderngl

from characteranimator.character_kind import MODEL_FILE, CharacterKind, kind_of
from characteranimator.config import OutputSettings, PerformanceSettings, performance_settings
from characteranimator.core.encoder import (
    PREVIEW_BACKGROUND,
    FfmpegEncoder,
    FrameFormat,
    preview_command,
)
from characteranimator.core.graphics import open_graphics
from characteranimator.core.stage import StageContext, StageError
from characteranimator.figure.backdrop import Backdrop
from characteranimator.figure.character import load_character
from characteranimator.figure.performance_file import Performance
from characteranimator.figure.placement import placement_for
from characteranimator.figure.renderer import FigureRenderer
from characteranimator.performance.plan import Plan
from characteranimator.puppet.curves import Curves
from characteranimator.puppet.renderer import PuppetRenderer
from characteranimator.puppet.rig import load_rig
from characteranimator.stages.acting import PERFORMANCE_FILE, PLAN_FILE
from characteranimator.stages.common import find_tool
from characteranimator.stages.figure_filming import backdrop_for

PREVIEW_HEIGHT = 540
PREVIEW_FILE = "preview.mp4"
CURVES_FILE = "curves.npz"
DRAWN_FROM = frozenset({"voice.wav", PLAN_FILE, PERFORMANCE_FILE, CURVES_FILE})


@dataclass(frozen=True)
class Footage:
    fps: int
    count: int
    frames: Iterator[bytes]
    voice_starts_s: float = 0.0


def preview_settings(full: OutputSettings) -> OutputSettings:
    """The same picture at 540 lines high (width kept even, as the video format needs)."""
    width = round(PREVIEW_HEIGHT * full.width / full.height / 2) * 2
    return full.model_copy(update={"width": width, "height": PREVIEW_HEIGHT})


def _made_earlier(context: StageContext, name: str) -> Path:
    file = context.video_dir / name
    if not file.is_file():
        raise StageError("There is nothing to preview yet", "Run 'characteranimator make' first")
    return file


def _puppet(context: StageContext, gpu: moderngl.Context, size: OutputSettings) -> Footage:
    curves = Curves.load(_made_earlier(context, CURVES_FILE))
    renderer = PuppetRenderer(gpu, context.puppet_dir, load_rig(context.puppet_dir), size)
    frames = (renderer.render(curves.state(i)) for i in range(curves.n_frames))
    return Footage(curves.fps, curves.n_frames, frames)


def _figure(context: StageContext, gpu: moderngl.Context, size: OutputSettings) -> Footage:
    performance = Performance.load(_made_earlier(context, PERFORMANCE_FILE))
    lead_s = Plan.load(_made_earlier(context, PLAN_FILE)).lead_s
    character = load_character(context.puppet_dir / MODEL_FILE)
    settings = performance_settings(context.config)
    placement = placement_for(settings, size.width, size.height)
    renderer = FigureRenderer(
        gpu,
        character,
        *placement.picture_size,
        backdrop=backdrop_for(settings),
        microphone=settings.microphone_side,
    )
    frames = (
        placement.place(renderer.render(performance.frame(i))) for i in range(len(performance))
    )
    return Footage(performance.fps, len(performance), frames, lead_s)


FOOTAGE = {CharacterKind.PUPPET: _puppet, CharacterKind.MODEL: _figure}


def _replace(draft: Path, output: Path) -> None:
    try:
        os.replace(draft, output)
    except PermissionError as error:
        raise StageError(
            f"{output.name} is open in another program", "Close it there and try again"
        ) from error


def _behind(settings: PerformanceSettings) -> str:
    """The colour that is seen through the pictures, for FFmpeg."""
    backdrop = backdrop_for(settings)
    return PREVIEW_BACKGROUND if backdrop is Backdrop.TRANSPARENT else backdrop.for_ffmpeg


def render_preview(context: StageContext, settings: OutputSettings) -> Path:
    """Draw the finished motion small and write `preview.mp4` next to it, or leave the old one."""
    kind = kind_of(context.puppet_dir) if context.puppet_dir else None
    if kind is None:
        raise StageError("No character was chosen", "Choose a character for this video")
    small = preview_settings(settings)
    output = context.video_dir / PREVIEW_FILE
    draft = output.with_name(f"draft-{PREVIEW_FILE}")
    gpu = open_graphics()
    try:
        footage = FOOTAGE[kind](context, gpu, small)
        command = preview_command(
            find_tool(context, "ffmpeg"),
            FrameFormat(small.width, small.height, footage.fps),
            context.video_dir / "voice.wav",
            draft,
            footage.count / footage.fps,
            footage.voice_starts_s,
            _behind(performance_settings(context.config)),
        )
        with FfmpegEncoder(command, small.width, small.height) as encoder:
            for number, frame in enumerate(footage.frames, start=1):
                encoder.write(frame)
                context.check_stop()  # after a write: FFmpeg never ends when it got no picture
                context.progress(number / footage.count)
        _replace(draft, output)
    finally:
        gpu.release()
        draft.unlink(missing_ok=True)
    return output
