"""The director stage: words, mouth shapes and the voice in, `curves.npz` out."""

import json

import soundfile

from characteranimator.config import director_settings, output_settings
from characteranimator.core.stage import Stage, StageContext, StageError, StageResult
from characteranimator.director.build import build_curves
from characteranimator.puppet.rig import load_rig
from characteranimator.script import BASE_POSE, ScriptError, parse_script, read_script


def _check_tags(script: str, poses: list[str]) -> None:
    try:
        parse_script(script, poses)
    except ScriptError as error:
        raise StageError(str(error)) from error


class AnimationDirector(Stage):
    requirements = ("python:soundfile",)

    def run(self, context: StageContext) -> StageResult:
        if context.puppet_dir is None:
            raise StageError("No puppet was chosen", "Choose a puppet for this video")
        rig = load_rig(context.puppet_dir)
        script = read_script(context.video_dir)
        if script:
            _check_tags(script, list(rig.poses))
        words = json.loads((context.video_dir / "words.json").read_text(encoding="utf-8"))
        words = [word | {"tag": word["tag"] or BASE_POSE} for word in words]
        cues = json.loads((context.video_dir / "mouth_cues.json").read_text(encoding="utf-8"))
        samples, sample_rate = soundfile.read(context.video_dir / "voice.wav", dtype="float32")
        curves, report = build_curves(
            rig,
            words,
            cues["mouthCues"],
            samples,
            sample_rate,
            output_settings(context.config).fps,
            director_settings(context.config),
        )
        curves.save(context.video_dir / "curves.npz")
        (context.video_dir / "director_report.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
        context.log(
            f"director: {curves.n_frames} frames, {len(report['pose_changes'])} pose changes, "
            f"{report['blinks']} blinks"
        )
        return StageResult(
            metrics={
                "frames": curves.n_frames,
                "pose_changes": len(report["pose_changes"]),
                "blinks": report["blinks"],
            }
        )
