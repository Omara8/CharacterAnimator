"""The list of microphones to choose from. It follows what is plugged in, and opens none."""

from PySide6.QtCore import Signal
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtWidgets import QWidget

from characteranimator.window.material.dropdown import Dropdown

WINDOWS_CHOICE = "The one Windows uses"


class MicrophoneList(Dropdown):
    chosen = Signal(object)  # the name, or None for the one Windows uses

    def __init__(self, name: str | None, parent: QWidget | None = None):
        super().__init__("Microphone", parent)
        self._name = name
        self._devices = QMediaDevices(self)
        self._devices.audioInputsChanged.connect(self._list)
        self.activated.connect(self._choose)
        self._list()

    @property
    def name(self) -> str | None:
        return self._name

    def show_name(self, name: str | None) -> None:
        """Show one as chosen, without telling anyone."""
        if name != self._name:
            self._name = name
            self._list()

    def _list(self) -> None:
        self.clear()
        self.addItem(WINDOWS_CHOICE, None)
        names = [microphone.description() for microphone in QMediaDevices.audioInputs()]
        for name in names:
            self.addItem(name, name)
        if self._name is not None and self._name not in names:
            self.addItem(f"{self._name} (not connected)", self._name)
        self.setCurrentIndex(self.findData(self._name) if self._name else 0)

    def _choose(self) -> None:
        self._name = self.currentData()
        self.chosen.emit(self._name)
