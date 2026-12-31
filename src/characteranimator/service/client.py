"""Talks to the live service, from the app or from any other program. Knows no Qt."""

import http.client
import json
import socket
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from email.message import Message
from pathlib import Path
from typing import Literal

from characteranimator.app.errors import AppError
from characteranimator.service.starting import start_live
from characteranimator.sound.effects import NORMAL

SENDER = "CharacterAnimator Live"  # the name under which other programs find its picture
HOST, PORT = "127.0.0.1", 39170
VOICE_PAGE = Path(__file__).with_name("voice.html")  # a browser source opens it to get the voice
# Windows tries a shut port again and again for two seconds; an open one answers at once.
CONNECT_S = 0.3
ANSWER_S = 30  # a character that is being loaded holds up most answers
START_S, QUIT_S, LOOK_EVERY_S = 40, 15, 0.05
JPEG, RGBA = "image/jpeg", "application/octet-stream"  # the kinds of pictures it gives
WIDTH_HEADER, HEIGHT_HEADER = "Picture-Width", "Picture-Height"

Source = Literal["microphone", "recording", "nothing"]
Ground = Literal["green", "blue", "clear"]
Sight = Literal["nothing", "webcam", "phone"]


@dataclass(frozen=True)
class Listening:
    to: Source
    name: str | None = None  # a microphone (None: the one Windows uses), or a recording's path


@dataclass(frozen=True)
class Watching:
    to: Sight = "nothing"
    name: str | None = None  # a webcam; for a phone the side of its camera, "front" or "back"


@dataclass(frozen=True)
class LiveState:
    character: str | None  # its id; None while there is none on stage
    mood: str
    listening: Listening
    ground: Ground
    shown: bool
    pictures_per_second: int
    problem: str = ""  # in plain words; empty when all is well
    watching: Watching = Watching()
    sees_face: bool = False
    view: dict[str, object] = field(default_factory=dict)  # the `live_view:` settings in use
    preset: str = NORMAL  # the id of the voice preset in use
    muted: bool = False
    sends_sound: bool = False  # another program receives the voice now
    level: float = 0.0  # how loud the voice is now, 0 to 1


@dataclass(frozen=True)
class Pixels:
    """Rows from the top down; each pixel is red, green, blue and alpha, one byte each.
    Its colours are premultiplied."""

    width: int
    height: int
    data: bytes


@dataclass(frozen=True)
class CharacterName:
    id: str
    name: str


@dataclass(frozen=True)
class LiveChoices:
    moves: tuple[str, ...]
    moods: tuple[str, ...]
    characters: tuple[CharacterName, ...]
    microphones: tuple[str, ...]
    webcams: tuple[str, ...] = ()


class NotRunning(AppError):
    def __init__(self):
        super().__init__("The live character is not running", "Start it first")


