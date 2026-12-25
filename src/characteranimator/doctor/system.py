"""Checks for Python, the Python libraries, the graphics card and the computer's resources."""

import importlib
import importlib.metadata
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from characteranimator.core.graphics import open_graphics
from characteranimator.core.tools import locate, run_tool
from characteranimator.doctor.status import FIX_SYNC, CheckResult, Status
from characteranimator.places import IS_PACKAGED, PROGRAM_ROOT

MIN_PYTHON = (3, 13)
MIN_OPENGL_VERSION_CODE = 330
MIN_VRAM_MIB = 6144
DRIVER_FIX = (
    "Install the newest macOS update for this Mac"
    if sys.platform == "darwin"
    else "Install or update the graphics driver (NVIDIA or AMD)"
)

LIBRARIES = (
    ("moderngl", "moderngl"),
    ("numpy", "numpy"),
    ("Pillow", "PIL"),
    ("soundfile", "soundfile"),
    ("pydantic", "pydantic"),
    ("PyYAML", "yaml"),
    ("jsonschema", "jsonschema"),
    ("typer", "typer"),
    ("faster-whisper", "faster_whisper"),
    ("psutil", "psutil"),
)

READBACK_SIZE = 4
READBACK_CLEAR = (0.2, 0.4, 0.6, 1.0)
READBACK_EXPECTED = tuple(round(channel * 255) for channel in READBACK_CLEAR)

NVIDIA_QUERY = ("--query-gpu=name,driver_version,memory.total", "--format=csv,noheader,nounits")


def check_python() -> CheckResult:
    label = "Python"
    version = ".".join(str(part) for part in sys.version_info[:3])
    if IS_PACKAGED:
        return CheckResult(label, Status.READY, True, "", f"Python {version} is part of the app.")
    if sys.version_info[:2] >= MIN_PYTHON:
        return CheckResult(label, Status.READY, True, sys.executable, f"Python {version}.")
    needed = ".".join(str(part) for part in MIN_PYTHON)
    return CheckResult(
        label,
        Status.NOT_FULLY_READY,
        True,
        sys.executable,
        f"Python {version} is older than the required {needed}.",
        f"Install Python {needed} or newer, then run 'uv sync'",
    )


def _with_version(distribution: str) -> str:
    """Only the name when the version is not known, as in a package without that information."""
    try:
        return f"{distribution} {importlib.metadata.version(distribution)}"
    except importlib.metadata.PackageNotFoundError:
        return distribution


def check_libraries() -> CheckResult:
    label = "Python libraries"
    loaded: list[str] = []
    problems: list[str] = []
    for distribution, module in LIBRARIES:
        try:
            importlib.import_module(module)
        except (ImportError, OSError) as error:
            problems.append(f"{distribution}: {error}")
            continue
        loaded.append(_with_version(distribution))
    folder = PROGRAM_ROOT if IS_PACKAGED else sys.prefix
    if problems:
        return CheckResult(
            label,
            Status.MISSING,
            True,
            "",
            "These libraries did not import: " + "; ".join(problems),
            FIX_SYNC,
        )
    return CheckResult(label, Status.READY, True, str(folder), "All import: " + ", ".join(loaded))


@dataclass(frozen=True)
class Graphics:
    vendor: str
    renderer: str
    version: str
    version_code: int
    readback_ok: bool


class GraphicsError(Exception):
    """No OpenGL context could be created."""


def probe_graphics() -> Graphics:
    """Create an off-screen OpenGL context, draw one small frame and read it back."""
    try:
        context = open_graphics()
    except Exception as error:  # moderngl and the driver raise assorted exception types
        raise GraphicsError(str(error)) from error
    try:
        info = context.info
        framebuffer = context.simple_framebuffer((READBACK_SIZE, READBACK_SIZE))
        framebuffer.use()
        framebuffer.clear(*READBACK_CLEAR)
        pixels = framebuffer.read(components=4)
        framebuffer.release()
        readback_ok = all(
            abs(value - READBACK_EXPECTED[index % 4]) <= 1 for index, value in enumerate(pixels)
        )
        return Graphics(
            vendor=info["GL_VENDOR"],
            renderer=info["GL_RENDERER"],
            version=info["GL_VERSION"],
            version_code=context.version_code,
            readback_ok=readback_ok,
        )
    finally:
        context.release()


