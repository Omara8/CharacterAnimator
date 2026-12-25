from datetime import UTC, datetime

import numpy as np
import pytest
import soundfile

from characteranimator.app.stage_status import StageState, StageStatus
from characteranimator.app.video_file import VideoDetails
from characteranimator.app.video_summary import Progress, summarise
from characteranimator.app.videos import Video


def video(folder, *states, has_script=True, problem=""):
    stages = [
        StageStatus(f"step{number}", state, "why", datetime(2026, 12, 22, 12, tzinfo=UTC))
        for number, state in enumerate(states)
    ]
    return Video("clip", folder, VideoDetails(), has_script, None, stages, problem)


@pytest.mark.parametrize(
    ("states", "expected"),
    [
        ((), Progress.WAITING),
        ((StageState.DONE, StageState.NOT_NEEDED), Progress.READY),
        ((StageState.DONE, StageState.WAITING), Progress.WAITING),
        ((StageState.OUT_OF_DATE, StageState.WAITING), Progress.OUT_OF_DATE),
        ((StageState.FAILED, StageState.WAITING), Progress.FAILED),
    ],
)
def test_the_most_urgent_step_decides(tmp_path, states, expected):
    assert summarise(video(tmp_path, *states)).progress is expected


def test_the_note_says_why(tmp_path):
    assert "Step0 failed: why" in summarise(video(tmp_path, StageState.FAILED)).note
    assert "22 Dec 2026" in summarise(video(tmp_path, StageState.DONE)).note
    assert "No script" in summarise(video(tmp_path, has_script=False)).note
    assert summarise(video(tmp_path, problem="broken")).note == "broken"


def test_length_and_finished_file_come_from_the_folder(tmp_path):
    empty = summarise(video(tmp_path))
    assert (empty.seconds, empty.finished_file) == (None, None)
    soundfile.write(tmp_path / "voice.wav", np.zeros(16000), 8000)
    (tmp_path / "video.mp4").touch()
    summary = summarise(video(tmp_path))
    assert (summary.seconds, summary.finished_file) == (2.0, tmp_path / "video.mp4")
