"""What the CharacterAnimator program does: opens the app, or starts and steers its live service."""

import atexit
import os
import sys
import threading
from typing import NoReturn

WRONG_USE = 2


def main(arguments: list[str]) -> int | None:
    """Loads only the part that is asked for, so the live service stays light."""
    if not arguments:
        from characteranimator.window.launch import main as open_app

        return open_app()
    if arguments[0] == "live":
        from characteranimator.service.launch import main as run_live

        return run_live(arguments[1:])
    print(
        f"'{arguments[0]}' is not something CharacterAnimator can do. "
        "Use 'live' for the live character, or nothing to open the app.",
        file=sys.stderr,
    )
    return WRONG_USE


def take_over() -> None:
    """Called by the start file while Python is starting inside CharacterAnimator.exe.

    With an option of Python's own (`-c`, `-m`) the program stays plain Python. That is how
    the processes that the app starts to share its work come up.
    """
    # Python guesses a CharacterAnimator.exe in its own folder, where there is none, and would
    # start those processes from it.
    sys._base_executable = sys.executable
    arguments = sys.orig_argv[1:]
    if arguments and arguments[0].startswith("-"):
        return
    sys.argv = [sys.executable, *arguments]
    _end(_run(arguments))


def _run(arguments: list[str]) -> int:
    try:
        code = main(arguments)
    except SystemExit as request:
        code = request.code
    except BaseException:
        sys.excepthook(*sys.exc_info())
        return 1
    if isinstance(code, str):
        print(code, file=sys.stderr)
        return 1
    return code or 0


def _end(code: int) -> NoReturn:
    """Ends here, in the order Python does: it would otherwise take the arguments for a script."""
    threading._shutdown()
    atexit._run_exitfuncs()
    for stream in (sys.stdout, sys.stderr):
        if stream:
            stream.flush()
    os._exit(code)
