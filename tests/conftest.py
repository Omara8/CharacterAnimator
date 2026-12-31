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
    """CHARACTERANIMATOR_NEEDS_GRAPHICS is "1" where drawing must work, "0" to leave it out."""
    wish = os.environ.get("CHARACTERANIMATOR_NEEDS_GRAPHICS")
    if wish == "0":
        pytest.skip("drawing is left out on this computer")
    try:
        context = open_graphics()
    except Exception as error:  # no usable graphics driver here
        if wish == "1":
            raise
        pytest.skip(f"no OpenGL context: {error}")
    context.gc_mode = "context_gc"  # what tests drop is kept until `gpu` gives it back
    yield context
    context.release()


def _give_back_what_was_dropped(graphics) -> None:
    """The context's own `gc` fails on things that were already released."""
    while graphics.objects:
        thing = graphics.objects.popleft()
        if hasattr(thing, "release"):
            thing.release()


@pytest.fixture
def gpu(graphics):
    """The shared context, made current again in case the last test opened one of its own.

    What earlier tests dropped is given back here, because only this thread may use the context.
    """
    with graphics:
        _give_back_what_was_dropped(graphics)
        yield graphics


@pytest.fixture(autouse=True)
def no_waiting_for_movement(monkeypatch):
    """Everything in the window jumps to where it goes, unless a test wants to see it move."""
    if find_spec("PySide6"):
        from characteranimator.window.material.motion import Motion

        monkeypatch.setattr(Motion, "is_on", False)


@pytest.fixture(autouse=True)
def no_windows_left_over():
    """Windows that a test opened go when it ends. Otherwise thousands of them slow down whatever
    changes the look of all."""
    qt = sys.modules.get("PySide6.QtWidgets")
    earlier = set(qt.QApplication.topLevelWidgets()) if qt else set()
    yield
    qt = sys.modules.get("PySide6.QtWidgets")
    if not qt or not qt.QApplication.instance():
        return
    from PySide6.QtCore import QEvent

    for window in set(qt.QApplication.topLevelWidgets()) - earlier:
        if window.parent() is None:
            window.deleteLater()
    qt.QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
