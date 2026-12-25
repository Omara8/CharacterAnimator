"""What is behind the character: nothing, or one plain colour that other programs take out."""

from enum import StrEnum

Colour = tuple[int, int, int, int]  # red, green, blue and alpha, 0 to 255


class Backdrop(StrEnum):
    TRANSPARENT = "transparent"
    GREEN = "green"
    BLUE = "blue"

    @property
    def colour(self) -> Colour:
        return COLOURS[self]

    @property
    def for_ffmpeg(self) -> str:
        """Its colour without the alpha, as 0xrrggbb."""
        return "0x" + bytes(self.colour[:3]).hex()


COLOURS: dict[Backdrop, Colour] = {
    Backdrop.TRANSPARENT: (0, 0, 0, 0),
    Backdrop.GREEN: (0, 255, 0, 255),
    Backdrop.BLUE: (0, 0, 255, 255),
}
