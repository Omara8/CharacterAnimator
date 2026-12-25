"""Whether speech recognition runs on the graphics card or on the processor."""

import ctypes
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import psutil

CARD_LIBRARIES = {
    "win32": ("cublas64_12.dll", "cudnn64_9.dll"),
    "linux": ("libcublas.so.12", "libcudnn.so.9"),
}
NEEDED_FIRST = {"libcublas.so.12": ("libcublasLt.so.12",)}  # lies in the same folder
CARD_NUMBER_FORMATS = ("int8_float16", "int8_float32")  # both need about 2 GB for large models


@dataclass(frozen=True)
class Processor:
    device: str
    compute_type: str
    reason: str  # why this one, in plain words
    threads: int = 0  # 0 = let the engine choose

    @property
    def is_card(self) -> bool:
        return self.device == "cuda"


def main_processor(reason: str) -> Processor:
    return Processor("cpu", "int8", reason, psutil.cpu_count(logical=False) or 0)


def choose_processor(preference: str, card_libraries: Path) -> Processor:
    """`preference` is `speech.device`: "auto", "graphics card" or "processor".

    `card_libraries` is a folder that may have NVIDIA's files.
    """
    if preference == "processor":
        return main_processor("The settings say to use the processor.")
    import ctranslate2

    if ctranslate2.get_cuda_device_count() == 0:
        return main_processor(
            "No NVIDIA graphics card was found, and speech recognition cannot use other cards."
        )
    if not enable_card_libraries(card_libraries):
        return main_processor(
            "There is an NVIDIA graphics card, but the NVIDIA files needed to use it "
            f"({', '.join(CARD_LIBRARIES.get(sys.platform, ()))}) were not found."
        )
    supported = ctranslate2.get_supported_compute_types("cuda")
    for number_format in CARD_NUMBER_FORMATS:
        if number_format in supported:
            return Processor("cuda", number_format, "An NVIDIA graphics card was found.")
    return main_processor("The graphics card is too old for speech recognition.")


def enable_card_libraries(own_folder: Path) -> bool:
    """Make NVIDIA's cuBLAS and cuDNN loadable. False if they are not on this PC."""
    libraries = CARD_LIBRARIES.get(sys.platform)
    if libraries is None:
        return False
    if sys.platform != "win32":
        return all(_load(library, own_folder) for library in libraries)
    folders = find_library_folders(libraries, [own_folder, *_folders_on_path()])
    for folder in folders:
        _add_library_folder(folder)
    return bool(folders)


def _folders_on_path() -> list[Path]:
    return [Path(entry) for entry in os.environ.get("PATH", "").split(os.pathsep) if entry]


def find_library_folders(libraries: tuple[str, ...], folders: list[Path]) -> list[Path]:
    """The folders that together hold every library, or an empty list if one is missing."""
    holders = [
        folder
        for library in libraries
        if (folder := next((f for f in folders if (f / library).is_file()), None))
    ]
    return list(dict.fromkeys(holders)) if len(holders) == len(libraries) else []


def _add_library_folder(folder: Path) -> None:
    os.add_dll_directory(str(folder.resolve()))
    entries = os.environ.get("PATH", "").split(os.pathsep)
    if str(folder) not in entries:
        os.environ["PATH"] = os.pathsep.join([*entries, str(folder)])


def _load(library: str, own_folder: Path) -> bool:
    """The system's own library, else the one in `own_folder`. A library that is loaded once is
    found by its name from then on, also by the speech recognition."""
    if _loadable(library):
        return True
    file = next(own_folder.glob(f"*/lib/{library}"), None)
    if file is None:
        return False
    for needed in NEEDED_FIRST.get(library, ()):
        _loadable(str(file.with_name(needed)))
    return _loadable(str(file))


def _loadable(library: str) -> bool:
    try:
        ctypes.CDLL(library, mode=ctypes.RTLD_GLOBAL)
    except OSError:
        return False
    return True
