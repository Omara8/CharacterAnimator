"""Where the character's picture goes in the video: all of it, or a box in one corner."""

from dataclasses import dataclass
from functools import cached_property
from typing import Protocol

import numpy as np

from characteranimator.config import PerformanceSettings
from characteranimator.figure.backdrop import Backdrop, Colour

PICTURE_SHAPE = 16 / 9  # wide enough for both hands to reach out
BODY_ROOM = 0.5  # from the edge of the video to the middle of the body, in picture heights
FADE = 0.18  # the share of the picture that fades out where the body is cut off


class Placement(Protocol):
    @property
    def picture_size(self) -> tuple[int, int]:
        """How large the character has to be drawn."""

    def place(self, picture: bytes) -> bytes:
        """The whole video frame with the drawn picture in it."""


@dataclass(frozen=True)
class WholeFrame:
    picture_size: tuple[int, int]

    def place(self, picture: bytes) -> bytes:
        return picture


@dataclass(frozen=True)
class CornerBox:
    """The rest of the frame is plain `ground`. Hands that reach past the edge are cut by it."""

    frame_size: tuple[int, int]
    at_top: bool
    at_left: bool
    share: float  # of the video's height
    fades_below: bool  # soft instead of a straight cut through a body that hangs in the air
    ground: Colour = (0, 0, 0, 0)

    @cached_property
    def picture_size(self) -> tuple[int, int]:
        height = self.frame_size[1] * self.share
        return _even(height * PICTURE_SHAPE), _even(height)

    def place(self, picture: bytes) -> bytes:
        (width, height), (frame_width, frame_height) = self.picture_size, self.frame_size
        drawn = np.frombuffer(picture, np.uint8).reshape(height, width, 4)
        from_edge = round(height * BODY_ROOM)
        middle = from_edge if self.at_left else frame_width - from_edge
        left, top = middle - width // 2, 0 if self.at_top else frame_height - height
        first, last = max(left, 0), min(left + width, frame_width)
        frame = np.full((frame_height, frame_width, 4), self.ground, np.uint8)
        frame[top : top + height, first:last] = drawn[:, first - left : last - left]
        if self.fades_below:
            self._fade_out(frame[top : top + height, first:last])
        return frame.tobytes()

    def _fade_out(self, box: np.ndarray) -> None:
        """Into the plain colour, or into nothing."""
        if self.ground[3] == 0:
            box[..., 3] = box[..., 3] * self._fade
            return
        ground = np.array(self.ground[:3])
        rows = slice(-round(len(box) * FADE) - 1, None)  # the others stay as they are
        box[rows, :, :3] = np.rint(
            ground + (box[rows, :, :3] - ground.astype(float)) * self._fade[rows, :, None]
        )

    @cached_property
    def _fade(self) -> np.ndarray:
        height = self.picture_size[1]
        up_from_the_cut = np.arange(height, 0, -1)[:, None] / (height * FADE)
        return np.clip(up_from_the_cut, 0, 1)


def placement_for(settings: PerformanceSettings, width: int, height: int) -> Placement:
    if not settings.in_corner:
        return WholeFrame((width, height))
    at_top = settings.corner.startswith("top")
    return CornerBox(
        frame_size=(width, height),
        at_top=at_top,
        at_left=settings.corner.endswith("left"),
        share=settings.corner_size,
        fades_below=at_top and settings.body == "torso",
        ground=Backdrop(settings.background).colour,
    )


def _even(length: float) -> int:
    return round(length / 2) * 2
