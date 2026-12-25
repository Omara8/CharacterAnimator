"""Says in one sentence what will happen when a video is made now."""

from characteranimator.app.stage_status import StageState, StageStatus
from characteranimator.app.videos import Video
from characteranimator.window.steps import STEPS


def plan_words(video: Video) -> str:
    if not video.has_script and video.recording is None:
        return "Write a script or add a recording first."
    needed = needed_steps(video)
    left = [step for step in needed if step.state is not StageState.DONE]
    if not left:
        return "Everything is done. Making it again starts from the first step." if needed else ""
    if left[0].state is StageState.NEEDS_APPROVAL:
        return f"{_title(left[0])} waits for approval. The steps after it run once it is approved."
    names = _joined([_title(step) for step in left])
    if len(left) == len(needed):
        return f"{names} run one after the other. You can keep using the app meanwhile."
    return f"{names} {'runs' if len(left) == 1 else 'run'} now. What is done already is kept."


def needed_steps(video: Video) -> list[StageStatus]:
    return [step for step in video.stages if step.state is not StageState.NOT_NEEDED]


def _title(step: StageStatus) -> str:
    return STEPS[step.stage][0]


def _joined(names: list[str]) -> str:
    *first, last = names
    return f"{', '.join(first)} and {last}" if first else last
