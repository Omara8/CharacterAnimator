"""The messages between the live service and the process that watches the camera.

Each message is one line of JSON over a socket that only this PC can reach.
"""

import base64
import json
import socket
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import asdict, dataclass
from pathlib import Path

from characteranimator.camera.pictures import Camera
from characteranimator.camera.seen import BodySeen, FaceSeen

HOST = "127.0.0.1"
LONGEST_LINE = 1024 * 1024  # bytes
KEY, SEEN, BODY, PICTURE, PROBLEM = "key", "seen", "body", "picture", "problem"


@dataclass(frozen=True)
class Orders:
    """What the process needs to know before it can begin."""

    camera: Camera
    ffmpeg: Path
    helper: Path  # the folder with MediaPipe's packages
    model: Path
    body_model: Path
    hand_model: Path

    def message(self) -> dict:
        return {
            "camera": asdict(self.camera),
            "ffmpeg": str(self.ffmpeg),
            "helper": str(self.helper),
            "model": str(self.model),
            "body_model": str(self.body_model),
            "hand_model": str(self.hand_model),
        }

    @classmethod
    def read(cls, message: dict) -> "Orders":
        return cls(
            Camera(**message["camera"]),
            Path(message["ffmpeg"]),
            Path(message["helper"]),
            Path(message["model"]),
            Path(message["body_model"]),
            Path(message["hand_model"]),
        )


class Line:
    """One end of the connection."""

    def __init__(self, connection: socket.socket):
        self._connection = connection
        self._incoming = connection.makefile("rb")

    def be_patient_for(self, seconds: float | None) -> None:
        """How long `receive` and `send` may take. None is for ever."""
        self._connection.settimeout(seconds)

    def send(self, message: dict) -> None:
        self._connection.sendall(json.dumps(message).encode() + b"\n")

    def receive(self) -> dict | None:
        """The next message, or None when the other end hung up. Raises ValueError for nonsense."""
        text = self._incoming.readline(LONGEST_LINE)
        if not text.endswith(b"\n"):
            return None
        message = json.loads(text)
        if not isinstance(message, dict):
            raise ValueError("a message must be a JSON object")
        return message

    def messages(self) -> Iterator[dict]:
        while (message := self.receive()) is not None:
            yield message

    def hang_up(self) -> None:
        """Ends a `receive` that waits in another thread too."""
        with suppress(OSError):  # the other end may have been quicker
            self._connection.shutdown(socket.SHUT_RDWR)

    def close(self) -> None:
        self._incoming.close()
        self._connection.close()


def seen_message(seen: FaceSeen) -> dict:
    return {SEEN: asdict(seen)}


def body_message(seen: BodySeen) -> dict:
    return {BODY: asdict(seen)}


def picture_message(jpeg: bytes) -> dict:
    return {PICTURE: base64.b64encode(jpeg).decode()}


def read_picture(message: dict) -> bytes:
    return base64.b64decode(message[PICTURE])
