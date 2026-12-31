"""The way in for other programs on this PC: JSON over HTTP. Web pages are refused."""

import json
import logging
import socket
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import closing
from dataclasses import asdict, dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer
from typing import Protocol

from characteranimator.app.errors import AppError
from characteranimator.service.client import (
    HEIGHT_HEADER,
    HOST,
    JPEG,
    PORT,
    RGBA,
    VOICE_PAGE,
    WIDTH_HEADER,
    LiveChoices,
    LiveState,
    Pixels,
    port_taken,
)

logger = logging.getLogger(__name__)

OWN_NAMES = ("127.0.0.1", "localhost")
LONGEST_WISH = 64 * 1024  # bytes
LONGEST_LEFTOVER = 16 * 1024 * 1024  # read and thrown away, so that the caller gets the answer
SILENCE_S = 5  # a caller that says nothing for this long is dropped
CALLERS_IN_LINE = 128


class Controls(Protocol):
    def state(self) -> LiveState: ...
    def choices(self) -> LiveChoices: ...
    def play(self, move: str) -> None: ...
    def set_mood(self, mood: str) -> None: ...
    def use_character(self, character_id: str) -> None: ...
    def listen(self, to: str, name: str | None) -> None: ...
    def use_preset(self, preset_id: str) -> None: ...
    def mute(self, muted: bool) -> None: ...
    def voice(self) -> Iterator[bytes]: ...
    def watch(self, to: str, name: str | None) -> None: ...
    def follow_face(self, mirror: bool, strength: float) -> None: ...
    def look_straight(self) -> None: ...
    def change_view(self, /, **changes: object) -> None: ...
    def camera_picture(self) -> bytes | None: ...
    def preview(self) -> Pixels | None: ...
    def set_ground(self, name: str) -> None: ...
    def show(self, shown: bool) -> None: ...
    def quit(self) -> None: ...


class Refused(AppError):
    def __init__(self, status: HTTPStatus, message: str, fix: str = ""):
        super().__init__(message, fix)
        self.status = status


class Wish:
    """The JSON that came with a request."""

    def __init__(self, body: bytes):
        try:
            content = json.loads(body or b"{}")
        except (ValueError, RecursionError) as error:
            raise AppError("The request is not proper JSON", 'Send {"name": "wave"}') from error
        if not isinstance(content, dict):
            raise AppError("The request is not a JSON object", 'Send {"name": "wave"}')
        self._content = content

    @property
    def everything(self) -> dict[str, object]:
        if not self._content:
            raise AppError("The request does not say what to change", 'Send {"camera_angle": 30}')
        return self._content

    def text(self, key: str) -> str:
        value = self._content.get(key)
        if not isinstance(value, str) or not value:
            raise AppError(f"'{key}' is missing or is not text", f'Send {{"{key}": "..."}}')
        return value

    def text_or_none(self, key: str) -> str | None:
        return None if self._content.get(key) is None else self.text(key)

    def yes_or_no(self, key: str) -> bool:
        value = self._content.get(key)
        if not isinstance(value, bool):
            raise AppError(f"'{key}' must be true or false", f'Send {{"{key}": true}}')
        return value

    def number(self, key: str) -> float:
        value = self._content.get(key)
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise AppError(f"'{key}' is missing or is not a number", f'Send {{"{key}": 1.0}}')
        return value


@dataclass(frozen=True)
class _Reply:
    status: HTTPStatus
    kind: str = ""  # of the body, as HTTP calls it
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)
    stream: Iterator[bytes] | None = None  # comes instead of the body, for as long as it lasts


NO_PICTURE = _Reply(HTTPStatus.NO_CONTENT)


def json_reply(content: dict, status: HTTPStatus = HTTPStatus.OK) -> _Reply:
    return _Reply(status, "application/json", json.dumps(content).encode())


def _jpeg_reply(jpeg: bytes | None) -> _Reply:
    return _Reply(HTTPStatus.OK, JPEG, jpeg) if jpeg else NO_PICTURE


