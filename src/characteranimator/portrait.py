"""A small see-through picture of a character, for lists. Works for both kinds."""

from collections.abc import Callable
from pathlib import Path

import moderngl
import numpy as np
from PIL import Image

from characteranimator.character_kind import MODEL_FILE, CharacterKind, kind_of
from characteranimator.config import OutputSettings
from characteranimator.core.graphics import open_graphics
from characteranimator.figure.backdrop import Backdrop
from characteranimator.figure.character import load_character
from characteranimator.figure.performance_file import FrameState
from characteranimator.figure.renderer import FigureRenderer
from characteranimator.puppet.curves import rest_curves
from characteranimator.puppet.renderer import PuppetRenderer
from characteranimator.puppet.rig import load_rig

SIZE = 480
# Head and shoulders of a character of the app's standard height.
EYE, TARGET, LENS = (0.35, 1.58, 2.3), (0.0, 1.56, 0.0), 17.0


def model_portrait(gpu: moderngl.Context, model: Path) -> Image.Image:
    character = load_character(model)
    at_rest = FrameState(
        bones=np.tile(np.eye(3, 4, dtype="f4"), (len(character.skeleton), 1, 1)),
        shapes={},
        eye=np.array(EYE),
        target=np.array(TARGET),
        lens=LENS,
        root=np.zeros(3),
        feet=np.zeros((2, 3)),
    )
    renderer = FigureRenderer(gpu, character, SIZE, SIZE, backdrop=Backdrop.TRANSPARENT)
    return _image(renderer.render(at_rest))


def puppet_portrait(gpu: moderngl.Context, folder: Path) -> Image.Image:
    rig = load_rig(folder)
    renderer = PuppetRenderer(gpu, folder, rig, OutputSettings(width=SIZE, height=SIZE))
    return _image(renderer.render(rest_curves(rig, "base", 1, 1, np.zeros(1)).state(0)))


def draw_portrait(source: Path) -> Image.Image:
    """`source` is a .glb file or a character's folder."""
    draw, path = _drawing_of(source)
    gpu = open_graphics()
    try:
        return draw(gpu, path)
    finally:
        gpu.release()


def _drawing_of(source: Path) -> tuple[Callable[[moderngl.Context, Path], Image.Image], Path]:
    if source.is_file():
        return model_portrait, source
    if kind_of(source) is CharacterKind.MODEL:
        return model_portrait, source / MODEL_FILE
    return puppet_portrait, source


def _image(frame: bytes) -> Image.Image:
    return Image.frombytes("RGBA", (SIZE, SIZE), frame)
