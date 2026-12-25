"""Where the figure sits on the source canvas."""

from characteranimator.config import OutputSettings
from characteranimator.puppet.rig import CLOSED, Rig

# character_height (fraction of the frame) and bottom_margin for each kind of body.
FRAMING = {"full": (0.9, 0.05), "upper": (1.0, 0.0)}


def framing(rig: Rig, settings: OutputSettings) -> tuple[float, float]:
    """How tall the figure is drawn and the gap under it: the settings, else the body's default."""
    height, margin = FRAMING[rig.body]
    return (
        height if settings.character_height is None else settings.character_height,
        margin if settings.bottom_margin is None else settings.bottom_margin,
    )


def figure_box(rig: Rig, sizes: dict[str, tuple[int, int]]) -> tuple[float, float, float, float]:
    """Left, top, right, bottom of the figure at rest, on the source canvas.

    The rest figure is every fixed sprite, the base pose's closed head and its hands. The back
    layer (a cape, say) is left out so it does not decide the figure's size.
    """
    base = rig.poses["base"]
    names = [*rig.fixed, rig.expressions[base.expression].heads[CLOSED]]
    for hand, side in ((base.hand_L, "L"), (base.hand_R, "R")):
        if hand is not None:
            names.append(rig.hand_poses[hand][side])
    boxes = [
        (
            rig.sprites[n].x,
            rig.sprites[n].y,
            rig.sprites[n].x + sizes[n][0],
            rig.sprites[n].y + sizes[n][1],
        )
        for n in names
        if rig.sprites[n].node != rig.roles.get("back_layer")
    ]
    left, top, right, bottom = zip(*boxes, strict=True)
    return min(left), min(top), max(right), max(bottom)
