"""The timing stage: when each word is spoken, and which mouth shape is showing."""

import json
from pathlib import Path

import numpy as np

from characteranimator.ai_folder import ai_folder
from characteranimator.config import speech_settings
from characteranimator.core.stage import Stage, StageContext, StageError, StageResult
from characteranimator.script import SCRIPT_FILE, ScriptError, parse_script, read_script
from characteranimator.stages.common import find_tool
from characteranimator.transcribing.heard_text import TRANSCRIPT_FILE, WORDS_FILE
from characteranimator.transcribing.mouth_cues import find_mouth_cues
from characteranimator.transcribing.recogniser import Transcript
from characteranimator.transcribing.samples import SAMPLE_RATE, read_samples
from characteranimator.transcribing.timing import (
    MAX_CORRECTED_FRACTION,
    MAX_UNALIGNED_FRACTION,
    AlignmentError,
    HeardWord,
    TimedWord,
    align_words,
    keep_heard_words,
)
from characteranimator.transcribing.transcriber import transcribe
from characteranimator.transcribing.transcript_text import transcript_text

VOICE_FILE = "voice.wav"


class TimingAnalyzer(Stage):
    """Uses the script when there is one. Without it, the words are the ones that were heard."""

    requirements = ("cmd:rhubarb", "cmd:ffmpeg", "python:faster_whisper")

    def run(self, context: StageContext) -> StageResult:
        samples = read_samples(find_tool(context, "ffmpeg"), context.video_dir / VOICE_FILE)
        duration = len(samples) / SAMPLE_RATE
        script = read_script(context.video_dir)
        transcript = self.transcribe(context, samples)
        if script:
            corrected = (context.video_dir / TRANSCRIPT_FILE).is_file()
            allowed = MAX_CORRECTED_FRACTION if corrected else MAX_UNALIGNED_FRACTION
            timed = _follow_script(script, transcript.words, duration, allowed)
        else:
            timed = _follow_recording(context, transcript.words)
        cues = find_mouth_cues(find_tool(context, "rhubarb"), samples, timed, transcript.language)
        _write_words(context.video_dir / WORDS_FILE, timed)
        _write_cues(context.video_dir / "mouth_cues.json", cues, duration)
        guessed = [w.word for w in timed if not w.aligned]
        context.log(f"timing: {len(timed)} words, {len(guessed)} had their times estimated")
        warnings = [f"Estimated times for: {', '.join(guessed)}"] if guessed else []
        return StageResult(
            warnings=warnings,
            metrics={
                "words": len(timed),
                "estimated": guessed,
                "mouth_cues": len(cues),
                "language": transcript.language,
            },
        )

    def transcribe(self, context: StageContext, samples: np.ndarray) -> Transcript:
        folder = ai_folder(context.config, context.project_root)
        return transcribe(samples, speech_settings(context.config), folder, context.log)


def _follow_script(
    script: str, heard: list[HeardWord], duration: float, most_unaligned: float
) -> list[TimedWord]:
    try:
        return align_words(parse_script(script), heard, duration, most_unaligned)
    except ScriptError as error:
        raise StageError(str(error)) from error
    except AlignmentError as error:
        raise StageError(str(error), "Check the script against the recording") from error


def _follow_recording(context: StageContext, heard: list[HeardWord]) -> list[TimedWord]:
    timed = keep_heard_words(heard)
    if not timed:
        raise StageError("No speech was heard in the recording", "Check that it has a voice in it")
    (context.video_dir / TRANSCRIPT_FILE).write_text(transcript_text(timed), encoding="utf-8")
    context.log(
        "timing: there is no script, so the words come from the recording. If some are wrong, "
        f"correct {TRANSCRIPT_FILE}, save it as {SCRIPT_FILE} and run again"
    )
    return timed


def _write_words(file: Path, words: list[TimedWord]) -> None:
    rows = [
        {
            "word": w.word,
            "start": round(w.start, 3),
            "end": round(w.end, 3),
            "tag": w.tag,
            "camera": w.camera,
            "certainty": round(w.certainty, 2),
        }
        for w in words
    ]
    file.write_text(json.dumps(rows, indent=2), encoding="utf-8")


def _write_cues(file: Path, cues: list[dict], duration: float) -> None:
    data = {
        "metadata": {"soundFile": VOICE_FILE, "duration": round(duration, 2)},
        "mouthCues": cues,
    }
    file.write_text(json.dumps(data, indent=2), encoding="utf-8")
