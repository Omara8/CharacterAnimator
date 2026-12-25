"""Hands the finished pictures to other programs on this PC through Spout. There is no window."""

import moderngl
from PIL import Image

from characteranimator.app.errors import AppError
from characteranimator.core.graphics import open_graphics
from characteranimator.service.client import SENDER
from characteranimator.service.support import LIVE_IS_SUPPORTED, not_supported

if LIVE_IS_SUPPORTED:
    from SpoutGL import SpoutSender

WIDTH, HEIGHT = 1920, 1080
HALF = 1  # the level of a texture that is half as wide and high
TEXTURE_2D = 0x0DE1  # what OpenGL calls a flat picture


class Broadcast:
    """Draw on `canvas`, then `send`. The pictures stay on the graphics card."""

    def __init__(self):
        """Raises AppError when the graphics card cannot draw, or the system has no Spout."""
        if not LIVE_IS_SUPPORTED:
            raise not_supported()
        try:
            self.gpu = open_graphics()
        except Exception as error:  # moderngl has no kind of its own for this
            raise AppError(
                "The graphics card cannot draw the character", "Update the graphics driver"
            ) from error
        self._picture = self.gpu.texture((WIDTH, HEIGHT), 4)
        self.canvas = self.gpu.framebuffer([self._picture])
        self._sender = SpoutSender()
        self._sender.setSenderName(SENDER)

    def send(self) -> None:
        # OpenGL keeps the lowest line first, the programs that receive it the highest.
        if not self._sender.sendTexture(self._picture.glo, TEXTURE_2D, WIDTH, HEIGHT, True, 0):
            raise AppError("The graphics card cannot share the picture", "Update its driver")

    def small_picture(self) -> Image.Image:
        """The canvas as it is now, half as wide and high, with premultiplied colours."""
        self._picture.build_mipmaps(max_level=HALF)
        self._picture.filter = moderngl.LINEAR, moderngl.LINEAR
        pixels = self._picture.read(level=HALF)
        size = WIDTH // 2, HEIGHT // 2
        return Image.frombytes("RGBa", size, pixels, "raw", "RGBa", 0, -1)  # lowest line first

    def stop(self) -> None:
        """Other programs no longer find it, until the next `send`."""
        self._sender.releaseSender()
        self._sender.setSenderName(SENDER)  # letting go also forgets the name
