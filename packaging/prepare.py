"""Runs inside the package before the program itself, also in its helper processes."""

import os
import sys
from types import ModuleType

import truststore

CHECK = "CHARACTERANIMATOR_CHECK_PACKAGE"  # a file for the results: the package tries itself out

# faster-whisper loads PyAV when it starts, but uses it only to read sound files. This app reads
# them with FFmpeg, so PyAV is not packed: its libraries include x264 and x265, which are GPL.
sys.modules["av"] = ModuleType("av")

# A packaged Python does not find the certificates for secure downloads on every system.
truststore.inject_into_ssl()

if CHECK in os.environ:
    from characteranimator.programs import start
    from self_check import check_package

    results = os.environ.pop(CHECK)  # the helper processes must do their usual work
    start.main = lambda _arguments: check_package(results)
