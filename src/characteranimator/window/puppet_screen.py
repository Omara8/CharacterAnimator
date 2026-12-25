"""Everything about 2D puppets in one place: make a new one, then put its joints right."""

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from characteranimator.app.characters import Character, CharacterLibrary
from characteranimator.app.puppet_maker import PuppetMaker
from characteranimator.config import OutputSettings
from characteranimator.window.background import Background
from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.puppet_rig import PuppetRig
from characteranimator.window.puppet_setup import PuppetSetup
from characteranimator.window.step_indicator import StepIndicator
from characteranimator.window.widgets import column

STEPS = ("Choose pictures", "Name the parts", "Set the joints")


class PuppetScreen(QWidget):
    finished = Signal(str)  # the character that was made or changed
    closed = Signal()  # left without changing anything

    def __init__(
        self,
        library: CharacterLibrary,
        output: Callable[[], OutputSettings],
        background: Background,
    ):
        """`output` gives the video size of now, which decides how sharp a puppet must be."""
        super().__init__()
        self._library = library
        self._character = ""
        self._is_new = False
        self._steps = StepIndicator(STEPS)  # only for a new puppet
        self._setup = PuppetSetup(PuppetMaker(library), background)
        self._setup.made.connect(self._show_new)
        self._setup.stepped.connect(self._steps.show_step)
        self._setup.cancelled.connect(self.closed.emit)
        self._rig = PuppetRig(output)
        self._rig.left.connect(self._leave)
        self._views = PageStack()
        self._views.addWidget(self._setup)
        self._views.addWidget(self._rig)
        layout = column(self._steps, gap=20)
        layout.addWidget(self._views, 1)
        self.setLayout(layout)

    def start_new(self) -> None:
        self._setup.start()
        self._steps.show()
        self._views.setCurrentWidget(self._setup)

    def open_character(self, character_id: str) -> None:
        """Raises AppError when the puppet is damaged."""
        self._open(self._library.get(character_id))
        self._is_new = False
        self._steps.hide()
        self._views.setCurrentWidget(self._rig)

    def close_puppet(self) -> None:
        """Give the graphics memory back, for when the app closes."""
        self._rig.close_puppet()

    def _show_new(self, character: Character) -> None:
        self._open(character)
        self._is_new = True
        self._steps.show_step(len(STEPS) - 1)
        self._views.show_page(self._rig)

    def _open(self, character: Character) -> None:
        self._rig.open_puppet(character.folder, character.name)
        self._character = character.id

    def _leave(self, was_saved: bool) -> None:
        if was_saved or self._is_new:
            self.finished.emit(self._character)
        else:
            self.closed.emit()
