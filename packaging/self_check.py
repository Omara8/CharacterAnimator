"""Tries out a finished package: its files, its libraries, its helper processes and drawing.

Started by setting CHARACTERANIMATOR_CHECK_PACKAGE to a file for the results, because a program
without a console cannot print them on Windows. The program then ends with 0 when all is well.
"""

import os
import sys
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from importlib import import_module, metadata
from multiprocessing import get_context
from pathlib import Path

GRAPHICS_NEEDED = "CHARACTERANIMATOR_NEEDS_GRAPHICS"  # "1": a computer that cannot draw is a fault
FILES = (
    "pipeline_defs/character_3d.yaml",
    "docs/3D_CHARACTER_GUIDE.md",
    "licences/NOTICE.txt",
    "characteranimator/figure/filming.py",
    "characteranimator/service/voice.html",
)
MODULES = (
    "ctranslate2",
    "faster_whisper",
    "onnxruntime",
    "soundfile",
    "characteranimator.pipeline",
    "characteranimator.downloads.service",
    "characteranimator.window.launch",
)
WINDOWS_MODULES = (
    "SpoutGL",
    "characteranimator.service.program",
    "characteranimator.camera.looking",
    "characteranimator.camera.watcher",
)
# What the downloaded face tracking takes from the program's own Python. The recipe packs these,
# because PyInstaller cannot see the code that asks for them.
FACE_TRACKING_NEEDS = (
    "atexit",
    "concurrent.futures",
    "ctypes",
    "dataclasses",
    "enum",
    "functools",
    "importlib.resources",
    "logging",
    "math",
    "numpy",
    "platform",
    "queue",
    "threading",
    "types",
    "typing",
)


def check_package(results: str) -> int:
    """0 when everything works."""
    checks = (_files, _libraries, _versions, _helpers, _window, _drawing)
    outcomes = [_outcome(check) for check in checks]
    lines = [line for _, line in outcomes]
    Path(results).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if all(works for works, _ in outcomes) else 1


def _outcome(check: Callable[[], str]) -> tuple[bool, str]:
    name = check.__name__.strip("_")
    try:
        return True, f"{name}: {check()}"
    except Exception as error:
        return False, f"{name}: FAILED: {error!r}"


def _need(is_so: bool, problem: str) -> None:
    if not is_so:
        raise RuntimeError(problem)


def _files() -> str:
    from characteranimator.figure.gpu_things import SHADERS
    from characteranimator.places import IS_PACKAGED, PROGRAM_ROOT
    from characteranimator.voices.speaking_process import WORKER

    _need(IS_PACKAGED, "this is not a package")
    wanted = [PROGRAM_ROOT / name for name in FILES]
    wanted += [WORKER, SHADERS / "figure.frag", SHADERS / "figure.vert"]
    missing = [file.name for file in wanted if not file.is_file()]
    _need(not missing, f"not found: {missing}")
    return f"{len(wanted)} found"


def _libraries() -> str:
    is_windows = sys.platform == "win32"
    modules = MODULES + (WINDOWS_MODULES + FACE_TRACKING_NEEDS if is_windows else ())
    for name in modules:
        import_module(name)
    from faster_whisper.vad import get_vad_model

    get_vad_model()  # the small model that comes with faster-whisper
    return f"{len(modules)} loaded"


def _versions() -> str:
    from characteranimator.app.settings_about import open_source_parts
    from characteranimator.doctor.system import LIBRARIES
    from characteranimator.version import app_version

    for distribution, _module in LIBRARIES:
        metadata.version(distribution)
    return f"{app_version()}, with {len(open_source_parts())} open-source parts"


def _helpers() -> str:
    """Drawing and acting are shared out to processes of this same program."""
    with ProcessPoolExecutor(2, get_context("spawn")) as pool:
        ids = set(pool.map(_own_id, range(4), timeout=120))
    _need(os.getpid() not in ids, "the work was not shared out")
    return "work"


def _own_id(_number: int) -> int:
    return os.getpid()


def _window() -> str:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"  # nothing appears on the screen
    from PySide6.QtMultimedia import QMediaFormat
    from PySide6.QtWidgets import QApplication

    from characteranimator.window.look import apply_look

    application = QApplication([])
    apply_look(application)
    formats = QMediaFormat().supportedFileFormats(QMediaFormat.ConversionMode.Decode)
    _need(bool(formats), "Qt cannot play any video")
    return f"ready, plays {len(formats)} kinds of files"


def _drawing() -> str:
    from characteranimator.core.graphics import open_graphics
    from characteranimator.figure.gpu_things import shader

    try:
        gpu = open_graphics()
    except Exception as error:
        if os.environ.get(GRAPHICS_NEEDED) == "1":
            raise
        return f"NOT CHECKED, no graphics here: {error}"
    gpu.program(vertex_shader=shader("figure.vert"), fragment_shader=shader("figure.frag"))
    return f"works with {gpu.info['GL_RENDERER']}"
