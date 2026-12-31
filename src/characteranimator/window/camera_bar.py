"""The places a camera can be put on with one press, and the present place saved as one more."""

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.camera_library import CameraLibrary
from characteranimator.app.errors import AppError
from characteranimator.config import READY_CAMERAS, CameraPlace
from characteranimator.window.icons import Drawing
from characteranimator.window.material import dialogs
from characteranimator.window.material.choice_chips import Chip, ChoiceChips
from characteranimator.window.widgets import column, error_words, text

HERE = "In a script, [camera {name}] goes here."
NAMELESS = "Save this place to use it in a script."


class CameraBar(QWidget):
    picked = Signal(CameraPlace)

    def __init__(self, cameras: CameraLibrary, has_script: bool = True):
        super().__init__()
        self._cameras = cameras
        self._place = CameraPlace()
        self._save_chip = Chip("Save this place", Drawing.PLUS)
        self._save_chip.clicked.connect(self._save)
        self._places = ChoiceChips(self._save_chip)
        self._places.setAccessibleName("Camera places")
        self._places.picked.connect(self._pick)
        self._places.remove_wanted.connect(self._remove)
        self._how_to = text("", "muted", wrap=True)
        self.setLayout(column(self._places, self._how_to, gap=8))
        self._how_to.setVisible(has_script)
        self._show_name()

    def show_place(self, place: CameraPlace) -> None:
        self._place = place
        self._show_name()

    def showEvent(self, event: QShowEvent) -> None:
        """Another screen may have saved or removed one."""
        super().showEvent(event)
        self._show_name()

    def _show_name(self) -> None:
        self._places.offer(_words(READY_CAMERAS), _words(self._cameras.saved))
        names = [name for name, place in self._cameras.all.items() if place == self._place]
        name = names[0] if names else None
        self._places.choose(name)
        self._save_chip.setEnabled(name is None)
        self._how_to.setText(HERE.format(name=name) if name else NAMELESS)

    def _pick(self, name: str) -> None:
        self.picked.emit(self._cameras.all[name])
        self._show_name()

    def _save(self) -> None:
        name = dialogs.ask_text(self, "Save this camera place", "Name", "Save")
        if name and (name.lower() not in self._cameras.saved or self._may_replace(name)):
            self._try(lambda: self._cameras.save(name, self._place))

    def _may_replace(self, name: str) -> bool:
        words = "Scripts that use this name will go to the new place."
        return dialogs.ask(self, f"Replace {name}?", words, "Replace")

    def _remove(self, name: str) -> None:
        words = "Scripts that use this name will stay where they are instead."
        if dialogs.ask(self, f"Remove {name}?", words, "Remove", danger=True):
            self._try(lambda: self._cameras.remove(name))

    def _try(self, change: Callable[[], object]) -> None:
        try:
            change()
        except AppError as error:
            dialogs.tell(self, "That did not work", error_words(error))
        self._show_name()


def _words(places: dict[str, CameraPlace]) -> dict[str, str]:
    return {name: name.capitalize() for name in places}
