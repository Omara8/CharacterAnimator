from queue import Queue
from threading import Event

import pytest

from characteranimator.app.engine import PipelineEngine
from characteranimator.app.errors import AppError
from characteranimator.app.job_events import (
    JobFinished,
    JobRequest,
    JobStarted,
    JobStopped,
    StageFinished,
    StageProgress,
    StageStarted,
)
from characteranimator.app.jobs import JobRunner
from characteranimator.app.services import build_services
from characteranimator.core.manifest import Manifest
from characteranimator.core.registry import Registry
from characteranimator.core.runner import RAN, StageOutcome
from characteranimator.core.stage import Stage, StageContext, StageResult

WAIT_S = 5

MANIFEST = Manifest.model_validate(
    {
        "sources": ["script.txt"],
        "stages": [{"name": "a", "tool": "a", "inputs": ["script.txt"], "outputs": ["a.txt"]}],
    }
)


def engine_with(stage_class, context):
    registry = Registry()
    registry.register("a", stage_class)
    return PipelineEngine(lambda _character: MANIFEST, registry, lambda _video: context)


@pytest.fixture
def context(tmp_path):
    character = tmp_path / "vex"
    character.mkdir()
    (character / "model.glb").write_bytes(b"glTF")
    video = tmp_path / "video"
    video.mkdir()
    (video / "script.txt").write_text("hello", encoding="utf-8")
    return StageContext(video, tmp_path, {}, {}, character)


def test_a_real_run_reports_to_the_listener(context):
    class Write(Stage):
        def run(self, context):
            context.progress(1.0)
            (context.video_dir / "a.txt").write_text("x", encoding="utf-8")
            return StageResult()

    events = Queue()
    jobs = JobRunner(engine_with(Write, context), events.put)
    job = jobs.submit(JobRequest("video"))
    seen = [events.get(timeout=WAIT_S) for _ in range(5)]
    assert seen[:4] == [
        JobStarted(job),
        StageStarted(job, "a"),
        StageProgress(job, "a", 1.0),
        StageFinished(job, StageOutcome("a", RAN)),
    ]
    assert isinstance(seen[4], JobFinished)
    assert jobs.close(WAIT_S)


def test_a_stopped_step_leaves_no_checkpoint(context):
    running = Event()

    class Endless(Stage):
        def run(self, context):
            running.set()
            while True:
                context.check_stop()

    events = Queue()
    jobs = JobRunner(engine_with(Endless, context), events.put)
    job = jobs.submit(JobRequest("video"))
    assert running.wait(WAIT_S)
    jobs.stop(job)
    seen = [events.get(timeout=WAIT_S) for _ in range(3)]
    assert seen[-1] == JobStopped(job)
    assert not (context.video_dir / "checkpoints" / "a.json").exists()
    assert jobs.close(WAIT_S)


class Unused(Stage):
    def run(self, _context):
        raise AssertionError("must not run")


def test_a_video_without_words_or_voice_is_refused(context):
    (context.video_dir / "script.txt").unlink()
    with pytest.raises(AppError, match="no script and no recording"):
        engine_with(Unused, context).run(JobRequest("video"), hooks=None)


def test_a_lost_character_is_refused(context):
    (context.puppet_dir / "model.glb").unlink()
    with pytest.raises(AppError, match="'vex' is no longer there"):
        engine_with(Unused, context).run(JobRequest("video"), hooks=None)


def test_approving_a_step_that_does_not_wait(context):
    with pytest.raises(AppError, match="not waiting"):
        engine_with(Unused, context).approve("video", "a")


def test_the_real_parts_fit_together(tmp_path):
    services = build_services(tmp_path, lambda _path: [], lambda _event: None)
    glb = tmp_path / "vex.glb"
    glb.write_bytes(b"glTF")
    character = services.characters.add_model(glb)
    video = services.videos.create("one", character.id)
    assert video.problem == ""
    assert video.folder.parent == tmp_path / "videos"
    assert [status.stage for status in video.stages][0] == "voice"
    assert services.jobs.close(WAIT_S)
