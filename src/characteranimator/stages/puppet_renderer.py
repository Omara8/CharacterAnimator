"""The render stage: draws every frame on the GPU and streams it into the video encoder."""

import time

from characteranimator.config import output_settings
from characteranimator.core.encoder import FfmpegEncoder, FrameFormat, prores_command
from characteranimator.core.graphics import open_graphics
from characteranimator.core.stage import Stage, StageContext, StageError, StageResult
from characteranimator.puppet.curves import Curves
from characteranimator.puppet.renderer import PuppetRenderer
from characteranimator.puppet.rig import load_rig
from characteranimator.stages.common import find_tool, forget_finished_sound


class PuppetRendererStage(Stage):
    requirements = ("cmd:ffmpeg", "python:moderngl")

    def run(self, context: StageContext) -> StageResult:
        if context.puppet_dir is None:
            raise StageError("No puppet was chosen", "Choose a puppet for this video")
        settings = output_settings(context.config)
        rig = load_rig(context.puppet_dir)
        curves = Curves.load(context.video_dir / "curves.npz")
        try:
            gpu = open_graphics()
        except Exception as error:  # the driver raises assorted exception types
            raise StageError(
                f"No graphics context could be created: {error}", "Run 'characteranimator doctor'"
            ) from error
        gpu_name = gpu.info["GL_RENDERER"]
        renderer = PuppetRenderer(gpu, context.puppet_dir, rig, settings)
        started = time.perf_counter()
        try:
            forget_finished_sound(context.video_dir)
            command = prores_command(
                find_tool(context, "ffmpeg"),
                FrameFormat(settings.width, settings.height, curves.fps),
                context.video_dir / "avatar.mov",
            )
            with FfmpegEncoder(command, settings.width, settings.height) as encoder:
                for frame in range(curves.n_frames):
                    context.check_stop()
                    encoder.write(renderer.render(curves.state(frame)))
                    context.progress((frame + 1) / curves.n_frames)
        finally:
            renderer.release()
            gpu.release()
        seconds = time.perf_counter() - started
        return StageResult(
            metrics={
                "frames": curves.n_frames,
                "render_seconds": round(seconds, 2),
                "frames_per_second": round(curves.n_frames / seconds, 1),
                "size": [settings.width, settings.height],
                "gpu": gpu_name,
            }
        )
