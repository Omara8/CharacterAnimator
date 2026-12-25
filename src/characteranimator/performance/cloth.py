"""Swings the loose bones: coat tails, capes, scarves and hair, without going through the body."""

from dataclasses import dataclass
from itertools import pairwise

import numpy as np

from characteranimator.figure.maths import between_each, lengths
from characteranimator.figure.proportions import Proportions
from characteranimator.figure.skeleton import Skeleton
from characteranimator.performance.cloth_obstacles import Back, Chest, Legs, Obstacle
from characteranimator.performance.posed import Posed

SUBSTEPS = 3
PASSES = 3
SAG = np.array([0.0, -2.5, 0.0])  # pull beyond the shape the cloth was modelled in, m/s2
STIFFNESS_ALONG = [0, 1.6, 1.1, 0.8, 0.6]  # from the first point of a chain to the last
NEIGHBOUR_SLACK_M = 0.02
WIDEST_NEIGHBOUR_GAP_M = 0.36
NEIGHBOUR_PULL = 0.25  # of a wrong distance, how much each of the two gives way per pass
SETTLE_STEPS = 90


@dataclass(frozen=True)
class Kind:
    """How one sort of cloth behaves."""

    stiffness: float  # how strongly it returns to its modelled shape
    drag: float = 3.2  # how quickly swinging dies down
    hits_legs: bool = False
    hits_torso: bool = False
    stays_in_front: bool = False


SKIRT = Kind(stiffness=34.0, hits_legs=True)
CAPE = Kind(stiffness=75.0, hits_torso=True)
SCARF = Kind(stiffness=110.0, drag=30.0, stays_in_front=True)
HAIR = Kind(stiffness=140.0, drag=9.0)


def kind_of(skeleton: Skeleton, chain: list[int]) -> Kind:
    """Told apart by what the chain hangs from and whether it is in front or behind."""
    holder = skeleton.names[skeleton.parent[chain[0]]]
    if holder == "Head":
        return HAIR
    if holder in ("Hips", "Spine") or "Leg" in holder:
        return SKIRT
    middle = skeleton.rest[chain].mean(axis=0)
    return SCARF if middle[2] > skeleton.at("Spine")[2] + 0.05 else CAPE


def _around(skeleton: Skeleton, chain: list[int]) -> float:
    """Order around the body starting and ending at the front, where coats are open."""
    x, _, z = skeleton.rest[chain[0]]
    return float(np.arctan2(x, -z))


def _drawn(skeleton: Skeleton, chain: list[int], points: int) -> np.ndarray:
    """Where a chain lies at rest, carried on straight past its last bone up to `points` points."""
    places = skeleton.rest[chain]
    beyond = np.arange(1, points - len(chain) + 1)[:, None] * (places[-1] - places[-2])
    return np.vstack([places, places[-1] + beyond])


