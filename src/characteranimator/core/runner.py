"""The deterministic stage runner: no agent, just the manifest, checkpoints and the stages."""

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from characteranimator.core.checkpoint import Checkpoint, CheckpointStatus, CheckpointStore
from characteranimator.core.manifest import Manifest, StageDef
from characteranimator.core.registry import Registry
from characteranimator.core.stage import Stage, StageContext, StageError

PUPPET_PREFIX = "puppet/"
ABSENT = "absent"
CHUNK_BYTES = 1024 * 1024

RAN = "ran"
UP_TO_DATE = "up to date"
NOT_APPLICABLE = "not needed this time"
AWAITING_APPROVAL = "awaiting approval"
FAILED = "failed"


@dataclass(frozen=True)
class StageOutcome:
    stage: str
    action: str
    message: str = ""
    fix: str = ""


@dataclass
class RunReport:
    outcomes: list[StageOutcome] = field(default_factory=list)

    @property
    def stopped(self) -> bool:
        """True when the run ended before the last stage (a failure or an approval pause)."""
        return any(o.action in (FAILED, AWAITING_APPROVAL) for o in self.outcomes)

    @property
    def failed(self) -> bool:
        return any(o.action == FAILED for o in self.outcomes)


class RunObserver(Protocol):
    """Follows a run stage by stage."""

    def stage_started(self, stage: str) -> None: ...

    def stage_finished(self, outcome: StageOutcome) -> None: ...


class NoObserver:
    """Used when nobody follows the run."""

    def stage_started(self, stage: str) -> None: ...

    def stage_finished(self, outcome: StageOutcome) -> None: ...


