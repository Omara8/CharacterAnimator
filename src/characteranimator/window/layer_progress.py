"""Follows a job that makes the layers of a video, and knows how far each of them is."""

from characteranimator.app.job_events import (
    Job,
    JobEvent,
    JobFailed,
    JobFinished,
    JobNeedsApproval,
    JobStarted,
    JobStopped,
    LayerFinished,
    LayerStarted,
    StageProgress,
    StageStarted,
)

FILMING = (0.3, 0.95)
# Where each step begins and ends within its layer. Filming takes by far the longest.
PLACES = {
    "voice": (0, 0.1),
    "timing": (0.1, 0.15),
    "acting": (0.15, 0.3),
    "director": (0.15, 0.3),
    "overlay": FILMING,
    "render_encode": FILMING,
    "film": FILMING,
    "sound": (0.95, 0.98),
    "export": (0.98, 1),
}


class LayerProgress:
    """`job` is the one that runs. What became of its layers is known until the next one starts."""

    def __init__(self):
        self.job: Job | None = None
        self.video = ""  # the one the last job was for
        self.forget()

    def forget(self) -> None:
        self.layer = ""  # the one that is being made
        self.number, self.count = 0, 0  # which one that is, from 1
        self.step = ""
        self.fraction = 0.0  # of the layer
        self.ended: dict[str, str] = {}  # layer -> why it failed; empty when it did not

    @property
    def overall(self) -> float:
        if not self.count:
            return 0.0
        done = self.number if self.layer in self.ended else self.number - 1 + self.fraction
        return done / self.count

    def follow(self, event: JobEvent) -> None:
        if isinstance(event, JobStarted):
            self.forget()
            self.job, self.video = event.job, event.job.request.video
        elif event.job == self.job:
            self._follow_own(event)

    def _follow_own(self, event: JobEvent) -> None:
        match event:
            case LayerStarted(_, layer, number, count):
                self.layer, self.number, self.count = layer, number, count
                self.step, self.fraction = "", 0.0
            case StageStarted(_, stage):
                self._show_step(stage, 0)
            case StageProgress(_, stage, fraction):
                self._show_step(stage, fraction)
            case LayerFinished(_, layer, problem, fix):
                self.ended[layer] = f"{problem}. {fix}." if problem and fix else problem
            case JobFinished() | JobNeedsApproval() | JobStopped() | JobFailed():
                self.job = None

    def _show_step(self, stage: str, fraction: float) -> None:
        """A step that is not needed starts too, so the layer never goes back."""
        self.step = stage
        start, end = PLACES.get(stage, (0, 0))
        self.fraction = max(self.fraction, start + fraction * (end - start))
