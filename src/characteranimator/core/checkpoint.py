"""One small JSON checkpoint per stage per video, written atomically."""

import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path

CHECKPOINT_FOLDER = "checkpoints"
KEPT = 10  # replaced checkpoints of each stage


class CheckpointStatus(Enum):
    COMPLETED = "completed"
    AWAITING_APPROVAL = "awaiting_approval"
    FAILED = "failed"


@dataclass
class Checkpoint:
    stage: str
    status: CheckpointStatus
    inputs: dict[str, str]
    settings: dict
    outputs: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    error: str = ""
    finished_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())


class CheckpointStore:
    """Checkpoints live in `<video folder>/checkpoints/`; the last replaced ones in `history/`."""

    def __init__(self, video_dir: Path):
        self.folder = video_dir / CHECKPOINT_FOLDER
        self.history = self.folder / "history"

    def _path(self, stage: str) -> Path:
        return self.folder / f"{stage}.json"

    def read(self, stage: str) -> Checkpoint | None:
        path = self._path(stage)
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        data["status"] = CheckpointStatus(data["status"])
        return Checkpoint(**data)

    def write(self, checkpoint: Checkpoint) -> None:
        """Write to a temporary file in the same folder, then replace. The old one is archived."""
        self.archive(checkpoint.stage)
        self.folder.mkdir(parents=True, exist_ok=True)
        data = asdict(checkpoint)
        data["status"] = checkpoint.status.value
        handle, temporary = tempfile.mkstemp(dir=self.folder, prefix=".tmp-", suffix=".json")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                json.dump(data, stream, indent=2)
            os.replace(temporary, self._path(checkpoint.stage))
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise

    def archive(self, stage: str) -> None:
        """Move the current checkpoint of a stage, if any, into `history/`."""
        path = self._path(stage)
        if not path.is_file():
            return
        self.history.mkdir(parents=True, exist_ok=True)
        os.replace(path, self.history / f"{stage}-{time.time_ns()}.json")
        for old in sorted(self.history.glob(f"{stage}-[0-9]*.json"))[:-KEPT]:
            old.unlink(missing_ok=True)