def check_graphics() -> tuple[CheckResult, Graphics | None]:
    label = "Graphics card and driver"
    try:
        graphics = probe_graphics()
    except (GraphicsError, ImportError) as error:
        fix = f"{DRIVER_FIX}, then run doctor again"
        return CheckResult(label, Status.MISSING, True, "", str(error), fix), None
    found = f"{graphics.renderer} ({graphics.vendor}), OpenGL {graphics.version}"
    needed = MIN_OPENGL_VERSION_CODE / 100
    if graphics.version_code < MIN_OPENGL_VERSION_CODE:
        detail = (
            f"The card reports OpenGL {graphics.version}; the renderer needs {needed} or newer."
        )
        fix = "Update the graphics driver"
        return CheckResult(label, Status.NOT_FULLY_READY, True, found, detail, fix), graphics
    if not graphics.readback_ok:
        detail = "A test frame was drawn but did not read back with the expected colour."
        fix = "Update the graphics driver"
        return CheckResult(label, Status.NOT_FULLY_READY, True, found, detail, fix), graphics
    detail = "The card can draw the character. A test frame was drawn and read back correctly."
    return CheckResult(label, Status.READY, True, found, detail), graphics


@dataclass(frozen=True)
class NvidiaCard:
    name: str
    driver: str
    memory_mib: int


def parse_nvidia_smi(output: str) -> list[NvidiaCard]:
    cards = []
    for line in output.strip().splitlines():
        name, driver, memory = (part.strip() for part in line.rsplit(",", 2))
        cards.append(NvidiaCard(name, driver, int(memory)))
    return cards


def pick_card(cards: list[NvidiaCard], renderer: str) -> NvidiaCard | None:
    return next((card for card in cards if card.name in renderer), None)


def check_graphics_memory(
    graphics: Graphics | None, configured: str | None, project_root: Path
) -> CheckResult:
    label = "Graphics memory (VRAM)"
    minimum = f"{MIN_VRAM_MIB // 1024} GB"
    if graphics is None:
        detail = "Not checked: no graphics card could be used."
        return CheckResult(label, Status.NOT_FULLY_READY, False, "", detail)
    card = None
    if "NVIDIA" in graphics.vendor.upper():
        tool = locate("nvidia-smi", configured, project_root)
        output = run_tool(tool.path, *NVIDIA_QUERY) if tool else None
        card = pick_card(parse_nvidia_smi(output), graphics.renderer) if output else None
    if card is None:
        detail = (
            "The memory of this card could not be read, so the tool assumes nothing about it. "
            f"The tool is tuned for {minimum} or more."
        )
        return CheckResult(label, Status.NOT_FULLY_READY, False, "", detail)
    found = f"{card.name}, driver {card.driver}, {card.memory_mib} MiB"
    if card.memory_mib < MIN_VRAM_MIB:
        detail = f"Below the {minimum} the tool is tuned for. Large puppets and models may not fit."
        return CheckResult(label, Status.NOT_FULLY_READY, False, found, detail)
    return CheckResult(label, Status.READY, False, found, f"At least {minimum}.")


def check_resources(project_root: Path) -> CheckResult:
    try:
        import psutil
    except ImportError as error:
        return CheckResult(
            "Computer resources", Status.NOT_FULLY_READY, False, "", str(error), FIX_SYNC
        )
    memory_gib = psutil.virtual_memory().total / 1024**3
    cores = psutil.cpu_count(logical=False) or "an unknown number of"
    threads = psutil.cpu_count(logical=True)
    free_gib = shutil.disk_usage(project_root).free / 1024**3
    detail = (
        f"System memory {memory_gib:.1f} GiB, {cores} processor cores ({threads} threads), "
        f"{free_gib:.1f} GiB free on the project drive."
    )
    return CheckResult("Computer resources", Status.READY, False, "", detail)
