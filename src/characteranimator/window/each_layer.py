"""A step that is done for each layer: all layers at the left, the picked one beside them."""

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QStackedWidget, QWidget

from characteranimator.app.layered_summary import expected_seconds
from characteranimator.app.sound_shape import sound_seconds
from characteranimator.window.faces import Faces
from characteranimator.window.icons import Drawing
from characteranimator.window.layer_list import LayerList, LayerNote
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.empty_state import EmptyState
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.open_layers import OpenLayer, OpenLayers
from characteranimator.window.video_line import length_words
from characteranimator.window.widgets import button, column, row

LONG_S = 90  # from here on in minutes


def no_layers(go_to_layers: Callable[[], None]) -> ScrollArea:
    """What a step shows while there is nobody it could be done for."""
    add = button("Go to Layers", go_to_layers, Look.FILLED, Drawing.PERSON)
    words = "Add a layer for each character first."
    return ScrollArea(EmptyState(Drawing.PERSON, "Nobody is in this video yet", words, add))


class EachLayer(QWidget):
    layers_wanted = Signal()  # there are none yet

    def __init__(self, layers: OpenLayers, faces: Faces, beside: QWidget):
        super().__init__()
        self._layers = layers
        self._list = LayerList(faces)
        self._list.picked.connect(self.choose)
        self._nobody = no_layers(self.layers_wanted.emit)
        self._both = QWidget()
        both = row(gap=16)
        both.addWidget(self._list, 1)
        both.addWidget(beside, 3)
        self._both.setLayout(both)
        self._views = QStackedWidget()
        for view in (self._nobody, self._both):
            self._views.addWidget(view)
        self.setLayout(column(self._views))

    def open_video(self, _video: str) -> None:
        """The one that is open in `layers`."""
        self.choose(self._layers.chosen)

    def choose(self, layer: str) -> None:
        self._layers.choose(layer)
        found = next((each for each in self._layers.all() if each.id == layer), None)
        if found:
            self._show_layer(found)
        self._views.setCurrentWidget(self._both if found else self._nobody)
        self._show_list()

    def _show_list(self) -> None:
        self._list.show_layers(
            [(each.id, each.name, each.character, self._note(each)) for each in self._layers.all()]
        )
        self._list.choose(self._layers.chosen)

    def _show_layer(self, layer: OpenLayer) -> None:
        raise NotImplementedError

    def _note(self, layer: OpenLayer) -> LayerNote:
        """How much the layer says."""
        return words_note(self._layers, layer.id)


def words_note(layers: OpenLayers, layer: str) -> LayerNote:
    if recording := layers.recording(layer):
        return LayerNote(f"Recording · {_length(sound_seconds(recording))}", True)
    seconds = expected_seconds(layers.script(layer))
    if not seconds:
        return LayerNote("Nothing written yet", False)
    return LayerNote(f"about {_length(seconds)}", True)


def _length(seconds: float | None) -> str:
    if seconds is None or seconds >= LONG_S:
        return length_words(seconds)
    return f"{max(1, round(seconds))} s"
