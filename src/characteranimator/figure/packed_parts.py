"""Puts all parts of a character into one list of points and one of triangles.

Then a few steps draw everything, instead of several steps for every part.
"""

from dataclasses import dataclass

import numpy as np

from characteranimator.figure.meshes import Paint, Part

POINT_LAYOUT = "3f 3f 2f 4f 4f"
POINT_VALUES = ("position", "normal", "uv", "joint", "weight")


@dataclass(frozen=True)
class PackedPart:
    paint: Paint
    first: int  # corner of its first triangle, in the shared list
    corners: int


class PackedParts:
    """`parts` keeps the order of the model.

    The points that face shapes can move are numbered first. The triangles that cast a solid
    shadow come first in their list, so one step draws the shadow of all of them.
    """

    def __init__(self, parts: list[Part]):
        by_points = sorted(range(len(parts)), key=lambda i: not parts[i].shapes)
        self.shaped = [parts[i] for i in by_points if parts[i].shapes]
        self.shaped_points = sum(len(part.position) for part in self.shaped)
        self.points = np.vstack([_point_rows(parts[i]) for i in by_points])
        first_points = _starts(by_points, [len(part.position) for part in parts])

        # Drawn outlines are unlit shells around lit parts; they must not shade what is inside.
        has_lit = any(not part.paint.unlit for part in parts)
        casters = [i for i, part in enumerate(parts) if not (has_lit and part.paint.unlit)]
        solid = {i for i in casters if not _is_cut_out(parts[i])}
        by_triangles = sorted(range(len(parts)), key=lambda i: i not in solid)
        self.triangles = np.concatenate(
            [parts[i].triangles + np.uint32(first_points[i]) for i in by_triangles]
        )
        corners = [len(part.triangles) for part in parts]
        self.parts = [
            PackedPart(part.paint, first, count)
            for part, first, count in zip(
                parts, _starts(by_triangles, corners), corners, strict=True
            )
        ]
        self.solid_corners = sum(corners[i] for i in solid)
        self.cut_out_casters = [self.parts[i] for i in casters if i not in solid]


def _is_cut_out(part: Part) -> bool:
    return part.paint.cutout and part.paint.base_texture is not None


def _point_rows(part: Part) -> np.ndarray:
    values = [getattr(part, name) for name in POINT_VALUES]
    return np.hstack(values, dtype="f4", casting="same_kind")


def _starts(order: list[int], sizes: list[int]) -> list[int]:
    """Where each part begins when they are laid out in this order."""
    starts, total = [0] * len(order), 0
    for i in order:
        starts[i] = total
        total += sizes[i]
    return starts