class _Sheet:
    """All chains, side by side, simulated together. Arrays are (chain, point, x y z).

    Every chain has at least one point past its last bone, so that bone has something to aim at.
    Shorter chains get more of them, to be as long as the longest: nothing depends on those.
    """

    def __init__(self, skeleton: Skeleton, size: Proportions, fps: int):
        chains, kinds = self._in_order(skeleton)
        holders = np.array([skeleton.parent[chain[0]] for chain in chains])
        sizes = np.array([len(chain) for chain in chains])
        points = int(sizes.max()) + 1
        rest = np.array([_drawn(skeleton, chain, points) for chain in chains])
        self._holders = holders
        self._from_holder = rest - skeleton.rest[holders][:, None]
        self._steps = np.diff(rest, axis=1)
        self._lengths = lengths(self._steps)
        self._bones = np.concatenate(chains)
        self._is_bone = np.arange(points - 1) < sizes[:, None]
        self._bone_at = np.zeros((len(chains), points - 1), int)
        self._bone_at[self._is_bone] = self._bones
        self._find_forces(kinds, np.arange(points) / sizes[:, None], 1 / fps / SUBSTEPS)
        self._link_neighbours(rest, kinds, sizes)
        self._obstacles = [
            (chosen, obstacle)
            for kind in dict.fromkeys(kinds)
            for chosen in [slice(kinds.index(kind), kinds.index(kind) + kinds.count(kind))]
            for obstacle in self._in_the_way(skeleton, size, kind, holders[chosen], rest[chosen])
        ]
        self._now = self._before = self._goal = rest

    @staticmethod
    def _in_order(skeleton: Skeleton) -> tuple[list[list[int]], list[Kind]]:
        """Chains of one kind together, and in there those of one length, around the body."""
        kinds = [kind_of(skeleton, chain) for chain in skeleton.chains]
        first = list(dict.fromkeys(kinds))

        def place(item: tuple[list[int], Kind]) -> tuple[int, int, float]:
            chain, kind = item
            return first.index(kind), len(chain), _around(skeleton, chain)

        ordered = sorted(zip(skeleton.chains, kinds, strict=True), key=place)
        return [chain for chain, _ in ordered], [kind for _, kind in ordered]

    @staticmethod
    def _in_the_way(
        skeleton: Skeleton, size: Proportions, kind: Kind, holders: np.ndarray, rest: np.ndarray
    ) -> list[Obstacle]:
        obstacles: list[Obstacle] = []
        if kind.hits_legs:
            obstacles.append(Legs(size))
        if kind.hits_torso:
            obstacles.append(Back(size))
        if kind.stays_in_front:
            obstacles.append(Chest(skeleton, holders, rest[:, 1:]))
        return obstacles

    def _find_forces(self, kinds: list[Kind], along: np.ndarray, dt: float) -> None:
        """What one small step of time does; `along` is 0 at the start of a chain, 1 at its end."""
        stiffness = np.array([kind.stiffness for kind in kinds])[:, None]
        share = np.interp(along, np.linspace(0, 1, len(STIFFNESS_ALONG)), STIFFNESS_ALONG)
        self._pull = (4 * stiffness * share * dt * dt)[..., None]
        self._sag = SAG * dt * dt
        self._keeps_speed = np.array([1 - kind.drag * dt for kind in kinds])[:, None, None]

    def _link_neighbours(self, rest: np.ndarray, kinds: list[Kind], sizes: np.ndarray) -> None:
        """How near and how far each chain may be from the next one, point by point."""
        gaps = lengths(np.diff(rest, axis=0))
        alike = np.array([a == b for a, b in pairwise(kinds)], bool) & (np.diff(sizes) == 0)
        linked = (alike & (gaps[:, 0] < WIDEST_NEIGHBOUR_GAP_M))[:, None]
        self._nearest = np.where(linked, gaps - NEIGHBOUR_SLACK_M, 0)[:, 1:]
        self._farthest = np.where(linked, gaps + NEIGHBOUR_SLACK_M, np.inf)[:, 1:]

    def _goals(self, posed: Posed, bends: np.ndarray | None) -> np.ndarray:
        """Where the cloth would be if it were stiff, but for `bends`: a turn for every bone."""
        turn, place = posed.turn[self._holders], posed.place[self._holders]
        if bends is None:
            return self._from_holder @ turn.transpose(0, 2, 1) + place[:, None]
        goals = [place + np.einsum("cij,cj->ci", turn, self._from_holder[:, 0])]
        for i in range(self._steps.shape[1]):
            bend = np.where(self._is_bone[:, i, None, None], bends[self._bone_at[:, i]], np.eye(3))
            turn = turn @ bend
            goals.append(goals[-1] + np.einsum("cij,cj->ci", turn, self._steps[:, i]))
        return np.stack(goals, axis=1)

    def settle(self, posed: Posed, bends: np.ndarray | None) -> None:
        self._now = self._before = self._goal = self._goals(posed, bends)
        for _ in range(SETTLE_STEPS):
            self.step(posed, bends)

    def step(self, posed: Posed, bends: np.ndarray | None) -> None:
        for _, obstacle in self._obstacles:
            obstacle.follow(posed)
        goal = self._goals(posed, bends)
        for k in range(1, SUBSTEPS + 1):
            aim = self._goal + (goal - self._goal) * (k / SUBSTEPS)
            speed = (self._now - self._before) * self._keeps_speed
            moved = self._now + speed + (aim - self._now) * self._pull + self._sag
            moved[:, 0] = aim[:, 0]
            for _ in range(PASSES):
                self._keep_lengths(moved)
                self._keep_neighbours(moved)
                for chosen, obstacle in self._obstacles:
                    obstacle.push_out(moved[chosen, 1:])
            self._before, self._now = self._now, moved
        self._goal = goal
        self._hang(posed)

    def _keep_lengths(self, points: np.ndarray) -> None:
        for i in range(points.shape[1] - 1):
            start = points[:, i]
            gap = points[:, i + 1] - start
            stretch = self._lengths[:, i] / np.maximum(lengths(gap), 1e-6)
            points[:, i + 1] = start + gap * stretch[:, None]

    def _keep_neighbours(self, points: np.ndarray) -> None:
        gap = points[1:, 1:] - points[:-1, 1:]
        size = np.maximum(lengths(gap), 1e-6)
        excess = size - np.minimum(np.maximum(size, self._nearest), self._farthest)
        fix = gap * (excess / size * NEIGHBOUR_PULL)[..., None]
        points[:-1, 1:] += fix
        points[1:, 1:] -= fix

    def _hang(self, posed: Posed) -> None:
        """Turn the bones to lie along the simulated points."""
        steps = np.diff(self._now, axis=1)
        turn, turns = posed.turn[self._holders], []
        for i in range(steps.shape[1]):
            hanging = np.einsum("cij,cj->ci", turn, self._steps[:, i])
            turn = between_each(hanging, steps[:, i]) @ turn
            turns.append(turn)
        turns = np.stack(turns, axis=1)
        posed.set_bones(self._bones, self._now[:, :-1][self._is_bone], turns[self._is_bone])


class Cloth:
    """All the loose parts of one character. `bends` is what an animation from the character's own
    file does with them: they swing around that."""

    def __init__(self, skeleton: Skeleton, size: Proportions, fps: int):
        self._sheet = _Sheet(skeleton, size, fps) if skeleton.chains else None

    def settle(self, posed: Posed, bends: np.ndarray | None = None) -> None:
        if self._sheet:
            self._sheet.settle(posed, bends)

    def step(self, posed: Posed, bends: np.ndarray | None = None) -> None:
        if self._sheet:
            self._sheet.step(posed, bends)
