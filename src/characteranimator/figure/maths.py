"""Small rotation, matrix and smoothing helpers used by the 3D character.

A live character uses these hundreds of times per frame. For three numbers, plain Python sums are
many times faster than numpy's general functions, so the ones for a single vector use those.
"""

import math

import numpy as np

TINY = 1e-9
UP = np.array([0.0, 1.0, 0.0])


def clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


def length(vector: np.ndarray) -> float:
    return math.sqrt(vector.dot(vector))


def unit(vector: np.ndarray) -> np.ndarray:
    return vector / max(length(vector), TINY)


def cross(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    (ax, ay, az), (bx, by, bz) = a.tolist(), b.tolist()
    return np.array([ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx])


def frame(along: np.ndarray, towards: np.ndarray) -> np.ndarray:
    """A rotation whose first column is `along` and whose second leans to `towards`."""
    first = unit(along)
    second = unit(towards - first * first.dot(towards))
    return np.array([first, second, cross(first, second)]).T


def _turn(axis: np.ndarray, sine: float, bend: float) -> np.ndarray:
    """I + sine * K + bend * K @ K, where K is the matrix that crosses `axis` with a vector."""
    x, y, z = axis.tolist()
    sx, sy, sz = sine * x, sine * y, sine * z
    xy, xz, yz = bend * x * y, bend * x * z, bend * y * z
    xx, yy, zz = bend * x * x, bend * y * y, bend * z * z
    return np.array(
        [
            [1 - yy - zz, xy - sz, xz + sy],
            [xy + sz, 1 - xx - zz, yz - sx],
            [xz - sy, yz + sx, 1 - xx - yy],
        ]
    )


def between(start: np.ndarray, end: np.ndarray) -> np.ndarray:
    """The shortest rotation that turns one direction into another."""
    a, b = unit(start), unit(end)
    return _turn(cross(a, b), 1.0, 1 / (1 + max(float(a.dot(b)), -0.999)))


def between_each(starts: np.ndarray, ends: np.ndarray) -> np.ndarray:
    """`between` for every row of two lists of directions."""
    a, b = units(starts), units(ends)
    outer = b[:, :, None] * a[:, None, :]
    k = outer - outer.transpose(0, 2, 1)
    alike = np.maximum(np.einsum("ij,ij->i", a, b), -0.999)
    return np.eye(3) + k + k @ k / (1 + alike)[:, None, None]


def lengths(vectors: np.ndarray) -> np.ndarray:
    """The length of every vector in an array whose last axis is x, y, z."""
    return np.sqrt(np.einsum("...i,...i->...", vectors, vectors))


def units(vectors: np.ndarray) -> np.ndarray:
    return vectors / np.maximum(lengths(vectors), TINY)[..., None]


def about(axis: np.ndarray, angle: float) -> np.ndarray:
    return _turn(unit(axis), math.sin(angle), 1 - math.cos(angle))


class Hinges:
    """Turns about several axes that never change, all at once."""

    def __init__(self, axes: np.ndarray):
        x, y, z = units(axes).T
        zero = np.zeros_like(x)
        self._cross = np.array([[zero, -z, y], [z, zero, -x], [-y, x, zero]]).transpose(2, 0, 1)
        self._twice = self._cross @ self._cross

    def turns(self, angles: np.ndarray) -> np.ndarray:
        """`angles` has one column per axis, and gets a rotation for every number in it."""
        sine, bend = np.sin(angles)[..., None, None], 1 - np.cos(angles)[..., None, None]
        return np.eye(3) + sine * self._cross + bend * self._twice


def spin_vector(r: np.ndarray) -> np.ndarray:
    """Twice the sine of the angle times the axis of a rotation."""
    (_, xy, xz), (yx, _, yz), (zx, zy, _) = r.tolist()
    return np.array([zy - yz, xz - zx, yx - xy])


def angle_of(r: np.ndarray) -> float:
    return math.acos(clamp((float(r.trace()) - 1) / 2, -1, 1))


def part_of(r: np.ndarray, share: float) -> np.ndarray:
    """The same turn, but only `share` of the way."""
    angle = angle_of(r)
    return np.eye(3) if angle < 1e-4 else about(spin_vector(r), angle * share)


def euler(pitch: float, yaw: float, roll: float) -> np.ndarray:
    """Yaw, then pitch, then roll."""
    a, b, c = math.cos(pitch), math.cos(yaw), math.cos(roll)
    d, e, f = math.sin(pitch), math.sin(yaw), math.sin(roll)
    return np.array(
        [
            [b * c + e * d * f, e * d * c - b * f, e * a],
            [a * f, a * c, -d],
            [b * d * f - e * c, b * d * c + e * f, b * a],
        ]
    )


def look_at(eye: np.ndarray, target: np.ndarray) -> np.ndarray:
    z = unit(np.subtract(eye, target).astype(float))
    x = unit(cross(UP, z))
    m = np.eye(4)
    m[:3, :3] = [x, cross(z, x), z]
    m[:3, 3] = -m[:3, :3] @ np.asarray(eye, float)
    return m


def perspective(fov_degrees: float, aspect: float, near: float, far: float) -> np.ndarray:
    t = 1 / np.tan(np.radians(fov_degrees) / 2)
    return np.array(
        [
            [t / aspect, 0, 0, 0],
            [0, t, 0, 0],
            [0, 0, (far + near) / (near - far), 2 * far * near / (near - far)],
            [0, 0, -1, 0],
        ]
    )


def follow(target: np.ndarray, seconds: float | np.ndarray, fps: int) -> np.ndarray:
    """Chase a signal (frames first) without overshooting, taking about `seconds` to arrive."""
    target = np.asarray(target, float)
    out = np.empty_like(target)
    position, speed = target[0].copy(), np.zeros_like(target[0])
    pull = np.broadcast_to(2 / np.asarray(seconds, float), len(target))
    decay = np.exp(-pull / fps)
    for i, goal in enumerate(target):
        # The exact motion of a critically damped spring over one frame, right at any frame rate.
        away = position - goal
        push = (speed + pull[i] * away) / fps
        position = goal + (away + push) * decay[i]
        speed = (speed - pull[i] * push) * decay[i]
        out[i] = position
    return out


def ease(target: np.ndarray, seconds: float | np.ndarray, fps: int) -> np.ndarray:
    """`follow` twice: starts and stops gently, like a limb with weight."""
    return follow(follow(target, seconds, fps), seconds, fps)


def blur(signal: np.ndarray, seconds: float, fps: int) -> np.ndarray:
    """A bell-shaped average over time, along the first axis."""
    reach = max(1, int(np.ceil(seconds * fps * 3.5)))
    bell = np.exp(-0.5 * (np.arange(-reach, reach + 1) / fps / seconds) ** 2)
    padded = np.pad(np.asarray(signal, float), reach, mode="edge")
    return np.convolve(padded, bell / bell.sum(), "valid")


def smooth_step(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0, 1)
    return x * x * x * (10 - 15 * x + 6 * x * x)
