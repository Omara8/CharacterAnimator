"""Plays the animations of a character's own file over what the app does with its body."""

from dataclasses import dataclass, replace
from itertools import pairwise

import numpy as np

from characteranimator.figure.clips import FPS, Clip, OwnClips
from characteranimator.figure.maths import euler, smooth_step
from characteranimator.figure.quaternions import part_way, to_quaternions, to_turns
from characteranimator.figure.skeleton import TORSO, Skeleton
from characteranimator.performance.limbs import SIDE_NAMES
from characteranimator.performance.posed import Posed

BLEND_S = 0.4  # from the app's own pose into a clip, and back
MOST_BLENDING = 0.35  # of a very short clip
LOOP_BLEND_S = 0.4  # the end of an idle runs into its start
LEGS = ("UpperLeg", "LowerLeg", "Foot", "Toes")


@dataclass(frozen=True)
class Run:
    """A clip that was asked for."""

    clip: Clip
    start: float
    end: float

    @classmethod
    def whole(cls, clip: Clip, start: float) -> "Run":
        return cls(clip, start, start + clip.seconds)

    def cut(self, at: float) -> "Run":
        """Gives way to something else from this moment on."""
        return replace(self, end=min(self.end, at + BLEND_S))

    def strength(self, time: float) -> float:
        """0 is the app's own pose, 1 the clip's."""
        blend = min(BLEND_S, MOST_BLENDING * (self.end - self.start))
        return float(smooth_step(min(time - self.start, self.end - time) / max(blend, 1e-6)))


def in_turn(runs: list[Run]) -> list[Run]:
    """Each one gives way to the next."""
    return [run.cut(following.start) for run, following in pairwise(runs)] + runs[-1:]


def moves_the_legs(clip: Clip, skeleton: Skeleton) -> bool:
    legs = {skeleton.index[side + bone] for side in SIDE_NAMES.values() for bone in LEGS[:3]}
    return not legs.isdisjoint(clip.bones.tolist())


def _looped(clip: Clip) -> Clip:
    """An idle as changes to its own first frame, ending as it begins. The app stands on its legs,
    so those are left out: the feet would slide."""
    time = np.arange(len(clip.turns)) / FPS
    back = smooth_step((time - time[-1]) / min(LOOP_BLEND_S, clip.seconds / 2) + 1)
    turns = part_way(clip.turns, clip.turns[:1], back[:, None])
    first = to_turns(clip.turns[0])
    return replace(clip, turns=to_quaternions(first.swapaxes(-1, -2) @ to_turns(turns)))


def _stands_on(skeleton: Skeleton) -> set[int]:
    """The hips, and the legs with everything on them but loose cloth."""
    loose = {bone for chain in skeleton.chains for bone in chain}
    legs = {
        skeleton.index[side + bone]
        for side in SIDE_NAMES.values()
        for bone in LEGS
        if skeleton.has(side + bone)
    }
    on_them = {
        bone
        for bone in range(len(skeleton))
        if bone not in loose and not legs.isdisjoint(skeleton.above(bone))
    }
    return {skeleton.index["Hips"], *legs, *on_them}


class _Body:
    """The bones that are not cloth, in groups that can be hung one after another."""

    def __init__(self, skeleton: Skeleton):
        loose = {bone for chain in skeleton.chains for bone in chain}
        hips, up = skeleton.index["Hips"], skeleton.hangs_from()
        depth = {hips: 0}
        for bone in [*reversed(skeleton.above(hips)), *skeleton.order]:
            if bone not in depth and bone not in loose and int(up[bone]) in depth:
                depth[bone] = depth[int(up[bone])] + 1
        self.bones = np.array(list(depth))
        deep = np.array(list(depth.values()))
        self.levels = [self.bones[deep == d] for d in range(1, deep.max() + 1)]
        self.hips, self._up = hips, up

    def turns(self, posed: Posed) -> np.ndarray:
        """How each bone is turned relative to the one it follows; cloth, not posed yet, is not."""
        posed.follow(self.bones)
        local = np.tile(np.eye(3), (len(self._up), 1, 1))
        above = posed.turn[self._up[self.bones]]
        local[self.bones] = above.swapaxes(-1, -2) @ posed.turn[self.bones]
        local[self.hips] = posed.turn[self.hips]
        return local

    def hang(self, posed: Posed, hips: np.ndarray, turns: np.ndarray) -> None:
        posed.set_bone(self.hips, hips, turns[self.hips])
        for level in self.levels:
            posed.hang_bones(level, turns[level])


class ClipLayer:
    """The idle runs all the time; `runs` holds what was asked for, in order of time."""

    def __init__(self, skeleton: Skeleton, clips: OwnClips, runs: list[Run]):
        self.runs = runs
        self._skeleton = skeleton
        self._body = _Body(skeleton)
        self._idle = _looped(clips.idle) if clips.idle else None
        if self._idle:
            stands_on = _stands_on(skeleton)
            self._idles = np.array([b not in stands_on for b in self._idle.bones.tolist()], bool)

    @property
    def breathes(self) -> bool:
        """Whether the idle moves the chest, so that the app must not breathe as well."""
        spine = {self._skeleton.index[name] for name in TORSO if self._skeleton.has(name)}
        return self._idle is not None and not spine.isdisjoint(self._idle.bones.tolist())

    def dress(
        self, posed: Posed, time: float, spot: np.ndarray, facing: float
    ) -> np.ndarray | None:
        """Changes the pose of the body. Returns how each bone is bent, for the cloth to follow,
        or nothing when no clip plays. `spot` and `facing` say where the character stands.
        """
        playing = [(run, share) for run in self.runs if (share := run.strength(time)) > 0]
        if not playing and self._idle is None:
            return None
        turns, place = self._body.turns(posed), posed.place[self._body.hips]
        if self._idle:
            moment = self._idle.at(time % self._idle.seconds)
            bones = self._idle.bones[self._idles]
            turns[bones] = turns[bones] @ to_turns(moment.turns[self._idles])
        for run, share in playing:
            place = self._blend(turns, place, run, time, share, spot, facing)
        self._body.hang(posed, place, turns)
        return turns

    def _blend(
        self,
        turns: np.ndarray,
        place: np.ndarray,
        run: Run,
        time: float,
        share: float,
        spot: np.ndarray,
        facing: float,
    ) -> np.ndarray:
        """Brings `turns` nearer to the clip, and returns where the hips are then."""
        moment, bones, hips = run.clip.at(time - run.start), run.clip.bones, self._body.hips
        heading, goal = euler(0, facing, 0), to_turns(moment.turns)
        goal[bones == hips] = heading @ goal[bones == hips]
        turns[bones] = to_turns(part_way(to_quaternions(turns[bones]), to_quaternions(goal), share))
        if hips not in bones:
            return place
        stands = spot + heading @ (self._skeleton.rest[hips] + moment.shift)
        return place + (stands - place) * share

    def shapes(self, time: float) -> dict[str, float]:
        """What the clips do with the face."""
        shapes: dict[str, float] = {}
        for run in self.runs:
            if run.clip.shapes and (share := run.strength(time)) > 0:
                for name, value in run.clip.shapes_at(time - run.start).items():
                    shapes[name] = max(shapes.get(name, 0.0), value * share)
        return shapes
