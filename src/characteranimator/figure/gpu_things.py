"""Small helpers for everything that draws: shader files, matrices, and giving memory back."""

from pathlib import Path
from typing import Protocol

import numpy as np

SHADERS = Path(__file__).with_name("shaders")


class Releasable(Protocol):
    def release(self) -> None: ...


class Belongings:
    """Remembers what was made on the graphics card, so that all of it can be given back."""

    def __init__(self):
        self._things: list[Releasable] = []

    def keep[T: Releasable](self, thing: T) -> T:
        self._things.append(thing)
        return thing

    def release(self) -> None:
        """Newest first, because later things are made from earlier ones."""
        while self._things:
            self._things.pop().release()


def shader(name: str) -> str:
    return (SHADERS / name).read_text(encoding="utf-8")


def column_major(matrix: np.ndarray) -> bytes:
    return matrix.astype("f4").T.tobytes()
