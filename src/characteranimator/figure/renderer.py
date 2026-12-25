"""Gives pictures of a 3D character as bytes, in front of any backdrop. Videos are made of these."""

import moderngl
import numpy as np

from characteranimator.figure.backdrop import Backdrop
from characteranimator.figure.canvas import Canvas
from characteranimator.figure.character import Character
from characteranimator.figure.drawing import FigureDrawing, camera_view
from characteranimator.figure.gpu_things import Belongings
from characteranimator.figure.microphone import Microphone
from characteranimator.figure.performance_file import FrameState

# Pictures are read back bottom row first, so everything is drawn upside down.
UPSIDE_DOWN = np.diag([1.0, -1.0, 1.0, 1.0])


class FigureRenderer:
    """`render` gives one frame as RGBA bytes, top row first, with plain (not mixed) colours."""

    def __init__(
        self,
        gpu: moderngl.Context,
        character: Character,
        width: int,
        height: int,
        *,
        backdrop: Backdrop,
        microphone: int = 0,
    ):
        """`microphone` is its side: 1 for the character's own left, -1 its right, 0 none."""
        self._own = Belongings()
        self._aspect = width / height
        self._ground = tuple(part / 255 for part in backdrop.colour)
        self._figure = self._own.keep(FigureDrawing(gpu, character))
        self._microphone = (
            self._own.keep(Microphone(gpu, character, microphone)) if microphone else None
        )
        self._canvas = self._own.keep(Canvas(gpu, (width, height), "straight_alpha.frag"))
        picture = self._own.keep(gpu.renderbuffer((width, height), 4))
        self._output = self._own.keep(gpu.framebuffer([picture]))

    def render(self, state: FrameState) -> bytes:
        view = UPSIDE_DOWN @ camera_view(state, self._aspect)
        self._figure.prepare(state)
        self._canvas.begin(self._ground)
        self._figure.draw(state, view, front_face="cw")
        if self._microphone:
            self._microphone.draw(state, view)
        self._canvas.finish(self._output)
        return self._output.read(components=4)

    def release(self) -> None:
        """Gives back all graphics memory. Its context must be the current one."""
        self._own.release()
