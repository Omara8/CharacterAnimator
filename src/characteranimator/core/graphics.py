"""Opens the graphics card for drawing without a window, the same way on every system."""

import sys
from contextlib import suppress
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import moderngl

OPENGL = 330  # version 3.3. macOS gives its newer versions only to those who ask for one


def open_graphics() -> "moderngl.Context":
    """Raises whatever moderngl or the driver raises when the card cannot be used."""
    import moderngl

    try:
        return moderngl.create_standalone_context(require=OPENGL)
    except Exception:
        if not sys.platform.startswith("linux"):
            raise
        with suppress(Exception):  # EGL needs no X server, which the usual way does
            return moderngl.create_standalone_context(require=OPENGL, backend="egl")
        raise  # the first problem, which says more


def samples(gpu: "moderngl.Context", wanted: int) -> int:
    """How many samples per pixel to draw with: some cards allow fewer than is wanted."""
    return min(wanted, gpu.max_samples)
