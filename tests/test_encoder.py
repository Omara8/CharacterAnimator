"""The hand-over of pictures to FFmpeg when something goes wrong."""

import shutil
import time
from pathlib import Path

import pytest

from characteranimator.core.encoder import FfmpegEncoder, FrameFormat, preview_command, voice_for


def test_a_failure_before_the_first_picture_does_not_hang(tmp_path):
    never_ends = ["-f", "lavfi", "-i", "color=s=16x16:r=30"]
    voice = tmp_path / "voice.wav"
    ffmpeg = Path(shutil.which("ffmpeg"))
    command = preview_command(ffmpeg, FrameFormat(16, 16, 30), voice, tmp_path / "out.mp4", 1, 0)
    at = command.index(str(voice)) - 1
    command[at : at + 2] = never_ends
    started = time.monotonic()
    with pytest.raises(ZeroDivisionError), FfmpegEncoder(command, 16, 16):
        raise ZeroDivisionError
    assert time.monotonic() - started < 5


def test_the_silence_after_the_voice_has_an_end():
    arguments = voice_for(2.5, "256k", 0.25)
    assert arguments[arguments.index("-t") + 1] == "2.500000"
    assert "adelay=250" in arguments[1]
    assert "-shortest" not in arguments  # it sometimes never ends
