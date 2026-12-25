"""Reads the animations inside a character's file, for the one skeleton the app works with.

Turns are kept the way the skeleton has them: away from the rest pose, relative to the bone each
one hangs from. So they fit whatever axes, units and helper nodes a file has.
"""

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np

from characteranimator.figure.clip_names import Listed, idle_of, list_animations
from characteranimator.figure.glb import Glb
from characteranimator.figure.maths import units
from characteranimator.figure.meshes import target_names
from characteranimator.figure.nodes import NodeTree, local_matrices
from characteranimator.figure.quaternions import part_way, to_quaternions, unit_quaternions
from characteranimator.figure.skeleton import Skeleton

FPS = 30  # the app fills in what is between two of these
LEAST_TURN = 1e-4  # of a quaternion: less than this from the rest pose is no movement
LEAST_SHIFT_M = 1e-4
LEAST_SHAPE = 1e-3
NO_TURN = np.array([0.0, 0.0, 0.0, 1.0])


@dataclass(frozen=True)
class ClipMoment:
    turns: np.ndarray  # a quaternion for each bone the clip moves
    shift: np.ndarray  # of the hips, metres


@dataclass(frozen=True)
class Clip:
    """One animation. It stays on the spot: where the character walks is up to the app."""

    name: str
    bones: np.ndarray  # the bones it moves
    turns: np.ndarray  # (frame, bone, quaternion)
    shifts: np.ndarray  # (frame, x y z) of the hips away from the rest pose, metres
    shapes: dict[str, np.ndarray]  # face shape -> one value per frame

    @property
    def seconds(self) -> float:
        return (len(self.turns) - 1) / FPS

    def at(self, time: float) -> ClipMoment:
        before, share = self._place(time)
        turns, shifts = self.turns[before : before + 2], self.shifts[before : before + 2]
        return ClipMoment(
            part_way(turns[0], turns[1], share), shifts[0] + (shifts[1] - shifts[0]) * share
        )

    def shapes_at(self, time: float) -> dict[str, float]:
        frames = np.arange(len(self.turns))
        return {
            name: float(np.interp(time * FPS, frames, values))
            for name, values in self.shapes.items()
        }

    def _place(self, time: float) -> tuple[int, float]:
        """The frame before this time, and how far it is to the next one."""
        frame = min(max(time * FPS, 0.0), len(self.turns) - 1.0)
        before = min(int(frame), len(self.turns) - 2)
        return before, frame - before


@dataclass(frozen=True)
class OwnClips:
    """What a character's file brings along."""

    idle: Clip | None = None  # plays all the time, under everything else
    moves: tuple[Clip, ...] = ()  # each plays when it is asked for

    def named(self, name: str) -> Clip | None:
        return next((clip for clip in self.moves if clip.name == name.lower()), None)

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(clip.name for clip in self.moves)


