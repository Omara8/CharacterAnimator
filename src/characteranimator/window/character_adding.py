"""The two ways to add a character: a 3D file, or pictures for a 2D puppet."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtWidgets import QLabel, QWidget

from characteranimator.window.file_drop import FileDrop
from characteranimator.window.file_picking import choose_file
from characteranimator.window.icons import Drawing, picture
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.dialogs import Dialog
from characteranimator.window.material.list_item import ListItem
from characteranimator.window.widgets import button

MODEL_SUFFIX = ".glb"
SHEET_WIDTH = 520
DROP_HEIGHT = 200
SIGN = 24


def choose_character(parent: QWidget) -> Path | None:
    return choose_file(parent, "Choose a 3D character", f"3D characters (*{MODEL_SUFFIX})")


def model_drop(browse: Callable[[], object]) -> FileDrop:
    """Asks for the file of a 3D character."""
    return FileDrop(
        (MODEL_SUFFIX,),
        "Drop a .glb file here to add a 3D character",
        "One file that holds the character, its skeleton and its pictures.",
        button("Browse…", browse, Look.FILLED),
    )


class AddCharacterDialog(Dialog):
    """After it has closed, `go_on` does what was chosen."""

    def __init__(
        self,
        parent: QWidget,
        check_file: Callable[[Path], object],
        browse: Callable[[], object],
        make_puppet: Callable[[], object],
    ):
        super().__init__("Add a character", parent)
        self.set_sheet_width(SHEET_WIDTH)
        self._chosen: Callable[[], object] | None = None
        drop = model_drop(lambda: self._choose(browse))
        drop.setMinimumHeight(DROP_HEIGHT)
        drop.dropped.connect(lambda file: self._choose(lambda: check_file(file)))
        sign = QLabel()
        sign.setPixmap(picture(Drawing.PALETTE, scheme.ON_SURFACE_VARIANT, SIGN, 1.8))
        self.puppet = ListItem(
            "Make a 2D puppet",
            "From pictures of the body, the head and the arms.",
            leading=sign,
            clickable=True,
        )
        self.puppet.pressed.connect(lambda: self._choose(make_puppet))
        self.content.addWidget(drop)
        self.content.addWidget(self.puppet)
        self.add_action(button("Cancel", self.reject, Look.TEXT))

    def go_on(self) -> None:
        if self._chosen:
            self._chosen()

    def _choose(self, action: Callable[[], object]) -> None:
        self._chosen = action
        self.accept()