def _pixels_reply(picture: Pixels | None) -> _Reply:
    if picture is None:
        return NO_PICTURE
    size = {WIDTH_HEADER: str(picture.width), HEIGHT_HEADER: str(picture.height)}
    return _Reply(HTTPStatus.OK, RGBA, picture.data, size)


def _voice_page() -> _Reply:
    return _Reply(HTTPStatus.OK, "text/html; charset=utf-8", VOICE_PAGE.read_bytes(), FRESH)


VOICE = "/voice"
# Without the second, a browser would hold back the start of the sound to guess its kind.
FRESH = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
QUESTIONS: dict[str, Callable[[Controls], _Reply]] = {
    "/state": lambda controls: json_reply(asdict(controls.state())),
    "/choices": lambda controls: json_reply(asdict(controls.choices())),
    "/picture": lambda controls: _jpeg_reply(controls.camera_picture()),
    "/preview": lambda controls: _pixels_reply(controls.preview()),
    VOICE: lambda _controls: _voice_page(),
    "/voice/sound": lambda controls: _Reply(
        HTTPStatus.OK, "application/octet-stream", headers=FRESH, stream=controls.voice()
    ),
}
WISHES: dict[str, Callable[[Controls, Wish], None]] = {
    "/move": lambda controls, wish: controls.play(wish.text("name")),
    "/mood": lambda controls, wish: controls.set_mood(wish.text("name")),
    "/character": lambda controls, wish: controls.use_character(wish.text("id")),
    "/ground": lambda controls, wish: controls.set_ground(wish.text("name")),
    "/listen": lambda controls, wish: controls.listen(wish.text("to"), wish.text_or_none("name")),
    "/preset": lambda controls, wish: controls.use_preset(wish.text("id")),
    "/mute": lambda controls, wish: controls.mute(wish.yes_or_no("muted")),
    "/watch": lambda controls, wish: controls.watch(wish.text("to"), wish.text_or_none("name")),
    "/follow": lambda controls, wish: controls.follow_face(
        wish.yes_or_no("mirror"), wish.number("strength")
    ),
    "/straight": lambda controls, _wish: controls.look_straight(),
    "/view": lambda controls, wish: controls.change_view(**wish.everything),
    "/show": lambda controls, wish: controls.show(wish.yes_or_no("shown")),
}
QUIT = "/quit"
OWN_PAGES = ("none", "same-origin")  # how a browser marks what no other web page asked for


class Door:
    """Open from the moment it is made. Raises AppError when the port is in use."""

    def __init__(self, controls: Controls, port: int = PORT):
        try:
            self._server = _Server((HOST, port), controls)
        except OSError as error:
            raise port_taken(port) from error
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def port(self) -> int:
        return self._server.server_port

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


class _Server(ThreadingHTTPServer):
    # Without this a port stays closed for up to a minute after its last caller. On Windows it is
    # free at once, and this would let two programs share it unseen.
    allow_reuse_address = sys.platform != "win32"
    request_queue_size = CALLERS_IN_LINE
    block_on_close = False

    def __init__(self, address: tuple[str, int], controls: Controls):
        self.controls = controls
        super().__init__(address, _Caller)

    def server_bind(self) -> None:
        """Without the search for this PC's name on the network that HTTPServer does."""
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address

    def handle_error(self, _request: object, _client_address: object) -> None:
        logger.debug("A caller hung up", exc_info=True)


