"""The last part of a sound that keeps coming in."""

import numpy as np


class History:
    """Holds the newest `length` samples. A position counts from the start of the whole sound."""

    def __init__(self, length: int):
        self.samples = np.zeros(length)
        self.end = 0  # the position after the newest sample

    @property
    def start(self) -> int:
        return self.end - len(self.samples)

    def add(self, piece: np.ndarray) -> None:
        kept = len(self.samples) - len(piece)
        self.samples[:kept] = self.samples[len(piece) :].copy()
        self.samples[kept:] = piece
        self.end += len(piece)
