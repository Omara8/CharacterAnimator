"""Bends the back, turns the head, aims the eyes and drops the jaw."""

import math

import numpy as np

from characteranimator.figure.maths import clamp, euler
from characteranimator.figure.proportions import Proportions
from characteranimator.figure.skeleton import TORSO, Skeleton
from characteranimator.performance.choreography import Choreography
from characteranimator.performance.posed import Posed

EYE_TURN_LIMIT, EYE_NOD_LIMIT = 0.45, 0.30
BREATH_TURN = 0.006
WIDEST_JAW = 0.32
NECK_SHARE = np.array([0.35, 0.38, 0.35])  # of the head's nod, turn and tilt


class Torso:
    def __init__(self, skeleton: Skeleton, proportions: Proportions, moves: Choreography):
        self._moves, self._eyes = moves, proportions.eyes
        self._spine = [name for name in TORSO if skeleton.has(name)]
        self._neck_share = NECK_SHARE if skeleton.has("Neck") else np.zeros(3)

    def pose(self, posed: Posed, i: int) -> None:
        body, ground = self._moves.body, self._moves.ground
        aim = self._moves.head_aim[i]
        forward = body["forward"][i]
        twist = body["twist"][i] + aim * 0.2 + 0.30 * self._moves.stride[i] * ground.walking[i]
        side = body["side"][i] + (body["hip"][i] + ground.support[i] * 0.02) * 1.35
        bend = np.array([forward, twist, side]) / len(self._spine)
        for name in self._spine:
            breath = 0 if name == "Spine" else BREATH_TURN * self._moves.breath[i]
            posed.hang(name, euler(bend[0] + breath, bend[1], bend[2]))
        head = np.array(
            [
                body["head_nod"][i] - forward * 0.6,
                body["head_turn"][i] + body["shake"][i] + aim * 0.75 - body["twist"][i] * 0.6,
                body["head_tilt"][i] - side * 0.5,
            ]
        )
        posed.hang("Neck", euler(*(head * self._neck_share)))
        posed.hang("Head", euler(*(head * (1 - self._neck_share))))
        posed.hang("Jaw", euler(WIDEST_JAW * self._moves.jaw[i], 0, 0))
        eyes = self._eye_turn(posed, i)
        posed.hang("LeftEye", eyes)
        posed.hang("RightEye", eyes)

    def _eye_turn(self, posed: Posed, i: int) -> np.ndarray:
        """Eyes on what is looked at, plus the glance the face asks for."""
        head = posed.way("Head")
        x, y, z = head.T @ (self._moves.looked_at[i] - posed.spot("Head") - head @ self._eyes)
        glance = self._moves.face.gaze[i]
        turn = math.atan2(x, max(z, 0.2)) + glance[0]
        nod = -math.atan2(y, math.hypot(x, z)) + glance[1]
        return euler(
            clamp(nod, -EYE_NOD_LIMIT, EYE_NOD_LIMIT),
            clamp(turn, -EYE_TURN_LIMIT, EYE_TURN_LIMIT),
            0,
        )
