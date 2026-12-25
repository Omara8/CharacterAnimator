"""Starts the packaged app. The entry point calls `multiprocessing.freeze_support` before this."""

import os
import sys
from collections.abc import MutableMapping
from typing import NoReturn

from characteranimator.programs import start

LIBRARIES, LIBRARIES_BEFORE = "LD_LIBRARY_PATH", "LD_LIBRARY_PATH_ORIG"


def main() -> NoReturn:
    if sys.platform.startswith("linux"):
        give_back_library_path(os.environ)
    sys.exit(start.main(sys.argv[1:]))


def give_back_library_path(environment: MutableMapping[str, str]) -> None:
    """Lets the programs that the app starts, such as FFmpeg, find the libraries of the system.

    The package points `LD_LIBRARY_PATH` to its own libraries, and every program that it starts
    would take those. The processes that share the app's work do need them: the last setting makes
    the package point to them again there.
    """
    before = environment.pop(LIBRARIES_BEFORE, None)
    environment.pop(LIBRARIES, None)
    if before is not None:
        environment[LIBRARIES] = before
    environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
