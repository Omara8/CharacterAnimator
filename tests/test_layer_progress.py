"""How far the layers of a video are, from what a job tells."""

import pytest

from characteranimator.app.job_events import (
    Job,
    JobFinished,
    JobRequest,
    JobStarted,
    LayerFinished,
    LayerStarted,
    StageProgress,
    StageStarted,
)
from characteranimator.core.manifest import load_manifest
from characteranimator.core.runner import RunReport
from characteranimator.pipeline import MANIFESTS
from characteranimator.window.layer_progress import PLACES, LayerProgress

JOB = Job(1, JobRequest("clip"))


def followed(*events):
    progress = LayerProgress()
    for event in (JobStarted(JOB), *events):
        progress.follow(event)
    return progress


def test_every_layer_counts_the_same_for_the_whole():
    progress = followed(LayerStarted(JOB, "ada", 1, 2), LayerFinished(JOB, "ada"))
    assert progress.overall == 0.5
    progress.follow(LayerStarted(JOB, "ben", 2, 2))
    assert progress.overall == 0.5
    progress.follow(StageProgress(JOB, "overlay", 0.5))
    assert 0.75 < progress.overall < 1


def test_a_step_that_is_not_needed_never_moves_it_back():
    progress = followed(LayerStarted(JOB, "ada", 1, 1), StageProgress(JOB, "overlay", 1))
    before = progress.fraction
    progress.follow(StageStarted(JOB, "film"))
    assert progress.fraction == before


def test_a_failed_layer_is_known_until_the_next_job():
    progress = followed(
        LayerStarted(JOB, "ada", 1, 2),
        LayerFinished(JOB, "ada", "It broke", "Try again"),
        LayerStarted(JOB, "ben", 2, 2),
        LayerFinished(JOB, "ben"),
        JobFinished(JOB, RunReport()),
    )
    assert progress.job is None
    assert progress.ended == {"ada": "It broke. Try again.", "ben": ""}
    progress.follow(JobStarted(Job(2, JobRequest("other"))))
    assert not progress.ended and progress.video == "other"


def test_another_job_changes_nothing():
    progress = followed(LayerStarted(JOB, "ada", 1, 2))
    progress.follow(LayerStarted(Job(2, JobRequest("other")), "ben", 2, 2))
    assert progress.layer == "ada"


@pytest.mark.parametrize("file", MANIFESTS.values(), ids=lambda file: file.stem)
def test_every_real_step_has_a_place(file):
    assert {stage.name for stage in load_manifest(file).stages} <= PLACES.keys()
