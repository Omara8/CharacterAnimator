"""What a job tells the window while it runs. Every event names its job."""

from collections.abc import Callable
from dataclasses import dataclass

from characteranimator.core.runner import RunReport, StageOutcome


@dataclass(frozen=True)
class JobRequest:
    """`from_stage` starts again at that step; `only` runs just that step.

    `preview` runs what a preview needs, then draws that instead of the full video.
    `layer` makes only that layer of a video with several characters; none makes all of them.
    """

    video: str
    from_stage: str | None = None
    only: str | None = None
    pause_for_approval: bool = False
    preview: bool = False
    layer: str | None = None


@dataclass(frozen=True)
class Job:
    id: int
    request: JobRequest


@dataclass(frozen=True)
class JobStarted:
    job: Job


@dataclass(frozen=True)
class LayerStarted:
    """The events of steps that follow belong to this layer."""

    job: Job
    layer: str
    number: int  # from 1
    count: int


@dataclass(frozen=True)
class LayerFinished:
    job: Job
    layer: str
    problem: str = ""  # why it failed; the other layers are still made
    fix: str = ""


@dataclass(frozen=True)
class StageStarted:
    job: Job
    stage: str


@dataclass(frozen=True)
class StageProgress:
    job: Job
    stage: str
    fraction: float  # 0 to 1


@dataclass(frozen=True)
class StageFinished:
    job: Job
    outcome: StageOutcome


@dataclass(frozen=True)
class LogLine:
    job: Job
    text: str


@dataclass(frozen=True)
class JobFinished:
    job: Job
    report: RunReport


@dataclass(frozen=True)
class JobNeedsApproval:
    job: Job
    stage: str


@dataclass(frozen=True)
class JobStopped:
    """The user stopped it, while it ran or while it waited for its turn."""

    job: Job


@dataclass(frozen=True)
class JobFailed:
    job: Job
    message: str
    fix: str = ""
    details: str = ""  # for "Copy details"; empty when the message says it all


JobEvent = (
    JobStarted
    | LayerStarted
    | LayerFinished
    | StageStarted
    | StageProgress
    | StageFinished
    | LogLine
    | JobFinished
    | JobNeedsApproval
    | JobStopped
    | JobFailed
)

# Called on the job's own thread: a window must hand the event over to its own.
JobListener = Callable[[JobEvent], None]
