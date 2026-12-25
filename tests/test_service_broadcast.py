"""The picture of the live character, received the way Streamlabs does it."""

import sys
import time

import numpy as np
import pytest

from characteranimator.service import broadcast as broadcast_module
from characteranimator.service.broadcast import HEIGHT, WIDTH, Broadcast

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Spout is for Windows")
if sys.platform == "win32":
    import SpoutGL
RGBA = 0x1908
NAME = "CharacterAnimator under test"  # the real one may be on air


@pytest.fixture
def broadcast(graphics, monkeypatch):
    monkeypatch.setattr(broadcast_module, "SENDER", NAME)
    result = Broadcast()
    yield result
    result.stop()
    result.gpu.release()
    graphics.__enter__()


def received(broadcast) -> np.ndarray | None:
    """What another program gets while it is being sent, or nothing after a second."""
    receiver = SpoutGL.SpoutReceiver()
    receiver.setReceiverName(NAME)
    picture = np.zeros((HEIGHT, WIDTH, 4), "u1")
    good, end = 0, time.monotonic() + 3
    while good < 5 and time.monotonic() < end:
        with broadcast.gpu:
            broadcast.send()
            if receiver.receiveImage(picture, RGBA, False, 0) and not receiver.isUpdated():
                good += 1
    receiver.releaseReceiver()
    return picture if good == 5 else None


def test_others_receive_it_right_way_up_and_see_through(broadcast):
    broadcast.canvas.clear(0, 0, 0, 0)
    top_left = (0, HEIGHT - 100, 200, 100)  # OpenGL counts lines from below
    broadcast.canvas.clear(0.4, 0, 0, 0.4, viewport=top_left)
    picture = received(broadcast)
    assert tuple(picture[50, 50]) == (102, 0, 0, 102)
    assert tuple(picture[-50, 50]) == (0, 0, 0, 0)


def test_the_small_picture_is_right_way_up_and_leaves_the_large_one_alone(broadcast):
    broadcast.canvas.clear(0, 0, 0, 0)
    broadcast.canvas.clear(0.4, 0, 0, 0.4, viewport=(0, HEIGHT - 100, 200, 100))
    small = broadcast.small_picture()
    assert small.size == (WIDTH // 2, HEIGHT // 2)
    assert small.getpixel((25, 25)) == (102, 0, 0, 102)
    assert small.getpixel((25, HEIGHT // 2 - 25)) == (0, 0, 0, 0)
    assert small.convert("RGBA").getpixel((25, 25)) == (255, 0, 0, 102)
    assert tuple(received(broadcast)[50, 50]) == (102, 0, 0, 102)


def test_after_a_stop_it_can_be_sent_again(broadcast):
    broadcast.send()
    assert NAME in SpoutGL.SpoutReceiver().getSenderList()
    broadcast.stop()
    assert NAME not in SpoutGL.SpoutReceiver().getSenderList()
    assert received(broadcast) is not None
