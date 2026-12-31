"""How the live character is shown: the usual choices in one line, and all of them on request."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget

from characteranimator.app.camera_library import CameraLibrary
from characteranimator.config import LiveViewSettings
from characteranimator.window.card_grid import CardGrid
from characteranimator.window.folding import Fold
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.settings_parts import ValueList
from characteranimator.window.view_choices import LIVE_BODIES, LIVE_MOVES, ViewChoices
from characteranimator.window.widgets import button, column

CLEAR = "clear"
GROUNDS = {CLEAR: "None", "green": "Green screen", "blue": "Blue screen"}
# For each setting its label, and the words of its values.
QUICK = {
    "body": ("Shows", {name: body.words for name, body in LIVE_BODIES.items()}),
    "camera_moves": ("Camera movement", {name: move.words for name, move in LIVE_MOVES.items()}),
}
NARROWEST, GAP = 150, 12
MORE, FEWER = "All camera choices", "Fewer choices"


class LiveLooks(QWidget):
    changed = Signal(dict)  # the new value of each `live_view:` setting, by its own name
    ground_wanted = Signal(str)

    def __init__(self, cameras: CameraLibrary):
        super().__init__()
        self._view = LiveViewSettings()
        self._quick = {name: ValueList(words, label) for name, (label, words) in QUICK.items()}
        for name, choice in self._quick.items():
            choice.picked.connect(lambda value, name=name: self._change({name: value}))
        self._grounds = ValueList(GROUNDS, "Background")
        self._grounds.picked.connect(self.ground_wanted.emit)
        self._everything = ViewChoices(cameras, is_live=True)
        self._everything.changed.connect(self._change)
        self._fold = Fold(self._everything, GAP)
        self._more = button(MORE, self._turn_over, Look.TEXT, Drawing.SLIDERS)
        self._line = CardGrid(NARROWEST, GAP)
        layout = column(gap=4)
        layout.addLayout(self._line)
        layout.addWidget(self._fold)
        layout.addWidget(self._more, 0, Qt.AlignmentFlag.AlignLeft)
        self.setLayout(layout)
        self._shows_all = False
        self._arrange()

    @property
    def view(self) -> LiveViewSettings:
        return self._view

    @property
    def ground(self) -> str:
        return self._grounds.currentData()

    @property
    def is_moving(self) -> bool:
        """A slider is held, or its last value was not told yet."""
        return self._everything.is_moving

    def show_view(self, view: LiveViewSettings) -> None:
        """Shows the choices without telling anyone."""
        self._view = view
        self._everything.show_view(view)
        for name, choice in self._quick.items():
            choice.setCurrentIndex(choice.findData(getattr(view, name)))

    def show_ground(self, ground: str) -> None:
        self._grounds.setCurrentIndex(self._grounds.findData(ground))

    def _change(self, changes: dict[str, object]) -> None:
        view = self._view.model_copy(update=changes)
        if self.is_moving:
            self._view = view
        else:
            self.show_view(view)
        self.changed.emit(changes)

    def _turn_over(self) -> None:
        self._shows_all = not self._shows_all
        self._arrange()

    def _arrange(self) -> None:
        """The choices in the line leave it while the full ones, which hold them too, are open."""
        quick = list(self._quick.values())
        self._line.set_cards([self._grounds] if self._shows_all else [*quick, self._grounds])
        for choice in quick:
            choice.setVisible(not self._shows_all)
        self._fold.set_open(self._shows_all)
        self._more.setText(FEWER if self._shows_all else MORE)