class _Caller(BaseHTTPRequestHandler):
    """One request."""

    server: _Server
    timeout = SILENCE_S
    disable_nagle_algorithm = True  # small pieces of sound leave at once

    def do_GET(self) -> None:
        self._answer_with(self._question)

    def do_POST(self) -> None:
        self._answer_with(self._wish)

    def _question(self) -> _Reply:
        question = QUESTIONS.get(self.path)
        if question is None:
            raise self._not_here(WISHES.keys() | {QUIT}, "POST")
        return question(self.server.controls)

    def _wish(self) -> _Reply:
        body = self._body()
        if self.path == QUIT:
            return json_reply({})
        wish = WISHES.get(self.path)
        if wish is None:
            raise self._not_here(QUESTIONS.keys(), "GET")
        wish(self.server.controls, Wish(body))
        return json_reply({})

    def _answer_with(self, work: Callable[[], _Reply]) -> None:
        try:
            self._refuse_web_pages()
            reply = work()
        except Refused as error:
            self._send(_refusal(error, error.status))
        except AppError as error:
            self._send(_refusal(error, HTTPStatus.BAD_REQUEST))
        except TimeoutError:
            busy = AppError("The live character is busy", "Try again in a moment")
            self._send(_refusal(busy, HTTPStatus.SERVICE_UNAVAILABLE))
        except Exception as error:
            logger.exception("A request failed")
            broken = AppError(f"That went wrong: {error}", "Start the live character again")
            self._send(_refusal(broken, HTTPStatus.INTERNAL_SERVER_ERROR))
        else:
            self._send(reply)
            if self.command == "POST" and self.path == QUIT:
                self.server.controls.quit()  # after the answer, which nobody could give later

    def _refuse_web_pages(self) -> None:
        """A page names itself as Origin, or its browser marks what it asks for; one that poses as
        this PC still asks for its own Host. Any page may open the one with the voice, because only
        that page itself can read what is in it."""
        hosts = self.headers.get_all("Host", [])
        names = [host.lower().partition(":")[0] for host in hosts]
        is_foreign = self.path != VOICE and (
            self.headers.get("Sec-Fetch-Site", OWN_PAGES[0]) not in OWN_PAGES
        )
        if "Origin" in self.headers or is_foreign or len(names) != 1 or names[0] not in OWN_NAMES:
            raise Refused(
                HTTPStatus.FORBIDDEN,
                "Only programs on this PC may control the live character",
                f"Call http://{HOST}:{self.server.server_port} from a program, not from a web page",
            )

    def _body(self) -> bytes:
        length = self.headers.get("Content-Length", "0")
        if "Transfer-Encoding" in self.headers or not (length.isascii() and length.isdigit()):
            raise Refused(
                HTTPStatus.LENGTH_REQUIRED,
                "The request does not say how long it is",
                "Send a Content-Length",
            )
        # Python refuses to read a number of thousands of digits.
        size = int(length) if len(length) < 20 else sys.maxsize
        if size > LONGEST_WISH:
            self._throw_away(size)
            raise Refused(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "The request is far too long", "Send less"
            )
        return self.rfile.read(size)

    def _throw_away(self, size: int) -> None:
        left = min(size, LONGEST_LEFTOVER)
        while left > 0 and (piece := self.rfile.read(min(left, LONGEST_WISH))):
            left -= len(piece)

    def _not_here(self, others: set[str], method: str) -> Refused:
        if self.path in others:
            return Refused(
                HTTPStatus.METHOD_NOT_ALLOWED, f"{self.path} needs {method}", f"Use {method}"
            )
        known = ", ".join([*QUESTIONS, *WISHES, QUIT])
        return Refused(HTTPStatus.NOT_FOUND, f"There is no {self.path} here", f"Use {known}")

    def _send(self, reply: _Reply) -> None:
        self.send_response(reply.status)
        if reply.kind:
            self.send_header("Content-Type", reply.kind)
        if reply.kind and reply.stream is None:
            self.send_header("Content-Length", str(len(reply.body)))
        for name, value in reply.headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(reply.body)
        if reply.stream is not None:
            with closing(reply.stream) as pieces:
                for piece in pieces:
                    self.wfile.write(piece)  # fails once the listener has left

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        """What Python itself refuses gets an answer in the same shape."""
        words = explain or message or HTTPStatus(code).phrase
        self._send(_refusal(AppError(words, "Send a proper HTTP request"), HTTPStatus(code)))

    def log_message(self, *_words: object) -> None:
        """Quiet: a program without a console has nowhere to write to."""


def _refusal(error: AppError, status: HTTPStatus) -> _Reply:
    return json_reply({"error": str(error), "fix": error.fix}, status)
