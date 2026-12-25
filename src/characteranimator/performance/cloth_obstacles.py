"""What loose cloth may not go through: the legs, the back of the body and the chest.

Each obstacle looks after some of the chains. `follow` learns once per frame where the body is,
then `push_out` moves the points that ended up inside. Points come as (chain, point, x y z),
without the first point of a chain: that one is fixed to the body.
"""

from typing import Protocol

import numpy as np

from characteranimator.figure.proportions import Proportions
from characteranimator.figure.skeleton import SIDES, Skeleton
from characteranimator.performance.posed import Posed

THIGH_CLEARANCE, SHIN_CLEARANCE = 1.21, 1.69  # times how thick the leg is
TORSO_CLEARANCE = 1.28, 1.045  # times the half width and half depth of the body
SINK_M, SWAY_M = 0.002, 0.05  # how far cloth in front may go into the chest and to the sides


class Obstacle(Protocol):
    def follow(self, posed: Posed) -> None: ...

    def push_out(self, points: np.ndarray) -> None: ...


class _Capsule:
    """A stretch of leg: everything nearer than `radius` to the line between two bones."""

    def __init__(self, start: str, end: str, radius: float):
        self._start, self._end, self._radius = start, end, radius

    def follow(self, posed: Posed) -> None:
        self._from = posed.spot(self._start)
        self._along = posed.spot(self._end) - self._from
        self._per_share = self._along / self._along.dot(self._along)

    def push_out(self, points: np.ndarray) -> None:
        """`points` is a plain list of them, whatever chain they belong to."""
        away = points - self._from
        share = np.minimum(np.maximum(away.dot(self._per_share), 0), 1)
        away -= share[:, None] * self._along
        squared = np.einsum("pi,pi->p", away, away)
        inside = squared < self._radius**2
        if inside.any():
            distance = np.maximum(np.sqrt(squared[inside]), 1e-6)[:, None]
            points[inside] += away[inside] / distance * (self._radius - distance)


class Legs:
    def __init__(self, size: Proportions):
        thigh, shin = size.thigh * THIGH_CLEARANCE, size.shin * SHIN_CLEARANCE
        self._capsules = [
            _Capsule(f"{side}{start}", f"{side}{end}", radius)
            for side in SIDES
            for start, end, radius in (("UpperLeg", "LowerLeg", thigh), ("LowerLeg", "Foot", shin))
        ]

    def follow(self, posed: Posed) -> None:
        for capsule in self._capsules:
            capsule.follow(posed)

    def push_out(self, points: np.ndarray) -> None:
        in_a_row = points.reshape(-1, 3)
        for capsule in self._capsules:
            capsule.push_out(in_a_row)
        points[:] = in_a_row.reshape(points.shape)


class Back:
    """An oval around the hips that widens downwards over the coat."""

    def __init__(self, size: Proportions):
        self._half = np.array([size.torso_width, size.torso_depth]) * TORSO_CLEARANCE
        self._widens = np.array([0.10, 0.12])  # per metre below the hips

    def follow(self, posed: Posed) -> None:
        self._hips, self._turn = posed.spot("Hips"), posed.way("Hips")

    def push_out(self, points: np.ndarray) -> None:
        local = (points - self._hips) @ self._turn
        below = np.minimum(np.maximum(-local[..., 1:2], 0), 0.8)
        share = local[..., ::2] / (self._half + self._widens * below)
        inside = np.sqrt(np.einsum("cpi,cpi->cp", share, share))
        is_in = inside < 1
        if is_in.any():
            local[..., ::2] *= np.where(is_in, 1 / np.maximum(inside, 0.3), 1)[..., None]
            points[:] = local @ self._turn.T + self._hips


class Chest:
    """Never sink into the chest, and swing only a little to the sides."""

    def __init__(self, skeleton: Skeleton, holders: np.ndarray, rest: np.ndarray):
        self._holders = holders
        local = rest - skeleton.rest[holders][:, None]
        self._low = local - [SWAY_M, np.inf, SINK_M]
        self._high = local + [SWAY_M, np.inf, np.inf]

    def follow(self, posed: Posed) -> None:
        self._turn, self._place = posed.turn[self._holders], posed.place[self._holders][:, None]

    def push_out(self, points: np.ndarray) -> None:
        local = (points - self._place) @ self._turn
        local = np.minimum(np.maximum(local, self._low), self._high)
        points[:] = local @ self._turn.transpose(0, 2, 1) + self._place
