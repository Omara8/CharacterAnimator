"""The Material 3 colour roles, shapes and text sizes. Every colour is here."""

from enum import Enum, IntEnum

PRIMARY = "#b9c3ff"
ON_PRIMARY = "#202c61"
PRIMARY_CONTAINER = "#374379"
ON_PRIMARY_CONTAINER = "#dee0ff"
SECONDARY = "#c3c5dd"
SECONDARY_CONTAINER = "#424659"
ON_SECONDARY_CONTAINER = "#dfe1f9"
ERROR = "#ffb4ab"
ERROR_CONTAINER = "#93000a"
ON_ERROR_CONTAINER = "#ffdad6"
SUCCESS_CONTAINER = "#1d5128"
ON_SUCCESS_CONTAINER = "#b8f1ba"
WARNING_CONTAINER = "#5f4100"
ON_WARNING_CONTAINER = "#ffddb0"

SURFACE = "#121318"
SURFACE_CONTAINER_LOWEST = "#0d0e13"
SURFACE_CONTAINER_LOW = "#1b1b21"
SURFACE_CONTAINER = "#1f1f25"
SURFACE_CONTAINER_HIGH = "#29292f"
SURFACE_CONTAINER_HIGHEST = "#34343a"
ON_SURFACE = "#e3e1e9"
ON_SURFACE_VARIANT = "#c6c5d0"
OUTLINE = "#90909a"
OUTLINE_VARIANT = "#45464f"
INVERSE_SURFACE = "#e3e1e9"
INVERSE_ON_SURFACE = "#303036"
INVERSE_PRIMARY = "#4f5b92"

GREEN_SCREEN = "#00ff00"  # behind a character, for other programs to take out

# The app's own sign.
LOGO_TILE = "#5b6cd0"
LOGO_TILE_SHADE = "#20285a"
LOGO_GLOW = "#aab6ff"
LOGO_PERSON = "#0d1130"
LOGO_PERSON_EDGE = "#c6d0ff"
LOGO_MASK = "#ffffff"
LOGO_MASK_SHADE = "#c3ccff"
LOGO_MASK_SIDE = "#8595ee"
LOGO_VOICE = "#ffffff"

FONT = "Segoe UI"
CODE_FONT = "Consolas"

# How much of its own colour a control lays over itself.
HOVER = 0.08
FOCUS = 0.10
PRESSED = 0.10
DISABLED_CONTENT = 0.38
DISABLED_CONTAINER = 0.12


class Corner(IntEnum):
    """Corner sizes, in pixels. A pill is half of its own height instead."""

    SMALL = 8
    MEDIUM = 12
    LARGE = 16
    EXTRA_LARGE = 28


class Type(Enum):
    """The text sizes: (pixels, weight)."""

    DISPLAY = (36, 400)
    HEADLINE = (28, 400)
    TITLE_LARGE = (22, 400)
    TITLE_MEDIUM = (16, 600)
    BODY_LARGE = (16, 400)
    BODY = (14, 400)
    BODY_SMALL = (12, 400)
    LABEL = (14, 600)
    LABEL_SMALL = (12, 600)

    @property
    def pixels(self) -> int:
        return self.value[0]

    @property
    def weight(self) -> int:
        return self.value[1]
