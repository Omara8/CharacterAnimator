"""Runs videos in the background, one at a time, in the order they were asked for."""

import logging
import traceback
from collections import deque
from collections.abc import Callable
from itertools import count
from threading import Condition, Event, Thread
from typing import Protocol

from characteranimator.app.errors import AppError
from characteranimator.app.job_events import (
    Job,
    JobEvent,
    JobFailed,
    JobFinished,
    JobListener,
    JobNeedsApproval,
    JobRequest,
    JobStarted,
    JobStopped,
)
from characteranimator.app.job_hooks import JobHooks, StopRequested
from characteranimator.core.runner import AWAITING_APPROVAL, RunReport
from characteranimator.core.stage import StageError

logger = logging.getLogger(__name__)


class Engine(Protocol):
    def run(self, request: JobRequest, hooks: JobHooks) -> RunReport:
        """Make the video, reporting to `hooks` and calling `hooks.check_stop()` often."""


class JobRunner:
    def __init__(self, engine: Engine, listener: JobListener):
        self._engine = engine
        self._listener = listener
        # Raises an AppError while no new video may start.
        self.refuse_new: Callable[[], None] = lambda: None
        self._ids = count(1)
        self._changed = Condition()  # guards everything below
        self._waiting: deque[Job] = deque()
        self._current: Job | None = None
        self._stop_current = Event()
        self._closed = False
        self._thread = Thread(target=self._work, name="video-jobs", daemon=True)
        self._thread.start()

    @property
    def current(self) -> Job | None:
        with self._changed:
            return self._current

    @property
    def waiting(self) -> list[Job]:
        with self._changed:
            return list(self._waiting)

    def is_busy_with(self, video: str) -> bool:
        """True while a video runs or waits its turn: it must not be renamed or removed."""
        with self._changed:
            jobs = [*self._waiting, *([self._current] if self._current else [])]
        return any(job.request.video == video for job in jobs)

    def submit(self, request: JobRequest) -> Job:
        self.refuse_new()
        with self._changed:
            if self._closed:
                raise AppError("The app is closing, so no new video can start")
            job = Job(next(self._ids), request)
            self._waiting.append(job)
            self._changed.notify_all()
        return job

    def stop(self, job: Job) -> None:
        """Ask a job to stop. A running one stops at its next safe moment, then says so."""
        with self._changed:
            if job == self._current:
                self._stop_current.set()
                return
            if job not in self._waiting:
                return
            self._waiting.remove(job)
        self._emit(JobStopped(job))

    def close(self, timeout: float | None = None) -> bool:
        """Drop the queue, stop the running job and wait for it. False when time ran out."""
        with self._changed:
            self._closed = True
            self._waiting.clear()
            self._stop_current.set()
            self._changed.notify_all()
        self._thread.join(timeout)
        return not self._thread.is_alive()

    # --- on the background thread ------------------------------------------------------------

    def _work(self) -> None:
        while (job := self._next_job()) is not None:
            self._emit(JobStarted(job))
            ending = self._run(job)
            with self._changed:
                self._current = None
            self._emit(ending)

    def _next_job(self) -> Job | None:
        """Waits for a job. None means the app is closing."""
        with self._changed:
            self._changed.wait_for(lambda: self._waiting or self._closed)
            if self._closed:
                return None
            self._stop_current.clear()
            self._current = self._waiting.popleft()
            return self._current

    def _run(self, job: Job) -> JobEvent:
        """Run one job to its end, whatever that is, and describe the end."""
        try:
            report = self._engine.run(job.request, JobHooks(job, self._emit, self._stop_current))
        except StopRequested:
            return JobStopped(job)
        except (AppError, StageError) as error:
            return JobFailed(job, str(error), error.fix)
        except Exception as error:
            return JobFailed(
                job,
                f"Something unexpected went wrong: {error}",
                "Try again. If it keeps happening, copy the details and report the problem",
                traceback.format_exc(),
            )
        return _ending(job, report)

    def _emit(self, event: JobEvent) -> None:
        """A fault in the listener must not end the job or the queue."""
        try:
            self._listener(event)
        except Exception:
            logger.exception("The listener failed on %s", type(event).__name__)


def _ending(job: Job, report: RunReport) -> JobEvent:
    if report.failed:
        failure = report.outcomes[-1]
        return JobFailed(job, failure.message, failure.fix)
    if report.stopped:
        waiting = next(o for o in report.outcomes if o.action == AWAITING_APPROVAL)
        return JobNeedsApproval(job, waiting.stage)
    return JobFinished(job, report)
