"""The result types every doctor check returns."""

from dataclasses import dataclass
from enum import Enum

from characteranimator.places import IS_PACKAGED

FIX_SYNC = "Install the app again" if IS_PACKAGED else "Run 'uv sync' in the project folder"

DOWNLOAD_FIX = "Open the app, then Settings, then Models, and download it there"


def fix_by_hand(words: str) -> str:
    """`words` when run from source. The packaged app downloads what is missing by itself."""
    return DOWNLOAD_FIX if IS_PACKAGED else words


class Status(Enum):
    READY = "ready"
    NOT_FULLY_READY = "not fully ready"
    MISSING = "missing"


@dataclass(frozen=True)
class Step:
    """One line of a check that has several parts (for example the voice engine)."""

    name: str
    status: Status
    note: str = ""


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: Status
    required: bool
    found: str
    detail: str
    fix: str = ""
    steps: tuple[Step, ...] = ()


def exit_code(results: list[CheckResult]) -> int:
    """Non-zero only when a required item is missing."""
    missing_required = any(r.required and r.status is Status.MISSING for r in results)
    return 1 if missing_required else 0
