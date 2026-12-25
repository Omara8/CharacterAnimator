"""What every pipeline stage is: a declared requirement list and a run method."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar


class StageError(Exception):
    """A stage could not finish for a reason the user can act on."""

    def __init__(self, message: str, fix: str = ""):
        super().__init__(message)
        self.fix = fix


def _ignore_progress(fraction: float) -> None:  # noqa: ARG001 (nobody is watching)
    """Used when no window shows the progress."""


def _never_stop() -> None:
    """Used when nobody can ask the run to stop."""


@dataclass(frozen=True)
class StageContext:
    """`progress` takes how much of the stage is done, 0 to 1.

    A long stage calls `check_stop` often. It raises when the user asked to stop, and the stage
    lets that pass after closing what it opened.
    """

    video_dir: Path
    project_root: Path
    config: dict
    tool_paths: dict[str, str]
    puppet_dir: Path | None = None
    log: Callable[[str], None] = print
    progress: Callable[[float], None] = _ignore_progress
    check_stop: Callable[[], None] = _never_stop


@dataclass
class StageResult:
    warnings: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


class Stage(ABC):
    """Subclasses write every output the manifest declares for them and return a StageResult.

    `requirements` names what must be present before the stage can run: `cmd:<program>` for an
    external program and `python:<module>` for a Python module.
    """

    requirements: ClassVar[tuple[str, ...]] = ()

    def applies(self, context: StageContext) -> bool:  # noqa: ARG002 (subclasses may use it)
        """False when this run does not need the stage at all (for example video-only export)."""
        return True

    @abstractmethod
    def run(self, context: StageContext) -> StageResult: ...
