"""Downloads one file, and goes on where an earlier try stopped."""

import http.client
import ssl
import time
import urllib.error
import urllib.request
from functools import cache
from pathlib import Path

from characteranimator.app.errors import AppError
from characteranimator.downloads.drive import drive_error, file_size, long_path, remove_file
from characteranimator.downloads.fingerprints import CheckStop, OnBytes

BLOCK = 1 << 18
TIMEOUT = 30  # seconds without a single byte
TRIES = 4  # in a row that bring nothing
PAUSE = 2.0  # seconds before the next try
RANGE_REFUSED = 416
GONE = (401, 403, 404, 410)
NETWORK_ERRORS = (OSError, http.client.HTTPException)  # urllib's own errors are OSErrors


def open_url(url: str, start: int = 0):
    """The answer of a web server, from byte `start` on when the server can do that."""
    headers = {"Range": f"bytes={start}-"} if start else {}
    request = urllib.request.Request(url, headers=headers)
    return urllib.request.urlopen(request, timeout=TIMEOUT, context=_trusted())


def fetch(url: str, size: int, part: Path, on_bytes: OnBytes, check_stop: CheckStop) -> None:
    """Fill the file `part` until it has `size` bytes. After a stop it stays, to go on later.

    `on_bytes` hears how many bytes are new; a negative number when a file has to start again.
    """
    failures = 0
    while file_size(part) != size:
        check_stop()
        have = file_size(part) or 0
        problem = _try_once(url, size, part, have, on_bytes, check_stop)
        failures = 0 if (file_size(part) or 0) > have else failures + 1
        if failures >= TRIES:
            raise AppError(
                "The download stopped because the internet connection does not work",
                "Check the connection and try again. What you have so far is kept",
            ) from problem
        if file_size(part) != size:
            time.sleep(PAUSE)


def _try_once(url: str, size: int, part: Path, have: int, on_bytes, check_stop) -> Exception | None:
    """Returns the problem when the connection broke. Everything else is raised."""
    if have > size:
        _start_again(part, have, on_bytes)
        have = 0
    try:
        with open_url(url, have) as answer:
            if have and not _goes_on(answer, have):  # the server sends the whole file
                _start_again(part, have, on_bytes)
                have = 0
            _save(answer, size - have, part, on_bytes, check_stop)
    except urllib.error.HTTPError as error:
        if error.code in GONE:
            raise AppError(
                f"{url.split('/')[2]} no longer offers a file that is needed",
                "Look for a newer version of this app",
            ) from error
        if error.code == RANGE_REFUSED:
            _start_again(part, have, on_bytes)
        return error
    except NETWORK_ERRORS as error:
        return error
    return None


def _start_again(part: Path, have: int, on_bytes: OnBytes) -> None:
    try:
        remove_file(part)
    except OSError as error:
        raise drive_error(error, part.parent) from error
    on_bytes(-have)


def _save(answer, missing: int, part: Path, on_bytes: OnBytes, check_stop: CheckStop) -> None:
    """Problems with the drive are raised as AppError, so they do not count as a bad connection."""
    try:
        file = open(long_path(part), "ab", buffering=0)  # noqa: SIM115 (closed below)
    except OSError as error:
        raise drive_error(error, part.parent) from error
    with file:
        while missing and (block := answer.read(min(BLOCK, missing))):
            try:
                file.write(block)
            except OSError as error:
                raise drive_error(error, part.parent) from error
            missing -= len(block)
            on_bytes(len(block))
            check_stop()


def _goes_on(answer, have: int) -> bool:
    """Whether a partial answer starts where the file stops: `bytes 100-199/200` for 100."""
    header = answer.headers.get("Content-Range", "")
    return answer.status == http.client.PARTIAL_CONTENT and header.startswith(f"bytes {have}-")


@cache
def _trusted() -> ssl.SSLContext:
    """The system's certificates, and those of the certifi package where that one is there."""
    context = ssl.create_default_context()
    try:
        import certifi
    except ImportError:
        return context
    context.load_verify_locations(certifi.where())
    return context
