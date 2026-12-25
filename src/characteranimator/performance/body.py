"""Poses the whole skeleton for one frame of the choreography: feet first, hands last."""

from characteranimator.figure.proportions import Proportions
from characteranimator.figure.skeleton import Skeleton
from characteranimator.performance.arms import Arm
from characteranimator.performance.choreography import Choreography
from characteranimator.performance.limbs import SIDE_NAMES
from characteranimator.performance.lower_body import LowerBody
from characteranimator.performance.posed import Hanging, Posed
from characteranimator.performance.torso import Torso


class BodySolver:
    """Call `pose` for consecutive frames: the wrists and hips ease from one to the next."""

    def __init__(self, skeleton: Skeleton, proportions: Proportions, moves: Choreography):
        self._hanging = Hanging(skeleton)
        self._stages = [
            LowerBody(skeleton, proportions, moves),
            Torso(skeleton, proportions, moves),
            *(Arm(skeleton, proportions, moves, side) for side in SIDE_NAMES),
        ]

    def pose(self, i: int) -> Posed:
        posed = Posed(self._hanging)
        for stage in self._stages:
            stage.pose(posed, i)
        return posed
