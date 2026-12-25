"""How a mood carries the body: a little lean, head and shoulders, under all the moves.

A mood that is not here changes the face only.
"""

from collections.abc import Sequence
from dataclasses import dataclass, fields

import numpy as np

from characteranimator.figure.maths import ease
from characteranimator.performance.plan import Mood

BEARING_S = 0.3  # slower than the face, as a body has more weight


@dataclass(frozen=True)
class Bearing:
    """Angles in radians. A `shrug` of 1 is a full one; below 0 the shoulders sag."""

    forward: float = 0.0
    side: float = 0.0
    shrug: float = 0.0
    head_nod: float = 0.0  # above 0 the chin goes down
    head_turn: float = 0.0
    head_tilt: float = 0.0


UPRIGHT = Bearing()
BEARINGS = {
    "excited": Bearing(forward=0.04, shrug=0.15, head_nod=-0.05),
    "laugh": Bearing(forward=-0.04, shrug=0.3, head_nod=-0.10, head_tilt=0.04),
    "cunning": Bearing(forward=0.04, head_nod=0.09, head_turn=0.07, head_tilt=-0.04),
    "shocked": Bearing(forward=-0.05, shrug=0.35, head_nod=-0.04),
    "cringe": Bearing(forward=-0.04, shrug=0.45, head_nod=0.03, head_turn=0.10, head_tilt=0.07),
    "disappointed": Bearing(forward=0.02, shrug=-0.2, head_nod=0.08, head_tilt=0.05),
    "proud": Bearing(forward=-0.04, shrug=-0.1, head_nod=-0.08),
    "hopeful": Bearing(forward=0.03, head_nod=-0.05, head_tilt=0.05),
    "playful": Bearing(side=0.03, shrug=0.15, head_tilt=-0.12),
    "tender": Bearing(forward=0.03, head_nod=0.03, head_tilt=0.10),
    "serious": Bearing(forward=0.03, shrug=-0.1, head_nod=0.04),
    "confused": Bearing(forward=0.02, shrug=0.1, head_turn=0.04, head_tilt=-0.12),
    "skeptical": Bearing(forward=-0.05, head_nod=-0.03, head_turn=-0.10, head_tilt=0.04),
    "suspicious": Bearing(forward=0.04, head_nod=0.05, head_turn=0.12),
    "worried": Bearing(forward=0.02, shrug=0.25, head_nod=0.03, head_tilt=-0.04),
    "embarrassed": Bearing(shrug=0.3, head_nod=0.10, head_turn=-0.08, head_tilt=0.05),
    "bored": Bearing(side=0.03, shrug=-0.2, head_nod=0.02, head_tilt=0.11),
    "tired": Bearing(forward=0.05, shrug=-0.25, head_nod=0.11, head_tilt=-0.03),
    "disgusted": Bearing(forward=-0.05, shrug=0.15, head_nod=-0.04, head_turn=-0.10),
}


def bearing_curves(moods: Sequence[Mood], time: np.ndarray, fps: int) -> dict[str, np.ndarray]:
    """What the moods add to each body channel, easing from one mood to the next."""
    which = np.searchsorted([mood.time for mood in moods], time, "right")
    bearings = [UPRIGHT, *(BEARINGS.get(mood.name, UPRIGHT) for mood in moods)]
    return {
        channel.name: ease(
            np.array([getattr(bearing, channel.name) for bearing in bearings])[which],
            BEARING_S,
            fps,
        )
        for channel in fields(Bearing)
    }
