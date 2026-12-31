"""The most used looks of a character as one drop-down list: how much is seen, and from where."""

from PySide6.QtCore import Signal

from characteranimator.config import READY_CAMERAS, ViewSettings
from characteranimator.window.settings_parts import ValueList

BODIES = {"torso": "Waist up", "full": "Whole body"}
SIDES = {"center": "front", "left": "from its left", "right": "from its right"}
LOOKS = {
    f"{body} {camera}": f"{shown}, {side}"
    for body, shown in BODIES.items()
    for camera, side in SIDES.items()
}
OTHER = ""  # stands for a look that is not in the list
OWN_LOOK = "Your own look"
PUPPET_LOOK = "2D, always front"


class LookList(ValueList):
    """Every other look is made with the full set of choices, and only has a name here."""

    changed = Signal(dict)  # the new value of each setting, by dotted key

    def __init__(self):
        super().__init__({}, "Look")
        self.picked.connect(self._pick)

    def show_view(self, view: ViewSettings, is_puppet: bool) -> None:
        """A 2D puppet has no camera, so there is nothing to choose."""
        self.setEnabled(not is_puppet)
        if is_puppet:
            self.offer({OTHER: PUPPET_LOOK})
            return
        self.offer(LOOKS)
        self.choose(_look_of(view), OWN_LOOK)

    def _pick(self, look: str) -> None:
        if look != OTHER:
            body, camera = look.split()
            values = {"body": body, **READY_CAMERAS[camera].model_dump()}
            self.changed.emit({f"performance.{name}": value for name, value in values.items()})


def _look_of(view: ViewSettings) -> str:
    cameras = (name for name, place in READY_CAMERAS.items() if place == view.place)
    camera = next(cameras, None)
    return f"{view.body} {camera}" if camera else OTHER


def look_words(view: ViewSettings, is_puppet: bool) -> str:
    """The name of a look, for a list."""
    return PUPPET_LOOK if is_puppet else LOOKS.get(_look_of(view), OWN_LOOK)
