"""A picture with smooth edges: drawn with several samples per pixel, then brought down to one."""

import moderngl
import numpy as np

from characteranimator.core.graphics import samples
from characteranimator.figure.gpu_things import Belongings, shader

SAMPLES = 8
FULL_SCREEN = np.array([-1, -1, 1, -1, -1, 1, 1, 1], "f4")


class Canvas:
    """`begin`, draw, then `finish`, which paints the result over a whole target."""

    def __init__(self, gpu: moderngl.Context, size: tuple[int, int], finisher: str):
        """`finisher` is the shader file that says how the colours leave."""
        self._gpu, self._own = gpu, Belongings()
        keep = self._own.keep
        fineness = samples(gpu, SAMPLES)
        colour = keep(gpu.renderbuffer(size, 4, samples=fineness))
        depth = keep(gpu.depth_renderbuffer(size, samples=fineness))
        self._drawn = keep(gpu.framebuffer([colour], depth))
        self._picture = keep(gpu.texture(size, 4))
        self._smooth = keep(gpu.framebuffer([self._picture]))
        program = keep(gpu.program(shader("screen.vert"), shader(finisher)))
        corners = keep(gpu.buffer(FULL_SCREEN))
        self._quad = keep(gpu.vertex_array(program, [(corners, "2f", "corner")]))

    def begin(self, ground: tuple[float, float, float, float]) -> None:
        self._drawn.use()
        self._drawn.clear(*ground)

    def finish(self, target: moderngl.Framebuffer) -> None:
        self._gpu.copy_framebuffer(self._smooth, self._drawn)
        target.use()
        self._gpu.enable_only(moderngl.NOTHING)
        self._picture.use(0)
        self._quad.render(moderngl.TRIANGLE_STRIP)

    def release(self) -> None:
        self._own.release()
