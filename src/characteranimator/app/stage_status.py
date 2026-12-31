"""How far each step of a video is, judged quickly enough to show a whole list of videos."""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum
from pathlib import Path

from characteranimator.app.settings_model import value_at
from characteranimator.core.checkpoint import Checkpoint, CheckpointStatus, CheckpointStore
from characteranimator.core.manifest import Manifest, StageDef
from characteranimator.core.registry import Registry
from characteranimator.core.runner import ABSENT, PUPPET_PREFIX
from characteranimator.core.stage import StageContext

# A changed file up to this size is compared by content; a bigger one counts as changed.
COMPARE_UP_TO_BYTES = 64 * 1024 * 1024


class StageState(Enum):
    WAITING = "waiting"
    DONE = "done"
    OUT_OF_DATE = "out of date"
    NEEDS_APPROVAL = "needs approval"
    FAILED = "failed"
    NOT_NEEDED = "not needed"


@dataclass(frozen=True)
class StageStatus:
    stage: str
    state: StageState
    reason: str = ""  # why it is out of date, or what failed
    finished_at: datetime | None = None


# The first of these that any step is in decides how far the whole is.
STATES_BY_WEIGHT = (
    StageState.FAILED,
    StageState.NEEDS_APPROVAL,
    StageState.OUT_OF_DATE,
    StageState.WAITING,
)


def one_status(name: str, steps: list[StageStatus], problem: str = "") -> StageStatus:
    """All steps of a layer as one. `problem` is why they could not be read."""
    if problem:
        return StageStatus(name, StageState.FAILED, problem)
    for state in STATES_BY_WEIGHT:
        found = next((step for step in steps if step.state is state), None)
        if found:
            return replace(found, stage=name)
    finished = [step.finished_at for step in steps if step.finished_at]
    return StageStatus(name, StageState.DONE, finished_at=max(finished, default=None))


def starting_over(steps: list[StageStatus], reason: str) -> list[StageStatus]:
    """The same steps, but none of them still fits, because of `reason`."""
    fits = (StageState.DONE, StageState.NEEDS_APPROVAL)
    return [
        replace(step, state=StageState.OUT_OF_DATE, reason=reason) if step.state in fits else step
        for step in steps
    ]


class StageStatusReader:
    def __init__(self, manifest_for: Callable[[Path | None], Manifest], registry: Registry):
        self._manifest_for = manifest_for
        self._registry = registry

    def read(self, context: StageContext) -> list[StageStatus]:
        """Every step in order. Steps after one that must run again are out of date too."""
        store = CheckpointStore(context.video_dir)
        statuses: list[StageStatus] = []
        earlier_reruns = False
        for stage in self._manifest_for(context.puppet_dir).stages:
            status = self._status(stage, context, store)
            if earlier_reruns and status.state in (StageState.DONE, StageState.NEEDS_APPROVAL):
                reason = "an earlier step has to run again"
                status = StageStatus(stage.name, StageState.OUT_OF_DATE, reason, status.finished_at)
            earlier_reruns |= status.state in (
                StageState.WAITING,
                StageState.OUT_OF_DATE,
                StageState.FAILED,
            )
            statuses.append(status)
        return statuses

    def _status(
        self, stage: StageDef, context: StageContext, store: CheckpointStore
    ) -> StageStatus:
        if not self._registry.get(stage.tool)().applies(context):
            return StageStatus(stage.name, StageState.NOT_NEEDED)
        try:
            checkpoint = store.read(stage.name)
        except (ValueError, KeyError, TypeError):
            return StageStatus(stage.name, StageState.FAILED, "its saved result is damaged")
        if checkpoint is None:
            return StageStatus(stage.name, StageState.WAITING)
        finished = datetime.fromisoformat(checkpoint.finished_at)
        if checkpoint.status is CheckpointStatus.FAILED:
            return StageStatus(stage.name, StageState.FAILED, checkpoint.error, finished)
        reason = _why_out_of_date(stage, checkpoint, context, finished.timestamp())
        if reason:
            return StageStatus(stage.name, StageState.OUT_OF_DATE, reason, finished)
        waits = checkpoint.status is CheckpointStatus.AWAITING_APPROVAL
        state = StageState.NEEDS_APPROVAL if waits else StageState.DONE
        return StageStatus(stage.name, state, finished_at=finished)


def _why_out_of_date(
    stage: StageDef, checkpoint: Checkpoint, context: StageContext, finished: float
) -> str:
    if checkpoint.settings != {key: value_at(context.config, key) for key in stage.settings}:
        return "its settings changed"
    if not all((context.video_dir / name).exists() for name in stage.outputs):
        return "its result is missing"
    for name in (*stage.inputs, *stage.optional_inputs):
        if _changed(_locate(name, context), checkpoint.inputs.get(name, ABSENT), finished):
            return f"{name.removeprefix(PUPPET_PREFIX) or 'the character'} changed"
    return ""


def _locate(name: str, context: StageContext) -> Path | None:
    if not name.startswith(PUPPET_PREFIX):
        return context.video_dir / name
    if context.puppet_dir is None:
        return None
    return context.puppet_dir / name.removeprefix(PUPPET_PREFIX)


def _changed(path: Path | None, recorded: str, finished: float) -> bool:
    """Looks at the file's date first, and reads the file only when it is newer than the step."""
    if path is None or not path.exists():
        return recorded != ABSENT
    if recorded == ABSENT:
        return True
    if path.is_dir():
        return any(file.stat().st_mtime > finished for file in path.rglob("*"))
    details = path.stat()
    if details.st_mtime <= finished:
        return False
    if details.st_size > COMPARE_UP_TO_BYTES:
        return True
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() != recorded
