"""Draws a 2D puppet again and again while its joints or its pose change."""

from pathlib import Path

import numpy as np
from PIL import Image

from characteranimator.config import OutputSettings
from characteranimator.core.graphics import open_graphics
from characteranimator.puppet.curves import rest_curves
from characteranimator.puppet.geometry import figure_box
from characteranimator.puppet.renderer import PuppetRenderer
from characteranimator.puppet.rig import Rig

HEIGHT = 1000
MARGIN = 90  # room for arms that reach outside the canvas


class PuppetDrawing:
    """Must be made, used and released on one and the same thread."""

    def __init__(self, folder: Path, rig: Rig):
        self._scale = (HEIGHT - 2 * MARGIN) / rig.canvas.height
        width = 2 * round((rig.canvas.width * self._scale + 2 * MARGIN) / 2)
        self.size = (width, HEIGHT)
        self._gpu = open_graphics()
        try:
            self._renderer = PuppetRenderer(self._gpu, folder, rig, self._whole_canvas(folder, rig))
        except Exception:
            self._gpu.release()
            raise

    def draw(self, rig: Rig, pose: str, movements: dict[str, float]) -> Image.Image:
        """`rig` may have other joints than at first, but the same pictures."""
        self._renderer.rig = rig
        state = rest_curves(rig, pose, 1, 1, np.zeros(1)).state(0)
        state.params = movements
        return Image.frombytes("RGBA", self.size, self._renderer.render(state))

    def to_picture(self, place: tuple[float, float]) -> tuple[float, float]:
        """From the puppet's canvas to a pixel of the drawing."""
        return place[0] * self._scale + MARGIN, place[1] * self._scale + MARGIN

    def to_canvas(self, pixel: tuple[float, float]) -> tuple[float, float]:
        return (pixel[0] - MARGIN) / self._scale, (pixel[1] - MARGIN) / self._scale

    def release(self) -> None:
        self._renderer.release()
        self._gpu.release()

    def _whole_canvas(self, folder: Path, rig: Rig) -> OutputSettings:
        """The renderer frames the figure. These settings make that frame the whole canvas."""
        sizes = {}
        for name, sprite in rig.sprites.items():
            with Image.open(folder / sprite.image) as picture:
                sizes[name] = picture.size
        left, top, right, bottom = figure_box(rig, sizes)
        width, height = self.size
        return OutputSettings(
            width=width,
            height=height,
            character_height=(bottom - top) * self._scale / height,
            bottom_margin=1 - (bottom * self._scale + MARGIN) / height,
            anchor_x=((left + right) / 2 * self._scale + MARGIN) / width,
        )
