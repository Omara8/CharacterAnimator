"""Lets the eye of the character's source in Streamlabs switch the live service on and off.

It only waits, and loads neither Qt nor graphics, so it costs next to nothing while it does.
"""

import logging
import os
import socket
import threading
import time
from collections.abc import Callable
from contextlib import suppress

from characteranimator.app.errors import AppError
from characteranimator.service.client import HOST, LiveClient
from characteranimator.service.streamlabs import Streamlabs, StreamlabsGone

PORT = 39171  # held by the one that follows, so that there is only one
STOP = b"stop following"
LOOK_AGAIN_S = 2

logger = logging.getLogger(__name__)


def follow_streamlabs() -> None:
    """Never returns, except when another one follows already."""
    with socket.socket() as held:
        held.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            held.bind((HOST, PORT))
        except OSError:
            return
        held.listen()
        threading.Thread(target=_end_when_told, args=(held,), daemon=True).start()
        client = LiveClient()
        while True:
            follow_while_open(client, Streamlabs)
            time.sleep(LOOK_AGAIN_S)


def stop_following() -> None:
    with suppress(OSError), socket.create_connection((HOST, PORT), timeout=1) as line:
        line.sendall(STOP)


def follow_while_open(client: LiveClient, connect: Callable[[], Streamlabs]) -> None:
    """Until Streamlabs closes, which switches the character off as well."""
    try:
        streamlabs = connect()
    except StreamlabsGone:
        return
    was_shown = None
    try:
        while True:
            is_shown = streamlabs.shows_the_character()
            if is_shown != was_shown and is_shown is not None:
                _switch(client, is_shown)
            was_shown = is_shown
            streamlabs.wait_for_change()
    except StreamlabsGone:
        if was_shown:
            _switch(client, False)
    finally:
        streamlabs.close()


def _switch(client: LiveClient, on: bool) -> None:
    try:
        if on:
            client.start()
            client.show(True)
        elif client.is_running():
            client.quit()
    except AppError:
        logger.exception("The live character could not be switched %s", "on" if on else "off")


def _end_when_told(held: socket.socket) -> None:
    while True:
        line, _address = held.accept()
        with line, suppress(OSError):
            line.settimeout(1)
            if line.recv(len(STOP)) == STOP:
                os._exit(0)  # the other thread is waiting for Streamlabs
