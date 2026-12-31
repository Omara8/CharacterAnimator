"""The look of each layer, and whether its video file has the sound in it."""

from PySide6.QtWidgets import QWidget

from characteranimator.app.layered_videos import SOUND_INSIDE
from characteranimator.window.each_layer import EachLayer
from characteranimator.window.faces import Faces
from characteranimator.window.folding import Fold
from characteranimator.window.layer_list import LayerNote
from characteranimator.window.look_list import look_words
from characteranimator.window.material.checkbox import Checkbox
from characteranimator.window.open_layers import OpenLayer, OpenLayers
from characteranimator.window.style_tab import StyleTab
from characteranimator.window.widgets import column


class LayerLook(EachLayer):
    def __init__(self, layers: OpenLayers, style: StyleTab, faces: Faces):
        self._style = style
        self._sound = Checkbox("Put the sound inside the video file")
        self._sound_fold = Fold(self._sound, gap=8)
        beside = QWidget()
        layout = column(gap=0)
        layout.addWidget(style, 1)
        layout.addWidget(self._sound_fold)
        beside.setLayout(layout)
        super().__init__(layers, faces, beside)
        self._sound.clicked.connect(self._keep_sound)
        style.changed.connect(self._show_changes)

    def _show_layer(self, layer: OpenLayer) -> None:
        self._style.take_from(self._layers.choices)
        self._style.open_video(layer.id)
        self._show_sound()

    def _show_changes(self) -> None:
        self._show_sound()
        self._show_list()

    def _show_sound(self) -> None:
        """A video with a background always has its sound inside."""
        layer = next(each for each in self._layers.all() if each.id == self._layers.chosen)
        settings = self._layers.choices.settings(layer.id)
        self._sound.setChecked(settings.sound.inside)
        self._sound_fold.set_open(layer.is_puppet or settings.performance.is_transparent)

    def _keep_sound(self, is_inside: bool) -> None:
        self._layers.choices.change(self._layers.chosen, SOUND_INSIDE, is_inside)

    def _note(self, layer: OpenLayer) -> LayerNote:
        view = self._layers.choices.settings(layer.id).performance
        return LayerNote(look_words(view, layer.is_puppet), True)
