"""Converts any sound file to the format every later step expects: 48 kHz, 16-bit."""

from pathlib import Path

from characteranimator.core.tools import run_process
from characteranimator.voices.engine import VoiceError

SAMPLE_RATE = 48000
CONVERT_TIMEOUT_SECONDS = 600


class SoundConverter:
    def __init__(self, ffmpeg: Path):
        self._ffmpeg = ffmpeg

    def convert(self, source: Path, target: Path, filters: str = "anull") -> None:
        """Write `source` to `target`, passing it through FFmpeg audio filters on the way."""
        process = run_process(
            self._ffmpeg,
            *("-y", "-v", "error", "-i", str(source), "-vn", "-af", filters),
            *("-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", str(target)),
            timeout=CONVERT_TIMEOUT_SECONDS,
        )
        if process is None or process.returncode != 0:
            detail = process.stderr.strip() if process else "ffmpeg did not finish"
            raise VoiceError(
                f"Could not convert {source.name}: {detail}",
                "Check that the file plays, or save it again as a WAV file",
            )
