"""The two ways to draw a 3D character: transparent, or as a finished video on a plain colour."""

import json
import time
from abc import abstractmethod
from collections.abc import Callable
from pathlib import Path
from typing import ClassVar

from characteranimator.character_kind import MODEL_FILE
from characteranimator.config import PerformanceSettings, output_settings, performance_settings
from characteranimator.core.encoder import h264_command, prores_command, voice_for
from characteranimator.core.stage import Stage, StageContext, StageResult
from characteranimator.figure.backdrop import Backdrop
from characteranimator.figure.filming import FilmJob, FrameFormat, film
from characteranimator.figure.placement import placement_for
from characteranimator.stages.acting import PERFORMANCE_FILE, PLAN_FILE
from characteranimator.stages.common import find_tool, forget_finished_sound, run_ffmpeg
from characteranimator.stages.exporter import Exporter


def backdrop_for(settings: PerformanceSettings) -> Backdrop:
    return Backdrop(settings.background)


class _Filming(Stage):
    """Draws the performance in pieces, then joins them. After a stop it goes on where it was."""

    requirements = ("cmd:ffmpeg", "python:moderngl")
    is_transparent: ClassVar[bool]
    piece_suffix: ClassVar[str]
    command: ClassVar[Callable[..., list[str]]]

    @abstractmethod
    def _finish(self, context: StageContext, listing: Path) -> list[str]:
        """FFmpeg arguments that turn the listed pieces into the finished file."""

    def applies(self, context: StageContext) -> bool:
        return performance_settings(context.config).is_transparent == self.is_transparent

    def run(self, context: StageContext) -> StageResult:
        output = output_settings(context.config)
        settings = performance_settings(context.config)
        plan = json.loads((context.video_dir / PLAN_FILE).read_text(encoding="utf-8"))
        frames = round(plan["duration"] * plan["fps"])
        ffmpeg = find_tool(context, "ffmpeg")
        job = FilmJob(
            model=context.puppet_dir / MODEL_FILE,
            performance=context.video_dir / PERFORMANCE_FILE,
            frame=FrameFormat(output.width, output.height, plan["fps"]),
            placement=placement_for(settings, output.width, output.height),
            backdrop=backdrop_for(settings),
            ffmpeg=ffmpeg,
            command=type(self).command,
            suffix=self.piece_suffix,
            microphone=settings.microphone_side,
        )

        def join(pieces: list[Path]) -> None:
            listing = pieces[0].with_name("pieces.txt")
            lines = [f"file '{piece.name}'\n" for piece in pieces]
            listing.write_text("".join(lines), encoding="utf-8")
            forget_finished_sound(context.video_dir)
            run_ffmpeg(ffmpeg, self._finish(context, listing), "join the video")

        context.log(f"film: {frames} frames in all")
        started = time.perf_counter()
        filmed = film(job, frames, join, context.progress, context.check_stop)
        seconds = time.perf_counter() - started
        if filmed.reused_frames:
            context.log(f"film: {filmed.reused_frames} frames were kept from before the stop")
        return StageResult(
            metrics={
                "frames": frames,
                "render_seconds": round(seconds, 1),
                "reused_frames": filmed.reused_frames,
                "frames_per_second": round((frames - filmed.reused_frames) / seconds, 1),
                "size": [output.width, output.height],
                "gpu": filmed.card,
            }
        )


class OverlayFilming(_Filming):
    """A transparent video the same length as the voice, for an editing program."""

    is_transparent = True
    piece_suffix = ".mov"
    command = staticmethod(prores_command)

    def _finish(self, context: StageContext, listing: Path) -> list[str]:
        pieces = ("-f", "concat", "-safe", "0", "-i", str(listing))
        return [*pieces, "-c", "copy", str(context.video_dir / "avatar.mov")]


class SceneFilming(_Filming):
    """A finished video on a plain colour, with the voice."""

    is_transparent = False
    piece_suffix = ".mp4"
    command = staticmethod(h264_command)

    def _finish(self, context: StageContext, listing: Path) -> list[str]:
        plan = json.loads((context.video_dir / PLAN_FILE).read_text(encoding="utf-8"))
        seconds = round(plan["duration"] * plan["fps"]) / plan["fps"]
        pieces = ("-f", "concat", "-safe", "0", "-i", str(listing))
        voice = ("-i", str(context.video_dir / "voice.wav"))
        sound = voice_for(seconds, "256k", plan["lead_s"])
        target = context.video_dir / "video.mp4"
        streams = ("-map", "0:v", "-map", "1:a", "-c:v", "copy")
        return [*pieces, *voice, *streams, *sound, "-movflags", "+faststart", str(target)]


class OverlayExporter(Exporter):
    """Only a transparent video is handed over; one on a plain colour is already finished."""

    def applies(self, context: StageContext) -> bool:
        settings = performance_settings(context.config)
        return settings.is_transparent and super().applies(context)
