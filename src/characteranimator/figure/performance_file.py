"""The finished acting: everything needed to draw each frame, and nothing about how it was made."""

from dataclasses import dataclass, fields
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class FrameState:
    bones: np.ndarray  # one 3 x 4 matrix per bone, rest pose -> this frame
    shapes: dict[str, float]
    eye: np.ndarray
    target: np.ndarray
    lens: float  # vertical field of view, degrees
    root: np.ndarray
    feet: np.ndarray  # left and right, on the ground


@dataclass(frozen=True)
class Performance:
    """Arrays with one row per frame."""

    fps: int
    bones: np.ndarray
    shape_names: np.ndarray
    shape_values: np.ndarray
    eye: np.ndarray
    target: np.ndarray
    lens: np.ndarray
    root: np.ndarray
    feet: np.ndarray

    def __len__(self) -> int:
        return len(self.bones)

    def frame(self, index: int) -> FrameState:
        shapes = zip(self.shape_names, self.shape_values[index], strict=True)
        return FrameState(
            bones=self.bones[index],
            shapes={str(name): float(value) for name, value in shapes},
            eye=self.eye[index],
            target=self.target[index],
            lens=float(self.lens[index]),
            root=self.root[index],
            feet=self.feet[index],
        )

    def save(self, path: Path) -> None:
        np.savez(path, **{f.name: getattr(self, f.name) for f in fields(self)})

    @classmethod
    def load(cls, path: Path) -> "Performance":
        with np.load(path) as stored:
            values = {f.name: stored[f.name] for f in fields(cls)}
        values["fps"] = int(values["fps"])
        return cls(**values)
