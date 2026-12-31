"""The engine's side of a running job: it reports here, and learns here that it must stop."""

from threading import Event

from characteranimator.app.job_events import (
    Job,
    JobListener,
    LayerFinished,
    LayerStarted,
    LogLine,
    StageFinished,
    StageProgress,
    StageStarted,
)
from characteranimator.core.runner import StageOutcome

SMALLEST_PROGRESS_STEP = 0.005  # a long render reports every frame; a window needs far fewer


class StopRequested(Exception):  # noqa: N818 (a request, not an error)
    """Unwinds the engine after the user pressed Stop."""


class JobHooks:
    def __init__(self, job: Job, emit: JobListener, stop: Event):
        self._job = job
        self._emit = emit
        self._stop = stop
        self._stage = ""
        self._reported = 0.0

    def layer_started(self, layer: str, number: int, count: int) -> None:
        self._emit(LayerStarted(self._job, layer, number, count))

    def layer_finished(self, layer: str, problem: str = "", fix: str = "") -> None:
        self._emit(LayerFinished(self._job, layer, problem, fix))

    def stage_started(self, stage: str) -> None:
        self._stage = stage
        self._reported = 0.0
        self._emit(StageStarted(self._job, stage))

    def stage_finished(self, outcome: StageOutcome) -> None:
        self._emit(StageFinished(self._job, outcome))

    def log(self, text: str) -> None:
        self._emit(LogLine(self._job, text))

    def progress(self, fraction: float) -> None:
        """Passes on only steps big enough to see, and always the last one."""
        fraction = min(max(fraction, 0.0), 1.0)
        is_last = fraction == 1.0 and self._reported < 1.0
        if is_last or fraction - self._reported >= SMALLEST_PROGRESS_STEP:
            self._reported = fraction
            self._emit(StageProgress(self._job, self._stage, fraction))

    def check_stop(self) -> None:
        if self._stop.is_set():
            raise StopRequested
