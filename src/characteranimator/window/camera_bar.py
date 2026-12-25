"""Puts the camera on a place that has a name, and saves the present place under one."""

from collections.abc import Callable

from PySide6.QtCore import QPoint, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.camera_library import CameraLibrary
from characteranimator.app.errors import AppError
from characteranimator.config import READY_CAMERAS, CameraPlace
from characteranimator.window.icons import Drawing
from characteranimator.window.material import dialogs
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.menu import Menu
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.widgets import button, column, error_words, row, text

HERE = "In a script, [camera {name}] goes here."
NAMELESS = "Save this place to use it in a script."


class CameraBar(QWidget):
    picked = Signal(CameraPlace)

    def __init__(self, cameras: CameraLibrary):
        super().__init__()
        self._cameras = cameras
        self._place = CameraPlace()
        self._ready = Segmented({name: name.capitalize() for name in READY_CAMERAS})
        self._ready.setAccessibleName("Ready camera places")
        self._ready.picked.connect(lambda name: self.picked.emit(READY_CAMERAS[name]))
        self._saved = button("Yours", self._offer_saved, Look.TEXT, Drawing.DOWN)
        self._saved.setToolTip("The places you saved")
        save = button("Save this place", self._save, Look.TEXT, Drawing.PLUS)
        self._how_to = text("", "muted", wrap=True)
        layout = column(gap=8)
        layout.addLayout(row(self._ready, self._saved, save, None, gap=4))
        layout.addWidget(self._how_to)
        self.setLayout(layout)
        self._show_name()

    def show_place(self, place: CameraPlace) -> None:
        self._place = place
        self._show_name()

    def showEvent(self, event: QShowEvent) -> None:
        """Another screen may have saved or removed one."""
        super().showEvent(event)
        self._show_name()

    def _show_name(self) -> None:
        names = [name for name, place in self._cameras.all.items() if place == self._place]
        name = names[0] if names else None
        self._ready.choose(name if name in READY_CAMERAS else None)
        self._saved.setVisible(bool(self._cameras.saved))
        self._how_to.setText(HERE.format(name=name) if name else NAMELESS)

    def _offer_saved(self) -> None:
        menu = Menu(self)
        menu.aboutToHide.connect(menu.deleteLater)
        saved = self._cameras.saved
        for name, place in saved.items():
            drawing = Drawing.TICK if place == self._place else None
            menu.add(name, drawing, lambda place=place: self.picked.emit(place))
        menu.addSeparator()
        for name in saved:
            menu.add(f"Remove {name}", Drawing.TRASH, lambda name=name: self._remove(name), True)
        menu.popup(self._saved.mapToGlobal(QPoint(0, self._saved.height())))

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
