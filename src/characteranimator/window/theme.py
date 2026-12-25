"""What applies to the whole window: the tones, the text sizes and the ground colour."""

from enum import Enum, auto

from characteranimator.window.material import scheme
from characteranimator.window.material.scheme import CODE_FONT, FONT, Corner, Type


class Tone(Enum):
    """What a coloured label means."""

    GOOD = auto()
    BAD = auto()
    WARNING = auto()
    ACTIVE = auto()
    QUIET = auto()


LABELS = {
    "huge": (Type.HEADLINE, scheme.ON_SURFACE),
    "title": (Type.TITLE_LARGE, scheme.ON_SURFACE),
    "heading": (Type.TITLE_MEDIUM, scheme.ON_SURFACE),
    "name": (Type.LABEL, scheme.ON_SURFACE),
    "section": (Type.LABEL_SMALL, scheme.ON_SURFACE_VARIANT),
    "muted": (Type.BODY, scheme.ON_SURFACE_VARIANT),
    "faint": (Type.BODY_SMALL, scheme.ON_SURFACE_VARIANT),
    "path": (Type.BODY_SMALL, scheme.ON_SURFACE_VARIANT),
}


def _label_rules() -> str:
    return "\n".join(
        f'QLabel[role="{role}"] {{ font-size: {size.pixels}px; font-weight: {size.weight}; '
        f"color: {colour}; }}"
        for role, (size, colour) in LABELS.items()
    )


STYLE_SHEET = f"""
* {{
    font-family: "{FONT}"; font-size: {Type.BODY.pixels}px; color: {scheme.ON_SURFACE};
    outline: 0;
}}
QMainWindow, QDialog, QWidget[role="page"] {{ background: {scheme.SURFACE}; }}
QLabel {{ background: transparent; }}
{_label_rules()}
QLabel[role="path"] {{ font-family: {CODE_FONT}; }}
QToolTip {{
    background: {scheme.INVERSE_SURFACE}; color: {scheme.INVERSE_ON_SURFACE};
    border: 0; border-radius: {Corner.SMALL}px; padding: 4px 8px;
}}
"""
