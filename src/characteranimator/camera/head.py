"""How a head is held, as three angles or as a rotation matrix.

The matrix belongs to a head that faces a camera: x is to the right in its picture, y up and z
towards the camera. It is a turn about y, then a nod about x, then a tilt about z.
"""

import math

import numpy as np


def angles_of(matrix: np.ndarray) -> tuple[float, float, float]:
    """Turn, nod and tilt, in radians and with the signs of FaceSeen. Any scale is ignored."""
    axes = np.asarray(matrix, float)[:3, :3]
    across, up, ahead = (axes / np.linalg.norm(axes, axis=0)).T
    turn = math.atan2(ahead[0], ahead[2])
    nod = math.atan2(-ahead[1], math.hypot(ahead[0], ahead[2]))
    tilt = math.atan2(-across[1], up[1])
    return turn, nod, tilt


def matrix_of(turn: float, nod: float, tilt: float) -> np.ndarray:
    """The rotation that `angles_of` reads these angles from."""
    (a, b), (c, d), (e, f) = ((math.cos(x), math.sin(x)) for x in (turn, nod, tilt))
    turned = np.array([[a, 0, b], [0, 1, 0], [-b, 0, a]])
    nodded = np.array([[1, 0, 0], [0, c, -d], [0, d, c]])
    tilted = np.array([[e, f, 0], [-f, e, 0], [0, 0, 1]])
    return turned @ nodded @ tilted


def angles_from(straight: np.ndarray, now: np.ndarray) -> np.ndarray:
    """How far the head moved from `straight` to `now`, seen from the head itself and not from the
    camera. Both are turn, nod and tilt."""
    return np.array(angles_of(matrix_of(*straight).T @ matrix_of(*now)))


def camera_from(straight: np.ndarray) -> tuple[float, float]:
    """Where the camera stands for a head held like this: how far round to the person's own left,
    and how far above the eyes. Radians."""
    x, y, z = matrix_of(*straight)[2]
    return math.atan2(x, z), math.asin(max(-1.0, min(y, 1.0)))
