"""Where a camera stands and how much of the body it shows. Videos and live share this."""

from dataclasses import dataclass

import numpy as np

from characteranimator.performance.plan import Shot

LENS = 24.0
# What a picture shows of the body the shots were designed on: from this height to that one, metres.
WHOLE_BODY = (-0.13, 2.07)
FROM_KNEES = (0.62, 1.95)
FROM_CHEST = (1.03, 1.90)  # hands hanging down stay out of the picture
FROM_SHOULDERS = (1.34, 1.90)
NEAR = (1.16, 1.90)
PUSH_IN = 0.95  # how near the slow move of a shot ends, as a share of where it began


@dataclass(frozen=True)
class Standpoint:
    """Angles in radians. `angle` goes round to the character's own left, `height` looks down."""

    is_whole_body: bool
    angle: float = 0.0
    height: float = 0.0
    zoom: float = 1.0

    @property
    def usual_part(self) -> tuple[float, float]:
        return WHOLE_BODY if self.is_whole_body else FROM_CHEST

    def shot(
        self,
        time: float = 0.0,
        *,
        part: tuple[float, float] | None = None,
        moves_in: bool = False,
        follows: bool = False,
        sway: float = 0.0,
    ) -> Shot:
        """`part` takes the place of the usual one."""
        bottom, top = self._zoomed(part or self.usual_part)
        middle, half = (bottom + top) / 2, (top - bottom) / 2
        distance = half / np.tan(np.radians(LENS) / 2)
        way = direction(self.angle, self.height)
        target = (0.0, round(middle, 3), 0.0)

        def eye(share: float) -> tuple[float, float, float]:
            x, y, z = (way * distance * share + [0, middle, 0]).tolist()
            return round(x, 3), round(y, 3), round(z, 3)

        end = eye(PUSH_IN if moves_in else 1.0)
        return Shot(time, eye(1.0), end, target, target, LENS, LENS, follows, sway)

    def _zoomed(self, part: tuple[float, float]) -> tuple[float, float]:
        """The head stays in the picture, and a whole body stays in the middle of a wider one."""
        bottom, top = part
        height = (top - bottom) / self.zoom
        if part == WHOLE_BODY and self.zoom < 1:
            middle = (bottom + top) / 2
            return middle - height / 2, middle + height / 2
        return top - height, top


def direction(angle: float, height: float) -> np.ndarray:
    """From the character towards the camera, one metre long."""
    level = np.cos(height)
    return np.array([np.sin(angle) * level, np.sin(height), np.cos(angle) * level])