class Runner:
    def __init__(
        self,
        manifest: Manifest,
        registry: Registry,
        context: StageContext,
        *,
        pause_for_approval: bool = True,
        observer: RunObserver | None = None,
    ):
        self.manifest = manifest
        self.registry = registry
        self.context = context
        self.pause_for_approval = pause_for_approval
        self.observer = observer or NoObserver()
        self.store = CheckpointStore(context.video_dir)

    def run(self, *, from_stage: str | None = None, only: str | None = None) -> RunReport:
        """Run every stage that is out of date.

        `from_stage` forgets that stage and all later ones first. `only` runs one stage again on
        its own, which needs every earlier stage to be up to date.
        """
        if from_stage and only:
            raise ValueError("choose either from_stage or only, not both")
        report = RunReport()
        if only:
            index = self.manifest.index_of(only)
            for earlier in self.manifest.stages[:index]:
                problem = self._unsatisfied(earlier)
                if problem:
                    message = f"stage '{earlier.name}' is {problem}; run it before '{only}'"
                    report.outcomes.append(StageOutcome(only, FAILED, message))
                    return report
            self.store.archive(only)
            self._follow(self.manifest.stages[index], report)
            return report
        if from_stage:
            for stage in self.manifest.stages[self.manifest.index_of(from_stage) :]:
                self.store.archive(stage.name)
        for stage in self.manifest.stages:
            if not self._follow(stage, report):
                break
        return report

    def approve(self, stage_name: str) -> None:
        checkpoint = self.store.read(stage_name)
        if checkpoint is None or checkpoint.status is not CheckpointStatus.AWAITING_APPROVAL:
            raise ValueError(f"stage '{stage_name}' is not waiting for approval")
        checkpoint.status = CheckpointStatus.COMPLETED
        self.store.write(checkpoint)

    # --- one stage -------------------------------------------------------------------------

    def _follow(self, stage_def: StageDef, report: RunReport) -> bool:
        """Handle one stage and tell the observer. Returns False when the run must stop here."""
        self.context.check_stop()
        self.observer.stage_started(stage_def.name)
        goes_on = self._process(stage_def, report)
        self.observer.stage_finished(report.outcomes[-1])
        return goes_on

    def _process(self, stage_def: StageDef, report: RunReport) -> bool:
        """Handle one stage. Returns False when the run must stop here."""
        stage = self.registry.get(stage_def.tool)()
        if not stage.applies(self.context):
            report.outcomes.append(StageOutcome(stage_def.name, NOT_APPLICABLE))
            return True
        inputs, problem = self._read_inputs(stage_def)
        if problem:
            report.outcomes.append(StageOutcome(stage_def.name, FAILED, problem))
            return False
        settings = self._settings(stage_def)
        checkpoint = self.store.read(stage_def.name)
        if self._matches(checkpoint, stage_def, inputs, settings):
            if checkpoint.status is CheckpointStatus.AWAITING_APPROVAL:
                report.outcomes.append(StageOutcome(stage_def.name, AWAITING_APPROVAL))
                return False
            report.outcomes.append(StageOutcome(stage_def.name, UP_TO_DATE))
            return True
        return self._execute(stage, stage_def, inputs, settings, report)

    def _execute(
        self, stage: Stage, stage_def: StageDef, inputs: dict, settings: dict, report: RunReport
    ) -> bool:
        missing = self.registry.missing_requirements(
            stage_def.tool, self.context.tool_paths, self.context.project_root
        )
        if missing:
            message = "needs " + " and ".join(missing)
            report.outcomes.append(StageOutcome(stage_def.name, FAILED, message))
            return False
        self.store.archive(stage_def.name)
        try:
            result = stage.run(self.context)
        except StageError as error:
            return self._fail(stage_def, inputs, settings, str(error), error.fix, report)
        absent = [name for name in stage_def.outputs if not self._resolve(name).exists()]
        if absent:
            message = f"finished without writing: {', '.join(absent)}"
            return self._fail(stage_def, inputs, settings, message, "", report)
        wait = stage_def.human_approval_default and self.pause_for_approval
        status = CheckpointStatus.AWAITING_APPROVAL if wait else CheckpointStatus.COMPLETED
        self.store.write(
            Checkpoint(
                stage=stage_def.name,
                status=status,
                inputs=inputs,
                settings=settings,
                outputs=list(stage_def.outputs),
                warnings=result.warnings,
                metrics=result.metrics,
            )
        )
        action = AWAITING_APPROVAL if wait else RAN
        report.outcomes.append(StageOutcome(stage_def.name, action))
        return not wait

    def _fail(
        self,
        stage_def: StageDef,
        inputs: dict,
        settings: dict,
        message: str,
        fix: str,
        report: RunReport,
    ) -> bool:
        self.store.write(
            Checkpoint(
                stage=stage_def.name,
                status=CheckpointStatus.FAILED,
                inputs=inputs,
                settings=settings,
                error=message,
            )
        )
        report.outcomes.append(StageOutcome(stage_def.name, FAILED, message, fix))
        return False

    # --- freshness -------------------------------------------------------------------------

    def _matches(
        self, checkpoint: Checkpoint | None, stage_def: StageDef, inputs: dict, settings: dict
    ) -> bool:
        """True when a finished (or waiting) checkpoint still matches inputs, settings, outputs."""
        return (
            checkpoint is not None
            and checkpoint.status is not CheckpointStatus.FAILED
            and checkpoint.inputs == inputs
            and checkpoint.settings == settings
            and all(self._resolve(name).exists() for name in stage_def.outputs)
        )

    def _unsatisfied(self, stage_def: StageDef) -> str:
        """Why a stage cannot be relied on by later ones, or an empty string if it can."""
        stage = self.registry.get(stage_def.tool)()
        if not stage.applies(self.context):
            return ""
        inputs, problem = self._read_inputs(stage_def)
        if problem:
            return problem
        checkpoint = self.store.read(stage_def.name)
        if not self._matches(checkpoint, stage_def, inputs, self._settings(stage_def)):
            return "not complete or out of date"
        if checkpoint.status is CheckpointStatus.AWAITING_APPROVAL:
            return "waiting for approval"
        return ""

    # --- artifacts and hashing -------------------------------------------------------------

    def _resolve(self, name: str) -> Path:
        if name.startswith(PUPPET_PREFIX):
            if self.context.puppet_dir is None:
                raise StageError(f"'{name}' needs a puppet, and none was chosen")
            return self.context.puppet_dir / name.removeprefix(PUPPET_PREFIX)
        return self.context.video_dir / name

    def _read_inputs(self, stage_def: StageDef) -> tuple[dict[str, str], str]:
        """Hash every input. The second value is a problem description, empty when all is well."""
        hashes: dict[str, str] = {}
        try:
            for name in stage_def.inputs:
                path = self._resolve(name)
                if not path.exists():
                    return {}, f"missing input '{name}'"
                hashes[name] = _hash_path(path)
            for name in stage_def.optional_inputs:
                path = self._resolve(name)
                hashes[name] = _hash_path(path) if path.exists() else ABSENT
        except StageError as error:
            return {}, str(error)
        return hashes, ""

    def _settings(self, stage_def: StageDef) -> dict:
        return {key: _dig(self.context.config, key) for key in stage_def.settings}


def _hash_path(path: Path) -> str:
    """SHA-256 of a file, or of every file under a folder (names and contents, in sorted order)."""
    digest = hashlib.sha256()
    files = sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else [path]
    for file in files:
        if path.is_dir():
            digest.update(file.relative_to(path).as_posix().encode("utf-8") + b"\0")
        with file.open("rb") as stream:
            while chunk := stream.read(CHUNK_BYTES):
                digest.update(chunk)
    return digest.hexdigest()


def _dig(config: dict, dotted_key: str):
    value = config
    for part in dotted_key.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return json.loads(json.dumps(value))
