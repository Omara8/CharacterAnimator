"""Draws a 3D character straight into a window. The picture never leaves the graphics card."""

import moderngl

from characteranimator.figure.canvas import Canvas
from characteranimator.figure.character import Character
from characteranimator.figure.drawing import FINE_SHADOW, FigureDrawing, camera_view
from characteranimator.figure.gpu_things import Belongings
from characteranimator.figure.microphone import Microphone
from characteranimator.figure.performance_file import FrameState


class FigureView:
    """The context must be the current one for every call. It may be shared: nothing is expected of
    its settings, and `draw` leaves them changed.
    """

    def __init__(
        self,
        gpu: moderngl.Context,
        character: Character,
        width: int,
        height: int,
        *,
        shadow_size: int = FINE_SHADOW,
    ):
        """A smaller shadow takes less graphics memory and has slightly coarser edges."""
        self._own = Belongings()
        self._gpu, self._character = gpu, character
        self._aspect = width / height
        self._figure = self._own.keep(FigureDrawing(gpu, character, shadow_size))
        self._canvas = self._own.keep(Canvas(gpu, (width, height), "as_mixed.frag"))
        self._microphones: dict[int, Microphone] = {}  # by side, made when first drawn

    def draw(
        self,
        state: FrameState,
        target: moderngl.Framebuffer,
        ground: tuple[float, float, float, float],
        microphone: int = 0,
    ) -> None:
        """Fills `target`, right way up. Its colours are premultiplied: at a see-through edge they
        are already mixed with `ground`, which is (0, 0, 0, 0) for nothing behind the character.
        `microphone` is its side: 1 for the character's own left, -1 for its right, 0 for none.
        """
        self._figure.prepare(state)
        self._canvas.begin(ground)
        view = camera_view(state, self._aspect)
        self._figure.draw(state, view, front_face="ccw")
        if microphone:
            self._microphone_at(microphone).draw(state, view)
        self._canvas.finish(target)

    def _microphone_at(self, side: int) -> Microphone:
        if side not in self._microphones:
            made = Microphone(self._gpu, self._character, side)
            self._microphones[side] = self._own.keep(made)
        return self._microphones[side]

    def release(self) -> None:
        """Gives back all graphics memory, for changing character."""
        self._own.release()
