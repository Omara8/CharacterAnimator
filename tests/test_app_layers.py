import pytest

from characteranimator.app.layers import Layers
from characteranimator.app.videos import VideoLibrary


@pytest.fixture
def layers(tmp_path):
    video = VideoLibrary(tmp_path, lambda _folder: []).create("Talk")
    return Layers(video.folder, lambda _folder: [])


def test_layers_come_in_the_order_the_user_gave_them(layers):
    for name in ("Ada", "Ben", "Cleo"):
        layers.create(name, character=name)
    layers.put_in_order(["Cleo", "Ada"])
    assert layers.names() == ["Cleo", "Ada", "Ben"]


def test_two_layers_can_have_the_same_character(layers):
    first, second = layers.create("Ada", "Ada"), layers.create("Ada", "Ada")
    assert first.name != second.name
    assert second.details.character == "Ada"
