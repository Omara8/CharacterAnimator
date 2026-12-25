"""`curves.npz`: what the puppet does on every frame (director writes, renderer reads)."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from characteranimator.puppet.rig import Rig


@dataclass
class FrameState:
    """Everything the renderer needs to draw one frame."""

    params: dict[str, float]
    expression_from: str
    expression_to: str
    expression_mix: float
    hand_L: tuple[str, str, float] | None
    hand_R: tuple[str, str, float] | None
    mouth_open: float
    blink: float


@dataclass
class Curves:
    fps: int
    params: dict[str, np.ndarray]
    expression_names: list[str]
    expression_from: np.ndarray
    expression_to: np.ndarray
    expression_mix: np.ndarray
    hand_names: list[str]
    hand_L: tuple[np.ndarray, np.ndarray, np.ndarray] | None
    hand_R: tuple[np.ndarray, np.ndarray, np.ndarray] | None
    mouth_open: np.ndarray
    blink: np.ndarray

    @property
    def n_frames(self) -> int:
        return len(self.mouth_open)

    def state(self, frame: int) -> FrameState:
        return FrameState(
            params={name: float(values[frame]) for name, values in self.params.items()},
            expression_from=self.expression_names[self.expression_from[frame]],
            expression_to=self.expression_names[self.expression_to[frame]],
            expression_mix=float(self.expression_mix[frame]),
            hand_L=self._hand(self.hand_L, frame),
            hand_R=self._hand(self.hand_R, frame),
            mouth_open=float(self.mouth_open[frame]),
            blink=float(self.blink[frame]),
        )

    def _hand(self, hand, frame: int) -> tuple[str, str, float] | None:
        if hand is None:
            return None
        start, end, mix = hand
        return self.hand_names[start[frame]], self.hand_names[end[frame]], float(mix[frame])

    def save(self, path: Path) -> None:
        arrays: dict[str, np.ndarray] = {
            "fps": np.array(self.fps),
            "expression_names": np.array(self.expression_names),
            "expression_from": self.expression_from,
            "expression_to": self.expression_to,
            "expression_mix": self.expression_mix,
            "hand_names": np.array(self.hand_names),
            "mouth_open": self.mouth_open,
            "blink": self.blink,
        }
        for name, values in self.params.items():
            arrays[f"param:{name}"] = values
        for side, hand in (("L", self.hand_L), ("R", self.hand_R)):
            if hand is not None:
                (
                    arrays[f"hand_{side}_from"],
                    arrays[f"hand_{side}_to"],
                    arrays[f"hand_{side}_mix"],
                ) = hand
        np.savez_compressed(path, **arrays)

    @classmethod
    def load(cls, path: Path) -> "Curves":
        with np.load(path, allow_pickle=False) as data:
            files = set(data.files)

            def hand(side: str):
                if f"hand_{side}_from" not in files:
                    return None
                return tuple(data[f"hand_{side}_{part}"] for part in ("from", "to", "mix"))

            return cls(
                fps=int(data["fps"]),
                params={f[6:]: data[f] for f in files if f.startswith("param:")},
                expression_names=[str(n) for n in data["expression_names"]],
                expression_from=data["expression_from"],
                expression_to=data["expression_to"],
                expression_mix=data["expression_mix"],
                hand_names=[str(n) for n in data["hand_names"]],
                hand_L=hand("L"),
                hand_R=hand("R"),
                mouth_open=data["mouth_open"],
                blink=data["blink"],
            )


def rest_curves(rig: Rig, pose: str, fps: int, n_frames: int, mouth_open: np.ndarray) -> Curves:
    """Curves that hold one pose for every frame, with the given mouth movement."""
    held = rig.poses[pose]
    names = list(rig.expressions)
    index = names.index(held.expression)
    hand_names = list(rig.hand_poses)

    def constant_hand(hand: str | None):
        if hand is None:
            return None
        value = np.full(n_frames, hand_names.index(hand), dtype=np.int32)
        return value, value.copy(), np.zeros(n_frames, dtype=np.float32)

    params = {
        name: np.full(n_frames, held.params.get(name, parameter.default), dtype=np.float32)
        for name, parameter in rig.parameters.items()
    }
    return Curves(
        fps=fps,
        params=params,
        expression_names=names,
        expression_from=np.full(n_frames, index, dtype=np.int32),
        expression_to=np.full(n_frames, index, dtype=np.int32),
        expression_mix=np.zeros(n_frames, dtype=np.float32),
        hand_names=hand_names,
        hand_L=constant_hand(held.hand_L),
        hand_R=constant_hand(held.hand_R),
        mouth_open=mouth_open.astype(np.float32),
        blink=np.zeros(n_frames, dtype=np.float32),
    )
