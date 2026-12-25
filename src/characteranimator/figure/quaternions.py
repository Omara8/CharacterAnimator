"""Turns written as four numbers (x, y, z, w), many at once: the way files store them."""

import numpy as np

NEARLY_ALIKE = 0.9995  # so close that a straight line between them is as good as an arc


def to_turns(quaternions: np.ndarray) -> np.ndarray:
    """A rotation matrix for every quaternion."""
    x, y, z, w = np.moveaxis(np.asarray(quaternions, float), -1, 0)
    rows = [
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ]
    return np.moveaxis(np.array(rows), (0, 1), (-2, -1))


def to_quaternions(turns: np.ndarray) -> np.ndarray:
    """The other way round. Every product of two of the four numbers can be read from the matrix;
    the products with the largest of them give the most exact answer."""
    (xx, xy, xz), (yx, yy, yz), (zx, zy, zz) = np.moveaxis(turns, (-2, -1), (0, 1))
    products = np.array(
        [
            [1 + xx - yy - zz, xy + yx, xz + zx, zy - yz],
            [xy + yx, 1 - xx + yy - zz, yz + zy, xz - zx],
            [xz + zx, yz + zy, 1 - xx - yy + zz, yx - xy],
            [zy - yz, xz - zx, yx - xy, 1 + xx + yy + zz],
        ]
    )
    products = np.moveaxis(products, (0, 1), (-2, -1))
    largest = np.diagonal(products, axis1=-2, axis2=-1).argmax(axis=-1)
    return unit_quaternions(
        np.take_along_axis(products, largest[..., None, None], axis=-2)[..., 0, :]
    )


def unit_quaternions(quaternions: np.ndarray) -> np.ndarray:
    return quaternions / np.linalg.norm(quaternions, axis=-1, keepdims=True)


def part_way(start: np.ndarray, end: np.ndarray, share: float | np.ndarray) -> np.ndarray:
    """From one turn towards another at an even pace, the short way round. `share` has a number
    for each of them, or is one number for all."""
    share = np.asarray(share, float)[..., None]
    alike = np.einsum("...i,...i->...", start, end)[..., None]
    end, alike = np.where(alike < 0, -end, end), np.minimum(np.abs(alike), 1.0)
    angle = np.arccos(alike)
    sine = np.where(alike > NEARLY_ALIKE, 1.0, np.sin(angle))
    first = np.where(alike > NEARLY_ALIKE, 1 - share, np.sin((1 - share) * angle) / sine)
    second = np.where(alike > NEARLY_ALIKE, share, np.sin(share * angle) / sine)
    return unit_quaternions(first * start + second * end)
