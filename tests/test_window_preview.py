"""The preview tab and its player. The sound is always switched off here."""

import os
import shutil
import subprocess
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtWidgets import QApplication

from characteranimator.app.job_events import (
    Job,
    JobFailed,
    JobFinished,
    JobNeedsApproval,
    JobRequest,
    JobStarted,
    JobStopped,
    StageProgress,
    StageStarted,
)
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.video_choices import VideoChoices
from characteranimator.app.videos import VideoLibrary
from characteranimator.window.job_bar import JobBar, JobEvents
from characteranimator.window.models_work import ModelWork
from characteranimator.window.needs_card import NeedsCard
from characteranimator.window.preview_tab import PreviewTab
from fake_downloads import FakeDownloads

WAIT_S = 5


class Now:
    """Does background work at once."""

    def run(self, work, then, _failed):
        then(work())


class FakeJobs:
    current, waiting = None, ()

    def __init__(self):
        self.asked, self.stopped = [], []

    def submit(self, request):
        self.asked.append(request)
        return Job(len(self.asked), request)

    def stop(self, job):
        self.stopped.append(job)


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def film(tmp_path_factory):
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg is not on PATH")
    file = tmp_path_factory.mktemp("film") / "preview.mp4"
    source = ["-f", "lavfi", "-i", "color=c=red:s=160x90:r=10:d=1"]
    silence = ["-f", "lavfi", "-i", "anullsrc=d=1", "-shortest"]
    subprocess.run(["ffmpeg", "-v", "error", *source, *silence, str(file)], check=True)
    return file


@pytest.fixture
def world(tmp_path):
    videos = VideoLibrary(tmp_path / "videos", lambda _: [])
    videos.create("clip")
    jobs, events = FakeJobs(), JobEvents()
    choices = VideoChoices(videos, SettingsStore(tmp_path / "config.yaml"))
    needs = NeedsCard(lambda _video: [], ModelWork(FakeDownloads(is_complete=True), Now()))
    tab = PreviewTab(videos, choices, jobs, events, Now(), needs)
    tab._player._sound.setMuted(True)
    tab.show()
    yield SimpleNamespace(tab=tab, videos=videos, jobs=jobs, events=events)
    tab.close()


def wait_until(ready):
    end = time.monotonic() + WAIT_S
    while not ready() and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)
    assert ready()


def test_a_preview_can_be_made_followed_and_stopped(world):
    tab = world.tab
    tab.open_video("clip")
    assert tab._views.currentWidget() is tab._empty
    tab._make.click()
    job = Job(1, JobRequest("clip", preview=True))
    assert world.jobs.asked == [job.request]
    assert tab._step.words == "Waiting for its turn"
    progress = StageProgress(job, "preview", 0.4)
    for event in (JobStarted(job), StageStarted(job, "preview"), progress):
        world.events.happened.emit(event)
    assert (tab._step.words, tab._bar.fraction) == ("Preview", 0.4)
    tab._stop.click()
    assert world.jobs.stopped == [job]
    world.events.happened.emit(JobStopped(job))
    assert "no new preview" in tab._message.words
    assert tab._views.currentWidget() is tab._empty


def test_a_failure_shows_what_to_do(world):
    world.tab.open_video("clip")
    job = Job(1, JobRequest("clip", preview=True))
    world.events.happened.emit(JobFailed(job, "No voice", "Add one"))
    assert world.tab._message.words == "No voice. Add one"


def test_waiting_for_approval_ends_the_progress(world):
    world.tab.open_video("clip")
    world.tab._make.click()
    job = Job(1, JobRequest("clip", preview=True))
    world.events.happened.emit(JobNeedsApproval(job, "voice"))
    assert world.tab._message.words == "Voice waits for approval"
    assert world.tab._views.currentWidget() is world.tab._empty


def test_making_the_full_video_does_not_touch_the_preview(world):
    world.tab.open_video("clip")
    world.events.happened.emit(JobFailed(Job(1, JobRequest("clip")), "No voice"))
    assert world.tab._message.isHidden()


def test_the_preview_plays_and_lets_go_of_its_file(world, film):
    tab, player = world.tab, world.tab._player
    file = world.videos.folder("clip") / "preview.mp4"
    shutil.copy(film, file)
    tab.open_video("clip")
    wait_until(lambda: player._position.maximum() > 900)
    assert not player._media.isPlaying(), "it must never start by itself"
    assert "changed" in tab._message.words
    wait_until(lambda: not player._screen.is_empty)
    player._toggle.click()
    assert player._toggle.toolTip() == "Pause"
    wait_until(lambda: player._position.value() > 200)
    player._toggle.click()
    assert player._toggle.toolTip() == "Play"
    tab.hide()
    assert player._screen.is_empty
    world.videos.rename("clip", "renamed")


def test_the_file_can_be_replaced_while_a_new_one_is_made(world, film):
    file = world.videos.folder("clip") / "preview.mp4"
    shutil.copy(film, file)
    world.tab.open_video("clip")
    wait_until(lambda: world.tab._player._position.maximum() > 900)
    world.tab._again.click()
    newer = file.with_name("newer.mp4")
    shutil.copy(film, newer)
    os.replace(newer, file)
    job = Job(1, JobRequest("clip", preview=True))
    world.events.happened.emit(JobFinished(job, None))
    wait_until(lambda: world.tab._views.currentWidget() is world.tab._ready)


def test_the_bar_names_a_preview_and_ignores_a_video_that_never_started():
    events = JobEvents()
    bar = JobBar(events, lambda _job: None)
    job, waiting = Job(1, JobRequest("clip", preview=True)), Job(2, JobRequest("other"))
    events.happened.emit(JobStarted(job))
    events.happened.emit(StageStarted(job, "preview"))
    events.happened.emit(JobStopped(waiting))
    assert (bar._title.text(), bar._step.text()) == ("The preview of clip", "Preview")
    events.happened.emit(JobFinished(job, None))
    assert bar._title.text() == "The preview of clip is finished"
