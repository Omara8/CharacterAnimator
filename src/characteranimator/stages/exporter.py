"""The export stage: what to hand over once the video exists."""

import soundfile

from characteranimator.config import export_settings, output_settings, performance_settings
from characteranimator.core.encoder import FrameFormat, plain_colour_arguments
from characteranimator.core.stage import Stage, StageContext, StageError, StageResult
from characteranimator.export import resolve
from characteranimator.export.fcpxml import build_fcpxml
from characteranimator.figure.backdrop import Backdrop
from characteranimator.stages.common import find_tool, finished_sound, run_ffmpeg

TIMELINE_FILE = "timeline.fcpxml"
FINISHED_FILE = "video.mp4"
ADDED = {
    "resolve-new": "a new Resolve project was made",
    "resolve-open": "added on new tracks of the timeline that is open in Resolve",
}


class Exporter(Stage):
    """On a plain background: a full video in that colour, with the voice. On a transparent one,
    the mode decides: `video` (nothing more), `file` (timeline.fcpxml), `resolve-new`,
    `resolve-open`.

    A Resolve mode that cannot run writes the timeline file instead and says why, so the
    rendered video is never lost. With `export.strict` it fails after writing the file.
    """

    requirements = ("cmd:ffmpeg", "python:soundfile")

    def applies(self, context: StageContext) -> bool:
        is_transparent = performance_settings(context.config).is_transparent
        return not is_transparent or export_settings(context.config).mode != "video"

    def run(self, context: StageContext) -> StageResult:
        backdrop = Backdrop(performance_settings(context.config).background)
        if backdrop is not Backdrop.TRANSPARENT:
            return self._lay_on(backdrop, context)
        settings = export_settings(context.config)
        output = output_settings(context.config)
        voice = finished_sound(context.video_dir)
        info = soundfile.info(voice)
        name = settings.project_name or context.video_dir.name
        timeline = context.video_dir / TIMELINE_FILE
        timeline.write_text(
            build_fcpxml(
                name=name,
                avatar=context.video_dir / "avatar.mov",
                voice=voice,
                fps=output.fps,
                width=output.width,
                height=output.height,
                frames=round(info.duration * output.fps),
                audio_rate=info.samplerate,
            ),
            encoding="utf-8",
        )
        metrics = {"mode": settings.mode, "timeline": timeline.name}
        if settings.mode == "file":
            context.log(
                f"export: wrote {timeline.name}. Import it in Resolve with File > Import > Timeline"
            )
            return StageResult(metrics=metrics)
        reason = self._send_to_resolve(context, settings.mode, name, metrics)
        if not reason:
            context.log(f"export: {ADDED[settings.mode]}")
            return StageResult(metrics=metrics)
        message = f"{reason}. The timeline file was written instead: {timeline}"
        if settings.strict:
            raise StageError(message, "Use the timeline file, or turn `export.strict` off")
        context.log(f"export: {message}")
        metrics["fell_back_to_file"] = True
        return StageResult(warnings=[message], metrics=metrics)

    def _lay_on(self, backdrop: Backdrop, context: StageContext) -> StageResult:
        output = output_settings(context.config)
        voice = finished_sound(context.video_dir)
        arguments = plain_colour_arguments(
            context.video_dir / "avatar.mov",
            voice,
            FrameFormat(output.width, output.height, output.fps),
            round(soundfile.info(voice).duration * output.fps) / output.fps,
            backdrop.for_ffmpeg,
            context.video_dir / FINISHED_FILE,
        )
        run_ffmpeg(find_tool(context, "ffmpeg"), arguments, f"make the {backdrop} screen video")
        context.log(f"export: made {FINISHED_FILE}, a full video on a {backdrop} screen")
        return StageResult(metrics={"background": str(backdrop), "video": FINISHED_FILE})

    def _send_to_resolve(self, context: StageContext, mode: str, name: str, metrics: dict) -> str:
        app, reason = resolve.connect()
        if app is None:
            return reason
        metrics["resolve_edition"] = resolve.edition(app)
        if mode == "resolve-new":
            return resolve.import_into_new_project(app, name, context.video_dir / TIMELINE_FILE)
        avatar, voice = context.video_dir / "avatar.mov", finished_sound(context.video_dir)
        return resolve.add_to_open_timeline(app, name, avatar, voice)
