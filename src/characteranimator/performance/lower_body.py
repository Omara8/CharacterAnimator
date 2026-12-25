"""Stands and walks: hips over the feet, knees between them."""

import math

import numpy as np

from characteranimator.figure.maths import clamp, euler
from characteranimator.figure.proportions import Proportions
from characteranimator.figure.skeleton import Skeleton
from characteranimator.performance.choreography import Choreography
from characteranimator.performance.footsteps import LIFT_M
from characteranimator.performance.limbs import SIDE_NAMES, TwoBones, reach
from characteranimator.performance.posed import Posed

FORWARD = np.array([0.0, 0.0, 1.0])
BALL_OF_FOOT = 0.70  # of the way from the ankle to the toe tips
STEP_BOB_M = 0.012
STEP_S = 0.56
KNEE_SLACK_M = 0.012
WEIGHT_SHIFT_M = 0.035
LEG_STRETCH = 0.996
RISE_AGAIN_S = 0.13


class LowerBody:
    """Lengths in the choreography are for the original body; `leg` scales them to this one."""

    def __init__(self, skeleton: Skeleton, proportions: Proportions, moves: Choreography):
        self._bones, self._moves, self._size = skeleton, moves, proportions
        self._legs = {
            side: TwoBones(
                *(skeleton.at(f"{name}{bone}") for bone in ("UpperLeg", "LowerLeg", "Foot")),
                FORWARD,
            )
            for side, name in SIDE_NAMES.items()
        }
        self._sockets = {
            side: skeleton.at(f"{name}UpperLeg") - skeleton.at("Hips")
            for side, name in SIDE_NAMES.items()
        }
        self._rise = 1 - math.exp(-1 / moves.fps / RISE_AGAIN_S)
        self._sunk: float | None = None

    def pose(self, posed: Posed, i: int) -> None:
        heading = euler(0, self._moves.ground.facing[i], 0)
        ankles = {side: self._ankle(i, side) for side in SIDE_NAMES}
        hips, turn = self._hips(i, heading)
        hips[1] -= self._lower_until_feet_reach(hips, turn, ankles)
        posed.set("Hips", hips, turn)
        for side in SIDE_NAMES:
            self._leg(posed, i, side, heading, *ankles[side])

    def _hips(self, i: int, heading: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        ground, body, leg = self._moves.ground, self._moves.body, self._size.leg
        walking = ground.walking[i]
        sideways = ground.support[i] * WEIGHT_SHIFT_M * (0.5 + 0.5 * walking) + body["hip"][i]
        turn = heading @ euler(
            body["forward"][i] * 0.35, -0.16 * self._moves.stride[i] * walking, -sideways * 1.1
        )
        bob = STEP_BOB_M * walking * math.cos(2 * math.pi * i / self._moves.fps / STEP_S)
        drop = (KNEE_SLACK_M + abs(sideways) * 0.10 + body["sink"][i] + bob) * leg
        shift = np.array([sideways, 0, -0.25 * body["forward"][i]]) * leg
        height = self._bones.at("Hips")[1] - drop
        return ground.root[i] * leg + heading @ shift + [0, height, 0], turn

    def _ankle(self, i: int, side: int) -> tuple[np.ndarray, np.ndarray]:
        """Where the ankle must be so that the sole stands where the step put it."""
        path = self._moves.ground.feet[side]
        ankle = self._bones.at(f"{SIDE_NAMES[side]}Foot")
        pitch = path.pitch[i]
        ahead = self._size.foot_front * BALL_OF_FOOT if pitch > 0 else self._size.foot_back
        pivot = np.array([ankle[0], 0, ankle[2] + ahead])
        rock, facing = euler(pitch, 0, 0), euler(0, path.facing[i], 0)
        raised = rock @ (ankle - pivot) + pivot - np.array([ankle[0], 0, 0])
        return path.place[i] * self._size.leg + facing @ raised, facing @ rock

    def _leg(
        self,
        posed: Posed,
        i: int,
        side: int,
        heading: np.ndarray,
        ankle: np.ndarray,
        sole: np.ndarray,
    ) -> None:
        name, leg, path = SIDE_NAMES[side], self._legs[side], self._moves.ground.feet[side]
        posed.hang(f"{name}UpperLeg")
        hip = posed.spot(f"{name}UpperLeg")
        toes_out = path.facing[i] - self._moves.ground.facing[i]
        knee_way = heading @ euler(0, toes_out * 0.8, 0) @ FORWARD
        aim = reach(hip, ankle, leg.first, leg.second, knee_way)
        upper, lower = leg.turns(aim)
        knee = hip + aim.upper * leg.first
        posed.set(f"{name}UpperLeg", hip, upper)
        posed.set(f"{name}LowerLeg", knee, lower)
        posed.set(f"{name}Foot", knee + aim.lower * leg.second, sole)
        on_ground = clamp(1 - path.place[i, 1] / (LIFT_M * 0.8), 0, 1)
        posed.hang(f"{name}Toes", euler(-max(path.pitch[i], 0) * 0.9 * on_ground, 0, 0))

    def _lower_until_feet_reach(self, hips: np.ndarray, turn: np.ndarray, ankles: dict) -> float:
        """How much lower the hips must be for both legs to reach. Rises back gently."""
        needed = 0.0
        for side in SIDE_NAMES:
            socket = hips + turn @ self._sockets[side]
            gap = (ankles[side][0] - socket).tolist()
            longest = self._legs[side].length * LEG_STRETCH
            level = gap[0] ** 2 + gap[2] ** 2
            room = max(longest**2 - level, (0.13 * longest) ** 2)
            needed = max(needed, -gap[1] - math.sqrt(room))
        if self._sunk is None or needed > self._sunk:
            self._sunk = needed
        else:
            self._sunk += (needed - self._sunk) * self._rise
        return self._sunk
