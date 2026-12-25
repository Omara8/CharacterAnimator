from queue import Queue
from threading import Event

import pytest

from characteranimator.app.errors import AppError
from characteranimator.app.job_events import (
    JobFailed,
    JobFinished,
    JobNeedsApproval,
    JobRequest,
    JobStarted,
    JobStopped,
    LogLine,
    StageFinished,
    StageProgress,
    StageStarted,
)
from characteranimator.app.jobs import JobRunner
from characteranimator.core.runner import AWAITING_APPROVAL, FAILED, RAN, RunReport, StageOutcome

WAIT_S = 5
ENDINGS = (JobFinished, JobFailed, JobStopped, JobNeedsApproval)


class FakeEngine:
    """Does what the test put under a video's name, and finishes at once for any other."""

    def __init__(self):
        self.scripts = {}

    def run(self, request, hooks):
        script = self.scripts.get(request.video)
        return script(hooks) if script else RunReport()


class Listener:
    def __init__(self):
        self.events = Queue()

    def __call__(self, event):
        self.events.put(event)

    def until_end(self):
        """Every event up to and including the next end of a job."""
        seen = [self.events.get(timeout=WAIT_S)]
        while not isinstance(seen[-1], ENDINGS):
            seen.append(self.events.get(timeout=WAIT_S))
        return seen


@pytest.fixture
def engine():
    return FakeEngine()


@pytest.fixture
def listener():
    return Listener()


@pytest.fixture
def jobs(engine, listener):
    runner = JobRunner(engine, listener)
    yield runner
    assert runner.close(WAIT_S)


def busy_until_stopped(running):
    def script(hooks):
        running.set()
        while True:
            hooks.check_stop()

    return script


def test_events_arrive_in_order(jobs, engine, listener):
    outcome = StageOutcome("voice", RAN)
    report = RunReport([outcome])

    def script(hooks):
        hooks.stage_started("voice")
        hooks.log("half way")
        hooks.progress(0.5)
        hooks.stage_finished(outcome)
        return report

    engine.scripts["one"] = script
    job = jobs.submit(JobRequest("one"))
    assert listener.until_end() == [
        JobStarted(job),
        StageStarted(job, "voice"),
        LogLine(job, "half way"),
        StageProgress(job, "voice", 0.5),
        StageFinished(job, outcome),
        JobFinished(job, report),
    ]
    assert jobs.current is None


def test_progress_is_thinned_and_always_reaches_the_end(jobs, engine, listener):
    def script(hooks):
        hooks.stage_started("render")
        for frame in range(10_000):
            hooks.progress((frame + 1) / 10_000)
        return RunReport()

    engine.scripts["one"] = script
    jobs.submit(JobRequest("one"))
    fractions = [e.fraction for e in listener.until_end() if isinstance(e, StageProgress)]
    assert len(fractions) <= 201
    assert fractions[-1] == 1.0


@pytest.mark.parametrize(
    ("error", "message", "fix", "has_details"),
    [
        (AppError("No voice", "Add one"), "No voice", "Add one", False),
        (KeyError("x"), "unexpected", "report the problem", True),
    ],
)
def test_an_error_ends_the_job_but_not_the_queue(
    jobs, engine, listener, error, message, fix, has_details
):
    def script(_hooks):
        raise error

    engine.scripts["one"] = script
    jobs.submit(JobRequest("one"))
    failure = listener.until_end()[-1]
    assert isinstance(failure, JobFailed)
    assert message in failure.message
    assert fix in failure.fix
    assert bool(failure.details) is has_details
    jobs.submit(JobRequest("two"))
    assert isinstance(listener.until_end()[-1], JobFinished)


def test_failed_step_and_approval_come_from_the_report(jobs, engine, listener):
    engine.scripts["bad"] = lambda _hooks: RunReport([StageOutcome("a", FAILED, "why", "how")])
    engine.scripts["wait"] = lambda _hooks: RunReport([StageOutcome("b", AWAITING_APPROVAL)])
    bad, wait = jobs.submit(JobRequest("bad")), jobs.submit(JobRequest("wait"))
    assert listener.until_end()[-1] == JobFailed(bad, "why", "how")
    assert listener.until_end()[-1] == JobNeedsApproval(wait, "b")


def test_stop_a_running_job_and_the_next_one_still_runs(jobs, engine, listener):
    running = Event()
    engine.scripts["one"] = busy_until_stopped(running)
    first, second = jobs.submit(JobRequest("one")), jobs.submit(JobRequest("two"))
    assert running.wait(WAIT_S)
    assert (jobs.current, jobs.waiting) == (first, [second])
    assert jobs.is_busy_with("two")
    jobs.stop(first)
    assert listener.until_end()[-1] == JobStopped(first)
    assert isinstance(listener.until_end()[-1], JobFinished)
    assert not jobs.is_busy_with("two")


def test_stop_a_waiting_job(jobs, engine, listener):
    running = Event()
    engine.scripts["one"] = busy_until_stopped(running)
    first, second = jobs.submit(JobRequest("one")), jobs.submit(JobRequest("two"))
    assert running.wait(WAIT_S)
    jobs.stop(second)
    assert listener.until_end()[-1] == JobStopped(second)
    assert jobs.waiting == []
    jobs.stop(first)
    assert listener.until_end() == [JobStopped(first)]
    jobs.stop(first)
    assert listener.events.empty()


def test_a_faulty_listener_does_not_end_the_queue(engine):
    ran = Event()

    def broken_listener(_event):
        raise RuntimeError("window is gone")

    def script(_hooks):
        ran.set()
        return RunReport()

    engine.scripts["two"] = script
    jobs = JobRunner(engine, broken_listener)
    jobs.submit(JobRequest("one"))
    jobs.submit(JobRequest("two"))
    assert ran.wait(WAIT_S)
    assert jobs.close(WAIT_S)


def test_closing_stops_the_job_and_refuses_new_ones(engine, listener):
    running = Event()
    engine.scripts["one"] = busy_until_stopped(running)
    jobs = JobRunner(engine, listener)
    jobs.submit(JobRequest("one"))
    assert running.wait(WAIT_S)
    assert jobs.close(WAIT_S)
    with pytest.raises(AppError, match="closing"):
        jobs.submit(JobRequest("two"))


def test_no_video_starts_while_new_ones_are_refused():
    def refuse():
        raise AppError("Not now")

    jobs = JobRunner(FakeEngine(), Listener())
    jobs.refuse_new = refuse
    with pytest.raises(AppError, match="Not now"):
        jobs.submit(JobRequest("clip"))
    assert (jobs.current, jobs.waiting) == (None, [])
    jobs.close(WAIT_S)
