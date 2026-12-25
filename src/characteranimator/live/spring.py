"""Easing for values that arrive one at a time. It moves exactly like `follow` and `ease`."""

import numpy as np


class Spring:
    """`stages` 1 moves like `follow`, 2 like `ease`."""

    def __init__(self, seconds: float, fps: int, start: np.ndarray, stages: int = 2):
        self._pull, self._fps = 2 / seconds, fps
        self._decay = np.exp(-self._pull / fps)
        self._places = [np.array(start, float) for _ in range(stages)]
        self._speeds = [np.zeros_like(place) for place in self._places]

    def step(self, goal: np.ndarray) -> np.ndarray:
        for stage, place in enumerate(self._places):
            away = place - goal
            push = (self._speeds[stage] + self._pull * away) / self._fps
            goal = goal + (away + push) * self._decay
            self._speeds[stage] = (self._speeds[stage] - self._pull * push) * self._decay
            self._places[stage] = goal
        return goal
