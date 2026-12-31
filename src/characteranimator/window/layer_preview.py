"""A quick preview of each layer."""

from characteranimator.app.job_events import JobRequest
from characteranimator.window.each_layer import EachLayer
from characteranimator.window.faces import Faces
from characteranimator.window.open_layers import OpenLayer, OpenLayers
from characteranimator.window.preview_tab import Filmed, PreviewTab


class LayerPreview(EachLayer):
    def __init__(self, layers: OpenLayers, preview: PreviewTab, faces: Faces):
        self._preview = preview
        super().__init__(layers, faces, preview)

    def _show_layer(self, layer: OpenLayer) -> None:
        request = JobRequest(self._layers.video, preview=True, layer=layer.id)
        self._preview.open(Filmed(self._layers.library, self._layers.choices, layer.id, request))
