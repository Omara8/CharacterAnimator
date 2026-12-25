"""Works out on the graphics card where the face shapes in use put each point."""

import moderngl
import numpy as np

from characteranimator.figure.gpu_things import Belongings, shader
from characteranimator.figure.meshes import Part, Shape

NOTICEABLE = 1e-4
POINTS_PER_LINE = 1024  # every OpenGL 3.3 card can hold pictures this wide
DOT = np.dtype([("point", "u4"), ("position", "3f4"), ("normal", "3f4")])


class FacePoints:
    """Two pictures with one place per point: its position, and its normal.

    The face at rest is drawn into them as dots, one per point, and then every shape in use as
    dots that add up, one for each point it moves. So a model may have any number of shapes, and
    those not in use cost nothing.
    """

    def __init__(self, gpu: moderngl.Context, parts: list[Part]):
        """`parts` in the order in which their points are numbered."""
        self._gpu, self._own = gpu, Belongings()
        keep = self._own.keep
        self._count = sum(len(part.position) for part in parts)
        size = POINTS_PER_LINE, self._count // POINTS_PER_LINE + 1
        self._pictures = [keep(gpu.texture(size, 4, dtype="f4")) for _ in ("position", "normal")]
        for picture in self._pictures:
            picture.filter = (moderngl.NEAREST, moderngl.NEAREST)
        self._spans: dict[str, tuple[int, int]] = {}  # shape -> its first dot, how many
        if self._count:
            self._target = keep(gpu.framebuffer(self._pictures))
            self._program = keep(
                gpu.program(shader("face_points.vert"), shader("face_points.frag"))
            )
            self._program["size"].value = size
            dots = keep(gpu.buffer(self._dots(parts)))
            self._dotted = keep(
                gpu.vertex_array(self._program, [(dots, "1u4 3f4 3f4", *DOT.names)])
            )

    def _dots(self, parts: list[Part]) -> np.ndarray:
        """The face at rest, then every shape, noting where each one begins."""
        starts = np.cumsum([0, *(len(part.position) for part in parts)])
        dots = [
            _dots(np.arange(len(part.position)) + start, part.position, part.normal)
            for part, start in zip(parts, starts, strict=False)
        ]
        total = self._count
        for name in dict.fromkeys(name for part in parts for name in part.shapes):
            moved = [
                _shape_dots(part.shapes[name], start)
                for part, start in zip(parts, starts, strict=False)
                if name in part.shapes
            ]
            count = sum(map(len, moved))
            if count:
                self._spans[name] = total, count
                dots += moved
                total += count
        return np.concatenate(dots)

    def update(self, amounts: dict[str, float]) -> None:
        if not self._count:
            return
        self._target.use()
        self._target.clear()
        self._gpu.enable_only(moderngl.BLEND)
        self._gpu.blend_func = moderngl.ONE, moderngl.ONE
        self._add(0, self._count, 1.0)
        for name, amount in amounts.items():
            if amount >= NOTICEABLE and name in self._spans:
                self._add(*self._spans[name], amount)

    def _add(self, first: int, count: int, amount: float) -> None:
        self._program["amount"].value = amount
        self._dotted.render(moderngl.POINTS, count, first=first)

    def use(self, position_unit: int, normal_unit: int) -> None:
        for picture, unit in zip(self._pictures, (position_unit, normal_unit), strict=True):
            picture.use(unit)

    def release(self) -> None:
        self._own.release()


def _dots(points: np.ndarray, position: np.ndarray, normal: np.ndarray | None) -> np.ndarray:
    dots = np.zeros(len(points), DOT)
    dots["point"], dots["position"] = points, position
    if normal is not None:
        dots["normal"] = normal
    return dots


def _shape_dots(shape: Shape, start: int) -> np.ndarray:
    return _dots(shape.rows + start, shape.move, shape.turn)