class LiveClient:
    """Every method waits for the answer, and raises AppError when it is not a good one."""

    def __init__(
        self, port: int = PORT, start_program: Callable[[str | None], object] = start_live
    ):
        self._port, self._start_program = port, start_program

    def is_running(self) -> bool:
        try:
            self.state()
        except AppError:
            return False
        return True

    def start(self, character_id: str | None = None) -> None:
        """Does nothing when it already runs. It keeps running after the caller has ended.

        `character_id` comes on instead of the usual character.
        """
        if self.is_running():
            return
        if self._is_port_taken():
            raise port_taken(self._port)
        self._start_program(character_id)
        if not _comes_true(self.is_running, START_S):
            raise AppError("The live character did not start", "Try again, or restart the PC")

    def state(self) -> LiveState:
        answer = self._ask("GET", "/state")
        try:
            return LiveState(
                **{
                    **answer,
                    "listening": Listening(**answer["listening"]),
                    "watching": Watching(**answer.get("watching", {})),  # older ones have none
                }
            )
        except (KeyError, TypeError) as error:
            raise port_taken(self._port) from error

    def choices(self) -> LiveChoices:
        answer = self._ask("GET", "/choices")
        return LiveChoices(
            moves=tuple(answer["moves"]),
            moods=tuple(answer["moods"]),
            characters=tuple(CharacterName(**one) for one in answer["characters"]),
            microphones=tuple(answer["microphones"]),
            webcams=tuple(answer.get("webcams", ())),
        )

    def play(self, move: str) -> None:
        self._ask("POST", "/move", name=move)

    def set_mood(self, mood: str) -> None:
        self._ask("POST", "/mood", name=mood)

    def use_character(self, character_id: str) -> None:
        self._ask("POST", "/character", id=character_id)

    def listen(self, to: str, name: str | None = None) -> None:
        """`name` is a microphone, or the full path of a recording."""
        self._ask("POST", "/listen", to=to, name=name)

    def use_preset(self, preset_id: str) -> None:
        """Changes how the voice sounds from now on. `NORMAL` leaves it as it is."""
        self._ask("POST", "/preset", id=preset_id)

    def mute(self, muted: bool) -> None:
        """While muted no sound goes out, and the character is quiet."""
        self._ask("POST", "/mute", muted=muted)

    def watch(self, to: str, name: str | None = None) -> None:
        """`name` is a webcam (None: the first one), or "front" or "back" for a phone."""
        self._ask("POST", "/watch", to=to, name=name)

    def follow_face(self, mirror: bool, strength: float) -> None:
        self._ask("POST", "/follow", mirror=mirror, strength=strength)

    def look_straight(self) -> None:
        """The face as it is now counts as looking straight ahead, relaxed."""
        self._ask("POST", "/straight")

    def change_view(self, **changes: object) -> None:
        """Only the named ones of the `live_view:` settings change. The camera glides there."""
        self._ask("POST", "/view", **changes)

    def camera_picture(self) -> bytes | None:
        """A small JPEG of what the camera sees, or None while there is none."""
        answer = self._ask_for_picture("/picture", JPEG)
        return answer.body if answer else None

    def preview(self) -> Pixels | None:
        """The character as other programs receive it, half as large.

        None while there is nobody to see.
        """
        answer = self._ask_for_picture("/preview", RGBA)
        if answer is None:
            return None
        width, height = (answer.headers.get(name, "") for name in (WIDTH_HEADER, HEIGHT_HEADER))
        if not (width.isdecimal() and height.isdecimal()):
            raise port_taken(self._port)
        if len(answer.body) != int(width) * int(height) * 4:
            raise port_taken(self._port)
        return Pixels(int(width), int(height), answer.body)

    def set_ground(self, name: str) -> None:
        self._ask("POST", "/ground", name=name)

    def show(self, shown: bool) -> None:
        self._ask("POST", "/show", shown=shown)

    def quit(self) -> None:
        """Returns when it is gone, so that it can be started again at once."""
        self._ask("POST", "/quit")
        if not _comes_true(lambda: not self._is_port_taken(), QUIT_S):
            raise AppError("The live character is still closing", "Wait a moment")

    def _ask_for_picture(self, path: str, kind: str) -> "_Answer | None":
        answer = self._send("GET", path)
        if answer.status == http.client.NO_CONTENT:
            return None
        if answer.status != http.client.OK:
            self._read(answer)  # raises what the service says about it
        if answer.headers.get("Content-Type") != kind:
            raise port_taken(self._port)
        return answer

    def _is_port_taken(self) -> bool:
        try:
            socket.create_connection((HOST, self._port), CONNECT_S).close()
        except OSError:
            return False
        return True

    def _ask(self, method: str, path: str, /, **wish: object) -> dict:
        return self._read(self._send(method, path, json.dumps(wish) if wish else None))

    def _read(self, answer: "_Answer") -> dict:
        """The JSON of an answer. Raises AppError when it is a refusal."""
        try:
            content = json.loads(answer.body)
        except ValueError as error:
            raise port_taken(self._port) from error
        if not isinstance(content, dict):
            raise port_taken(self._port)
        if answer.status != http.client.OK:
            raise AppError(str(content.get("error", "That did not work")), content.get("fix", ""))
        return content

    def _send(self, method: str, path: str, body: str | None = None) -> "_Answer":
        connection = http.client.HTTPConnection(HOST, self._port, timeout=CONNECT_S)
        try:
            with suppress(TimeoutError, ConnectionRefusedError):
                connection.connect()
            if connection.sock is None:
                raise NotRunning
            connection.sock.settimeout(ANSWER_S)
            connection.request(method, path, body)
            response = connection.getresponse()
            return _Answer(response.status, response.headers, response.read())
        except TimeoutError as error:
            raise AppError("The live character does not answer", "Try again in a moment") from error
        except ConnectionError as error:
            raise NotRunning from error
        except (OSError, http.client.HTTPException) as error:
            raise port_taken(self._port) from error
        finally:
            connection.close()


@dataclass(frozen=True)
class _Answer:
    status: int
    headers: Message
    body: bytes


def port_taken(port: int) -> AppError:
    return AppError(
        f"Another program uses port {port}, which the live character needs",
        "Close that program, then start the live character again",
    )


def _comes_true(check: Callable[[], bool], seconds: float) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(LOOK_EVERY_S)
    return False
