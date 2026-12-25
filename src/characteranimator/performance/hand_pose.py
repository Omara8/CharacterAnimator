"""What a hand position is made of. Distances are for the body the moves were designed on and
scale to others.

`x` points away from the body's middle, `y` up, `z` forward, so one description serves both hands.
"""

from dataclasses import dataclass

import numpy as np

Triple = tuple[float, float, float]
ELBOW_DOWN: Triple = (0.55, -0.6, -0.6)
ELBOW_LOW: Triple = (0.55, -0.9, -0.4)


@dataclass(frozen=True)
class HandPose:
    place: Triple  # the wrist: from the middle of the shoulders, or of the eyes when `by_face`
    fingers: Triple  # which way the fingers point
    palm: Triple  # which way the palm faces
    curl: tuple[float, float, float, float]  # index to little finger, radians
    thumb: float = 0.2
    elbow: Triple = ELBOW_DOWN
    by_face: bool = False
    touching: bool = False  # on the body or the other hand: as big at any loudness

    def numbers(self) -> np.ndarray:
        turns = (*self.fingers, *self.palm, *self.curl, self.thumb, *self.elbow)
        return np.array([*self.place, *turns, float(self.by_face)])


# Where each quantity sits in `HandPose.numbers()`.
PLACE, FINGERS, PALM = slice(0, 3), slice(3, 6), slice(6, 9)
CURL, THUMB, ELBOW, BY_FACE = slice(9, 13), 13, slice(14, 17), 17


def bent(amount: float) -> tuple[float, float, float, float]:
    return (amount, amount, amount + 0.06, amount + 0.12)


def pointing(others: float = 1.3) -> tuple[float, float, float, float]:
    return (0.0, others, others + 0.05, others + 0.1)