class _Channel:
    """How one property of one node changes over time."""

    def __init__(self, glb: Glb, sampler: dict, path: str):
        self._times = glb.accessor(sampler["input"])[:, 0].astype(float)
        self._path, self._way = path, sampler.get("interpolation", "LINEAR")
        parts = 3 if self._way == "CUBICSPLINE" else 1  # a slope before and after each value
        values = glb.accessor(sampler["output"]).astype(float)
        self._values = values.reshape(len(self._times), parts, -1)

    def at(self, times: np.ndarray) -> np.ndarray:
        last = len(self._times) - 1
        if last == 0:
            return np.repeat(self._values[:, self._values.shape[1] // 2], len(times), 0)
        before = np.clip(np.searchsorted(self._times, times, "right") - 1, 0, last - 1)
        gap = np.maximum(self._times[before + 1] - self._times[before], 1e-9)
        share = np.clip((times - self._times[before]) / gap, 0, 1)
        if self._way == "STEP":
            return self._values[before + (share >= 1), 0]
        if self._way == "CUBICSPLINE":
            return self._along_curves(before, gap[:, None], share[:, None])
        start, end = self._values[before, 0], self._values[before + 1, 0]
        if self._path == "rotation":
            return part_way(unit_quaternions(start), unit_quaternions(end), share)
        return start + (end - start) * share[:, None]

    def _along_curves(self, before: np.ndarray, gap: np.ndarray, s: np.ndarray) -> np.ndarray:
        _, start, leaving = np.moveaxis(self._values[before], 1, 0)
        arriving, end, _ = np.moveaxis(self._values[before + 1], 1, 0)
        values = (
            (2 * s**3 - 3 * s**2 + 1) * start
            + (s**3 - 2 * s**2 + s) * gap * leaving
            + (3 * s**2 - 2 * s**3) * end
            + (s**3 - s**2) * gap * arriving
        )
        return unit_quaternions(values) if self._path == "rotation" else values


class ClipReader:
    """`turn` and `scale` bring the file to the app's size and direction."""

    def __init__(
        self, glb: Glb, tree: NodeTree, skeleton: Skeleton, turn: np.ndarray, scale: float
    ):
        self._glb, self._tree, self._skeleton = glb, tree, skeleton
        self._turn, self._scale = turn, scale
        self._hips = skeleton.index["Hips"]
        self._path = tree.with_ancestors(skeleton.nodes)

    def read(self) -> OwnClips:
        listed = list_animations(self._glb.json)
        idle = idle_of(listed)
        return OwnClips(
            idle=self._read(idle) if idle else None,
            moves=tuple(self._read(one) for one in listed if one is not idle),
        )

    def _read(self, listed: Listed) -> Clip:
        frames = max(2, round((listed.end - listed.start) * FPS) + 1)
        times = listed.start + np.arange(frames) / FPS
        changes: dict[int, dict[str, np.ndarray]] = {}
        for node, path, channel in self._channels(listed.animation):
            changes.setdefault(node, {})[path] = channel.at(times)
        turns, shifts = self._bones(changes, frames)
        moved = np.abs(turns - NO_TURN).max(axis=(0, 2)) > LEAST_TURN
        moved[self._hips] |= np.abs(shifts).max() > LEAST_SHIFT_M
        moved[self._skeleton.above(self._hips)] = False  # the hips already have their movement
        bones = np.nonzero(moved)[0]
        return Clip(listed.name, bones, turns[:, bones], shifts, self._shapes(changes))

    def _channels(self, animation: dict) -> Iterator[tuple[int, str, _Channel]]:
        for channel in animation["channels"]:
            target, sampler = channel["target"], animation["samplers"][channel["sampler"]]
            if "node" in target:
                yield target["node"], target["path"], _Channel(self._glb, sampler, target["path"])

    def _bones(
        self, changes: dict[int, dict[str, np.ndarray]], frames: int
    ) -> tuple[np.ndarray, np.ndarray]:
        """Each bone's turns relative to the one it hangs from, and the way of the hips."""
        world: dict[int | None, np.ndarray] = {None: np.eye(4)[None]}
        for node in self._path:
            above = world[self._tree.parent.get(node)]
            world[node] = above @ local_matrices(self._glb.json["nodes"][node], changes.get(node))
        away = np.empty((frames, len(self._skeleton), 3, 3))
        for bone, node in enumerate(self._skeleton.nodes):
            now, rest = _directions(world[node]), _directions(self._tree.world[node])
            away[:, bone] = self._turn @ now @ np.linalg.inv(rest) @ self._turn.T
        up = self._skeleton.hangs_from()
        local = away[:, up].swapaxes(-1, -2) @ away
        local[:, self._hips] = away[:, self._hips]
        turns = to_quaternions(local)
        turns[turns[..., 3] < 0] *= -1
        hips = self._skeleton.nodes[self._hips]
        way = world[hips][:, :3, 3] - self._tree.world[hips][:3, 3]
        shifts = np.broadcast_to(way @ self._turn.T * self._scale, (frames, 3))
        return turns, _on_the_spot(shifts)

    def _shapes(self, changes: dict[int, dict[str, np.ndarray]]) -> dict[str, np.ndarray]:
        shapes: dict[str, np.ndarray] = {}
        for number, paths in changes.items():
            node = self._glb.json["nodes"][number]
            if "weights" not in paths or "mesh" not in node:
                continue
            mesh = self._glb.json["meshes"][node["mesh"]]
            values = paths["weights"]
            if start := node.get("weights") or mesh.get("weights"):
                values = values - start  # the face already has these
            names = target_names(mesh, mesh["primitives"][0])
            for name, curve in zip(names, values.T, strict=False):
                if np.abs(curve).max() > LEAST_SHAPE:
                    shapes[name] = curve
        return shapes


def _directions(matrices: np.ndarray) -> np.ndarray:
    """The turning part of matrices that may also change size."""
    return units(matrices[..., :3, :3].swapaxes(-1, -2)).swapaxes(-1, -2)


def _on_the_spot(shifts: np.ndarray) -> np.ndarray:
    """Without the distance covered on the floor, so that nobody jumps back when it ends."""
    covered = (shifts[-1] - shifts[0]) * [1, 0, 1]
    return shifts - np.linspace(0, 1, len(shifts))[:, None] * covered
