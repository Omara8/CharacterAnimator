"""Values that move to a new setting in small steps, so that a change is never heard as a click."""

import numpy as np

SHARE_PER_PIECE = 0.3
CLOSE_ENOUGH = 1e-3


class Glide:
    def __init__(self, value: float):
        self.value = value

    def toward(self, target: float, length: int) -> np.ndarray | float:
        """The factor for each of the next `length` samples, or one number once it has arrived."""
        start = self.value
        if start == target:
            return target
        self.value = start + SHARE_PER_PIECE * (target - start)
        if abs(target - self.value) < CLOSE_ENOUGH:
            self.value = target
        return ramp(start, self.value, length)


def ramp(start: float, end: float, length: int) -> np.ndarray:
    """From just after `start` to exactly `end`, so that ramps in a row join evenly."""
    return start + (end - start) * np.arange(1, length + 1) / length
