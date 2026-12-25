"""Moves the joints of a 2D puppet, with undo, and saves only a rig that still works."""

import json
from collections.abc import Callable
from pathlib import Path

import numpy as np
from pydantic import ValidationError

from characteranimator.app.errors import AppError
from characteranimator.app.files import copy_file_safely, read_text, unused_path, write_text_safely
from characteranimator.character_kind import RIG_FILE
from characteranimator.config import OutputSettings
from characteranimator.puppet.check import check_rig
from characteranimator.puppet.rig import Rig
from characteranimator.puppet.skeleton import node_matrices

BACKUP_FOLDER = "backups"
JOINT_NAMES = {
    "head": "Neck",
    "torso": "Foot of the body",
    "back_layer": "Top of the cape",
    "arm_upper_L": "Left shoulder",
    "arm_upper_R": "Right shoulder",
    "arm_lower_L": "Left elbow",
    "arm_lower_R": "Right elbow",
    "hand_L": "Left wrist",
    "hand_R": "Right wrist",
}

Point = tuple[float, float]


class PuppetJoints:
    """Places are on the puppet's own canvas, in the pose that `movements` describes."""

    def __init__(self, folder: Path, output: Callable[[], OutputSettings]):
        self.folder = folder
        self._output = output
        self.rig = _read_rig(folder)
        self._saved = self._pivots()
        self._opened = self._saved
        self._history: list[dict[str, Point]] = []

    @property
    def names(self) -> dict[str, str]:
        """Every joint with the name people see."""
        roles = {node: role for role, node in self.rig.roles.items()}
        return {
            node: JOINT_NAMES.get(roles.get(node, ""), node.replace("_", " ").capitalize())
            for node in self.rig.nodes
        }

    @property
    def is_changed(self) -> bool:
        return self._pivots() != self._saved

    @property
    def can_undo(self) -> bool:
        return bool(self._history)

    def places(self, movements: dict[str, float]) -> dict[str, Point]:
        """Where each joint shows while the puppet is posed."""
        matrices = node_matrices(self.rig, movements)
        return {
            name: tuple((matrices[name] @ (*node.pivot, 1))[:2].tolist())
            for name, node in self.rig.nodes.items()
        }

    def remember(self) -> None:
        """Call before a change, so that undo comes back to here."""
        self._history.append(self._pivots())

    def move(self, joint: str, place: Point, movements: dict[str, float]) -> None:
        """Put a joint where it shows at `place`. It stays inside the canvas."""
        node = self.rig.nodes[joint]
        matrices = node_matrices(self.rig, movements)
        parent = np.eye(3) if node.parent is None else matrices[node.parent]
        # Turning and scaling leave a joint where it is, so only sliding has to be taken off.
        before = np.linalg.solve(parent, matrices[joint] @ (*node.pivot, 1))
        slid = before[:2] - node.pivot
        x, y = np.linalg.solve(parent, (*place, 1))[:2] - slid
        canvas = self.rig.canvas
        pivot = (min(max(x, 0), canvas.width), min(max(y, 0), canvas.height))
        self._use({**self._pivots(), joint: tuple(round(float(value), 1) for value in pivot)})

    def undo(self) -> None:
        if self._history:
            self._use(self._history.pop())

    def reset(self) -> None:
        """Back to how the joints were when the puppet was opened. Can be undone."""
        if self._pivots() != self._opened:
            self.remember()
            self._use(self._opened)

    def save(self) -> None:
        """Refused when the puppet would not work. The rig before it goes to `backups`."""
        errors = [
            finding.message
            for finding in check_rig(self.rig, self.folder, self._output())
            if finding.level == "error"
        ]
        if errors:
            raise AppError(f"This was not saved, because the puppet would not work: {errors[0]}")
        file = self.folder / RIG_FILE
        content = json.loads(read_text(file))
        for name, pivot in self._pivots().items():
            content["nodes"][name]["pivot"] = list(pivot)
        copy_file_safely(file, unused_path(self.folder / BACKUP_FOLDER, "rig", ".json"))
        write_text_safely(file, json.dumps(content, indent=2, ensure_ascii=False) + "\n")
        self._saved = self._pivots()

    def _pivots(self) -> dict[str, Point]:
        return {name: node.pivot for name, node in self.rig.nodes.items()}

    def _use(self, pivots: dict[str, Point]) -> None:
        nodes = {
            name: node.model_copy(update={"pivot": pivots[name]})
            for name, node in self.rig.nodes.items()
        }
        self.rig = self.rig.model_copy(update={"nodes": nodes})


def _read_rig(folder: Path) -> Rig:
    try:
        return Rig.model_validate_json(read_text(folder / RIG_FILE))
    except ValidationError as error:
        reason = error.errors()[0]["msg"].removeprefix("Value error, ")
        raise AppError(f"This puppet's {RIG_FILE} is damaged: {reason}") from error
