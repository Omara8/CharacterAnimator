"""Helpers shared by the stages."""

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from characteranimator.core.processes import NO_WINDOW
from characteranimator.core.stage import StageContext, StageError
from characteranimator.core.tools import ToolPathError, locate, run_process

VOICE_FILE = "voice.wav"  # as it was spoken; the mouth follows this one
SOUND_FILE = "sound.wav"  # as it is heard, once a video had a voice preset or sound inside


def finished_sound(video_dir: Path) -> Path:
    """What is heard in the finished video."""
    sound = video_dir / SOUND_FILE
    return sound if sound.is_file() else video_dir / VOICE_FILE


def forget_finished_sound(video_dir: Path) -> None:
    """For a step that films again: the new film does not have the finished sound yet, and without
    this file the sound step puts it in."""
    sound = video_dir / SOUND_FILE
    try:
        sound.unlink(missing_ok=True)
    except PermissionError as error:
        raise _is_open(sound) from error


def replace_file(draft: Path, target: Path) -> None:
    try:
        os.replace(draft, target)
    except PermissionError as error:
        raise _is_open(target) from error


def _is_open(file: Path) -> StageError:
    return StageError(f"{file.name} is open in another program", "Close it there and try again")


def find_tool(context: StageContext, name: str) -> Path:
    try:
        found = locate(name, context.tool_paths.get(name), context.project_root)
    except ToolPathError as error:
        raise StageError(str(error)) from error
    if found is None:
        raise StageError(f"The program '{name}' was not found", "Run 'characteranimator doctor'")
    return found.path


def run_ffmpeg(ffmpeg: Path, arguments: list[str], purpose: str) -> None:
    """Run FFmpeg to the end. `purpose` completes "FFmpeg could not ..." when it fails."""
    command = [str(ffmpeg), "-y", "-v", "error", *arguments]
    process = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        errors="replace",
        creationflags=NO_WINDOW,
    )
    if process.returncode != 0:
        raise StageError(f"FFmpeg could not {purpose}: {process.stderr.strip()[-600:]}")


@dataclass(frozen=True)
class AudioInfo:
    duration: float
    sample_rate: int
    channels: int


def probe_audio(ffprobe: Path, audio: Path) -> AudioInfo:
    process = run_process(
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=sample_rate,channels:format=duration",
        "-of",
        "json",
        str(audio),
    )
    if process is None or process.returncode != 0:
        detail = process.stderr.strip() if process else "ffprobe could not run"
        raise StageError(f"Could not read {audio.name}: {detail}")
    data = json.loads(process.stdout)
    if not data.get("streams"):
        raise StageError(f"{audio.name} has no audio in it")
    stream = data["streams"][0]
    return AudioInfo(
        float(data["format"]["duration"]), int(stream["sample_rate"]), int(stream["channels"])
    )
