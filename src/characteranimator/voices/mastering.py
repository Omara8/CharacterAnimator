"""Brings a finished voice track to the wanted loudness without distorting its peaks."""

import re
from dataclasses import dataclass
from pathlib import Path

from characteranimator.core.tools import run_process
from characteranimator.voices.conversion import SoundConverter
from characteranimator.voices.engine import VoiceError

MEASURE_TIMEOUT_SECONDS = 600
# Holding the peaks down makes the track slightly quieter, so later passes make up for it.
PASSES = 3
CLOSE_ENOUGH_LUFS = 0.2
# Peaks between samples are only visible at a higher rate. The limit sits a little under
# -1.5 dB because the final conversion can raise peaks slightly.
LIMITER_RATE = 192000
PEAK_LIMIT_DB = -1.8

# FFmpeg reports -70 when nothing was loud or long enough to measure.
SILENCE_LUFS = -70.0
SUMMARY = re.compile(r"Summary:.*?\bI:\s+(\S+) LUFS.*?Peak:\s+(\S+) dBFS", re.DOTALL)


@dataclass(frozen=True)
class Loudness:
    lufs: float
    peak_db: float


class LoudnessMaster:
    def __init__(self, ffmpeg: Path, converter: SoundConverter):
        self._ffmpeg = ffmpeg
        self._converter = converter

    def master(self, source: Path, target: Path, target_lufs: float) -> Loudness:
        """Write `source` to `target` at the wanted loudness and report what was reached."""
        gain_db = target_lufs - self.measure(source).lufs
        for _ in range(PASSES):
            self._converter.convert(source, target, _filters(gain_db))
            reached = self.measure(target)
            shortfall = target_lufs - reached.lufs
            if abs(shortfall) <= CLOSE_ENOUGH_LUFS:
                break
            gain_db += shortfall
        return reached

    def measure(self, sound: Path) -> Loudness:
        process = run_process(
            self._ffmpeg,
            *("-hide_banner", "-nostats", "-i", str(sound)),
            *("-af", "ebur128=peak=true", "-f", "null", "-"),
            timeout=MEASURE_TIMEOUT_SECONDS,
        )
        if process is None or process.returncode != 0:
            raise VoiceError(f"Could not measure how loud {sound.name} is")
        loudness = _read_summary(process.stderr)
        if loudness.lufs <= SILENCE_LUFS:
            raise VoiceError("The voice is silent or too short", "Write a longer script")
        return loudness


def _read_summary(output: str) -> Loudness:
    summary = SUMMARY.search(output)
    if summary is None:
        raise VoiceError("FFmpeg did not report how loud the voice is", "Update FFmpeg")
    return Loudness(float(summary[1]), float(summary[2]))


def _filters(gain_db: float) -> str:
    limit = 10 ** (PEAK_LIMIT_DB / 20)
    return f"volume={gain_db:.2f}dB,aresample={LIMITER_RATE},alimiter=limit={limit:.4f}:level=0"
