"""How the hotkeys' own process is reached: short words at a port of this PC."""

import json
import socket
import threading
from contextlib import suppress
from typing import Protocol

from characteranimator.service.client import CONNECT_S, HOST

PORT = 39172  # held by the process, so that there is only one
WORD_LENGTH = 4
STOP = b"stop"  # it ends
LOOK = b"look"  # it reads the settings again, and tells which keys other programs have
REST = b"rest"  # no key counts for as long as this line is open
STAY = b"stay"  # only says, by its end, that the process has ended
ANSWER_S = 5
LONGEST_ANSWER = 65536


class Keeper(Protocol):
    """The process behind the door. Every call returns when it is done."""

    def look(self) -> list[str]: ...
    def rest(self) -> None: ...
    def go_on(self) -> None: ...
    def stop(self) -> None: ...


def held_port(port: int = PORT) -> socket.socket | None:
    """None when another one has it already."""
    held = socket.socket()
    try:
        held.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        held.bind((HOST, port))
        held.listen()
    except OSError:
        held.close()
        return None
    return held


def answer_callers(held: socket.socket, keeper: Keeper) -> None:
    """Until `held` is closed. Each caller has a thread, because some stay for long."""
    with suppress(OSError):
        while True:
            line, _address = held.accept()
            threading.Thread(target=_answer, args=(line, keeper), daemon=True).start()


def _answer(line: socket.socket, keeper: Keeper) -> None:
    with line, suppress(OSError):
        line.settimeout(ANSWER_S)
        word = line.recv(WORD_LENGTH)
        line.settimeout(None)
        if word == LOOK:
            line.sendall(json.dumps(keeper.look()).encode())
        elif word == REST:
            _rest(line, keeper)
        elif word == STAY:
            _wait_for_end(line)
        elif word == STOP:
            keeper.stop()


def _rest(line: socket.socket, keeper: Keeper) -> None:
    keeper.rest()
    try:
        line.sendall(REST)
        _wait_for_end(line)
    finally:
        keeper.go_on()


def _wait_for_end(line: socket.socket) -> None:
    with suppress(OSError):
        while line.recv(WORD_LENGTH):
            pass


class KeysLine:
    """The way to the process, from the app and from the reminder."""

    def __init__(self, port: int = PORT):
        self._port = port
        self._resting: socket.socket | None = None

    def look(self) -> list[str] | None:
        """The keys other programs have. None while the process does not run."""
        with suppress(OSError, ValueError), self._call(LOOK) as line:
            answer = b""
            while len(answer) < LONGEST_ANSWER and (piece := line.recv(LONGEST_ANSWER)):
                answer += piece
            taken = json.loads(answer)
            if isinstance(taken, list):
                return [str(keys) for keys in taken]
        return None

    def rest(self) -> None:
        """No hotkey counts until `go_on`, or until this program ends."""
        if self._resting is None:
            with suppress(OSError):
                line = self._call(REST)
                self._resting = line
                line.recv(WORD_LENGTH)

    def go_on(self) -> None:
        """Returns when the hotkeys count again."""
        if self._resting:
            with suppress(OSError), self._resting as line:
                line.shutdown(socket.SHUT_WR)
                line.recv(WORD_LENGTH)
            self._resting = None

    def stop(self) -> None:
        """Returns when the process has let go of everything, so that another one can start."""
        with suppress(OSError), self._call(STOP) as line:
            line.recv(WORD_LENGTH)

    def stay(self) -> None:
        """Returns when the process has ended, or at once when there is none."""
        with suppress(OSError), self._call(STAY) as line:
            line.settimeout(None)
            line.recv(WORD_LENGTH)

    def _call(self, word: bytes) -> socket.socket:
        line = socket.create_connection((HOST, self._port), CONNECT_S)
        line.settimeout(ANSWER_S)
        line.sendall(word)
        return line
