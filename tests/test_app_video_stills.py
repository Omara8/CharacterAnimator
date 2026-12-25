import os
import shutil
import subprocess

import pytest
from PIL import Image

from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.video_stills import STILL_FILE, VideoStills
from characteranimator.app.video_summary import Progress, VideoSummary


@pytest.fixture
def stills(tmp_path):
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg is not on PATH")
    return VideoStills(SettingsStore(tmp_path / "config.yaml"), tmp_path)


def film(file, colour):
    source = ["-f", "lavfi", "-i", f"color=c={colour}:s=160x90:r=10:d=1"]
    subprocess.run(["ffmpeg", "-y", "-v", "error", *source, str(file)], check=True)
    return file


def summary(folder, finished_file, seconds=1.0):
    return VideoSummary("clip", folder, Progress.READY, "", seconds, finished_file)


def test_an_unfinished_video_has_no_still(tmp_path, stills):
    assert stills.of(summary(tmp_path, None)) is None
    assert list(tmp_path.iterdir()) == []


def test_the_still_is_drawn_once_and_again_for_a_newer_video(tmp_path, stills):
    video = summary(tmp_path, film(tmp_path / "video.mp4", "red"))
    still = stills.of(video)
    assert still == tmp_path / STILL_FILE
    assert Image.open(still).size == (256, 144)
    first = still.stat().st_mtime_ns
    assert stills.of(video).stat().st_mtime_ns == first

    film(video.finished_file, "blue")
    later = still.stat().st_mtime + 10
    os.utime(video.finished_file, (later, later))
    red, _green, blue = Image.open(stills.of(video)).convert("RGB").getpixel((50, 50))
    assert blue > red
    assert [file.name for file in still.parent.iterdir()] == [STILL_FILE.name]


def test_a_voice_longer_than_the_video_still_gives_a_picture(tmp_path, stills):
    video = summary(tmp_path, film(tmp_path / "video.mp4", "red"), seconds=60.0)
    assert stills.of(video).is_file()
