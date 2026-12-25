import os
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest

from characteranimator.core.graphics import open_graphics

sys.path.insert(0, str(Path(__file__).parent))

WINDOWS_FONTS = Path(os.environ.get("WINDIR", "")) / "Fonts"
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen
if WINDOWS_FONTS.is_dir():
    os.environ["QT_QPA_FONTDIR"] = str(WINDOWS_FONTS)  # otherwise words are far too wide


@pytest.fixture(scope="session")
def graphics():
    try:
        context = open_graphics()
    except Exception as error:  # no usable graphics driver here
        if os.environ.get("CHARACTERANIMATOR_NEEDS_GRAPHICS") == "1":
            raise
        pytest.skip(f"no OpenGL context: {error}")
    context.gc_mode = "auto"  # give graphics memory back as soon as a test drops it
    yield context
    context.release()


@pytest.fixture
def gpu(graphics):
    """The shared context, made current again in case the last test opened one of its own."""
    with graphics:
        yield graphics


@pytest.fixture(autouse=True)
def no_waiting_for_movement(monkeypatch):
    """Everything in the window jumps to where it goes, unless a test wants to see it move."""
    if find_spec("PySide6"):
        from characteranimator.window.material.motion import Motion

        monkeypatch.setattr(Motion, "is_on", False)
