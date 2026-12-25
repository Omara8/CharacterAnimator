"""The voice stage: write `voice.wav` from the user's recording, or make it from the script."""

from pathlib import Path

from characteranimator.ai_folder import ai_folder
from characteranimator.config import speech_settings, voice_settings
from characteranimator.core.stage import Stage, StageContext, StageError, StageResult
from characteranimator.stages.common import find_tool, probe_audio
from characteranimator.transcribing.heard_sample import words_in_sample
from characteranimator.voices.choice import is_configured
from characteranimator.voices.conversion import SoundConverter
from characteranimator.voices.engine import VoiceEngine
from characteranimator.voices.generator import VoiceGenerator
from characteranimator.voices.mastering import LoudnessMaster
from characteranimator.voices.own_engine import SHARED_ENGINE

RECORDINGS = ("recording.wav", "recording.mp3")
SCRIPT = "script.txt"


class VoiceSource(Stage):
    """A recording always wins over a generated voice."""

    requirements = ("cmd:ffmpeg", "cmd:ffprobe")

    def __init__(self, engine: VoiceEngine | None = None):
        self._engine = engine or SHARED_ENGINE

    def run(self, context: StageContext) -> StageResult:
        target = context.video_dir / "voice.wav"
        recording = _find_recording(context.video_dir)
        if recording:
            result = _use_recording(context, recording, target)
        else:
            result = self._generate(context, target)
        info = probe_audio(find_tool(context, "ffprobe"), target)
        context.log(f"voice: ready, {info.duration:.2f} s")
        result.metrics |= {
            "duration_s": info.duration,
            "sample_rate": info.sample_rate,
            "channels": info.channels,
        }
        return result

    def _generate(self, context: StageContext, target: Path) -> StageResult:
        settings = voice_settings(context.config)
        script = context.video_dir / SCRIPT
        _check_can_generate(script, is_configured(settings))
        ffmpeg = find_tool(context, "ffmpeg")
        converter = SoundConverter(ffmpeg)
        folder = ai_folder(context.config, context.project_root)

        def hear(sample: Path) -> str:
            speech = speech_settings(context.config)
            return words_in_sample(ffmpeg, sample, speech, folder, context.log)

        generator = VoiceGenerator(
            self._engine, converter, LoudnessMaster(ffmpeg, converter), hear, context.log
        )
        words = script.read_text(encoding="utf-8-sig")
        # The engine is closed afterwards, so that filming has the graphics memory to itself.
        with self._engine.awake(folder, context.log, context.check_stop):
            voice = generator.generate(words, settings, context.project_root, target)
        licence = voice.model.licence
        return StageResult(
            warnings=[licence.warning] if licence.warning else [],
            metrics={
                "source": "generated",
                "model": voice.model.id,
                "voice": settings.voice or settings.sample or "the model's own voice",
                "commercial_use": licence.commercial_use.value,
                "spoken_parts": voice.lines,
                "loudness_lufs": voice.loudness.lufs,
                "peak_db": voice.loudness.peak_db,
            },
        )


def _find_recording(video_dir: Path) -> Path | None:
    candidates = (video_dir / name for name in RECORDINGS)
    return next((path for path in candidates if path.is_file()), None)


def _use_recording(context: StageContext, recording: Path, target: Path) -> StageResult:
    SoundConverter(find_tool(context, "ffmpeg")).convert(recording, target)
    return StageResult(metrics={"source": recording.name})


def _check_can_generate(script: Path, configured: bool) -> None:
    if not configured:
        raise StageError(
            "There is no voice yet",
            "Put your recording in the video folder as recording.wav or recording.mp3, or choose "
            "a voice in the settings to have the script spoken for you",
        )
    if not script.is_file():
        raise StageError(
            "There is no script to speak",
            f"Write what should be said in {SCRIPT} in the video folder, or put your recording "
            "there as recording.wav or recording.mp3",
        )
