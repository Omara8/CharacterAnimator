"""The face from a camera: head angles, turned pictures, FFmpeg's pictures and the process."""

import io
import math
import shutil
import socket
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from characteranimator.app.errors import AppError
from characteranimator.camera import looking, pictures, watcher
from characteranimator.camera.line import (
    HOST,
    KEY,
    PROBLEM,
    SEEN,
    Line,
    Orders,
    picture_message,
    seen_message,
)
from characteranimator.camera.looking import Looker
from characteranimator.camera.pictures import SIDE, Camera, Pictures, Shot, command
from characteranimator.camera.seen import FaceSeen
from characteranimator.camera.tracker import Upright, angles_of, face_seen
from characteranimator.camera.watcher import BODY_MODEL, HAND_MODEL, MODEL, Watcher

WEBCAM, PHONE = Camera("webcam", "Desk cam"), Camera("phone", "27183")


def face(at=0.0, tilt=0.0) -> FaceSeen:
    return FaceSeen(at, {"jawOpen": 0.5}, 0.1, 0.2, tilt)


def eventually(is_so) -> bool:
    end = time.monotonic() + 5
    while time.monotonic() < end:
        if is_so():
            return True
        time.sleep(0.01)
    return False


def placed(rotation: np.ndarray) -> np.ndarray:
    """With a size and a place, as MediaPipe gives it."""
    matrix = np.eye(4)
    matrix[:3, :3] = 1.3 * rotation
    matrix[:3, 3] = 4, -2, -45
    return matrix


def about(axis: int, angle: float) -> np.ndarray:
    """Right-handed, about x, y or z."""
    first, second = (axis + 1) % 3, (axis + 2) % 3
    matrix = np.eye(3)
    matrix[first, first] = matrix[second, second] = math.cos(angle)
    matrix[second, first], matrix[first, second] = math.sin(angle), -math.sin(angle)
    return matrix


def test_signs_of_the_head():
    """Each matrix is written out: its columns are where the face's right, up and front go."""
    c, s = math.cos(0.3), math.sin(0.3)
    nose_to_the_right_of_the_picture = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    nose_down = np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    top_to_the_right_of_the_picture = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
    assert angles_of(placed(np.eye(3))) == pytest.approx((0, 0, 0))
    assert angles_of(placed(nose_to_the_right_of_the_picture)) == pytest.approx((0.3, 0, 0))
    assert angles_of(placed(nose_down)) == pytest.approx((0, 0.3, 0))
    assert angles_of(placed(top_to_the_right_of_the_picture)) == pytest.approx((0, 0, 0.3))


@pytest.mark.parametrize("angles", [(0.5, -0.3, 0.2), (-0.7, 0.4, -0.6), (0.2, 0.1, 3.0)])
def test_angles_together(angles):
    turn, nod, tilt = angles
    matrix = placed(about(1, turn) @ about(0, nod) @ about(2, -tilt))
    assert angles_of(matrix) == pytest.approx(angles)


def test_what_mediapipe_gives():
    shapes = [
        SimpleNamespace(category_name="_neutral", score=0.9),
        SimpleNamespace(category_name="eyeBlinkLeft", score=np.float32(0.25)),
    ]
    found = SimpleNamespace(
        face_blendshapes=[shapes], facial_transformation_matrixes=[placed(np.eye(3))]
    )
    assert face_seen(found, 7.0).shapes == {"eyeBlinkLeft": 0.25}
    nobody = SimpleNamespace(face_blendshapes=[], facial_transformation_matrixes=[])
    assert face_seen(nobody, 7.0) is None


def standing(quarters_to_the_right: int) -> np.ndarray:
    """A picture with a white top, from a camera that stands turned."""
    pixels = np.zeros((8, 8, 3), np.uint8)
    pixels[0] = 255
    return np.rot90(pixels, -quarters_to_the_right)


@pytest.mark.parametrize("quarters", [0, 1, 2, 3])
def test_a_turned_camera_is_searched_for_and_kept(quarters):
    upright = Upright(lambda pixels, at: face(at) if pixels[0].min() == 255 else None)
    seen = [upright.look(standing(quarters), at / 10) for at in range(30)]
    assert seen[-10:] == [face(at / 10) for at in range(20, 30)]
    assert upright.quarters == quarters
    assert not upright.is_searching


@pytest.mark.parametrize("quarters", [1, 2, 3])
def test_a_face_found_on_its_side_corrects_the_turn(quarters):
    def find(pixels, at):
        """Finds every face, with the lean of its head as it is in the picture."""
        edges = [pixels[0], pixels[:, -1], pixels[-1], pixels[:, 0]]
        to_the_right = next(i for i, edge in enumerate(edges) if edge.min() == 255)
        return face(at, tilt=[0, math.pi / 2, math.pi, -math.pi / 2][to_the_right])

    upright = Upright(find)
    seen = [upright.look(standing(quarters), at / 10) for at in range(10)]
    assert seen[0] is None
    assert seen[-1] == face(0.9)
    assert upright.quarters == quarters


def test_commands_of_ffmpeg(tmp_path):
    webcam = command(tmp_path / "ffmpeg", WEBCAM, WEBCAM.modes[0])
    assert webcam[webcam.index("-i") + 1] == "video=Desk cam"
    assert webcam.index("-video_size") < webcam.index("-i")
    phone = command(tmp_path / "ffmpeg", PHONE, PHONE.modes[0])
    assert phone[phone.index("-i") + 1] == "tcp://127.0.0.1:27183"
    assert "dshow" not in phone


@pytest.fixture
def phone_stream():
    """The port of a stream like that of a phone: only its first picture is complete in itself."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("FFmpeg is not on PATH")
    source = ("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=2")
    writing = ("-c:v", "libx264", "-profile:v", "baseline", "-pix_fmt", "yuv420p", "-g", "300")
    quiet = ("-hide_banner", "-loglevel", "error")
    made = [ffmpeg, *quiet, *source, *writing, "-tune", "zerolatency", "-f", "h264", "pipe:1"]
    stream = subprocess.run(made, capture_output=True, check=True).stdout
    with socket.create_server((HOST, 0)) as door:

        def serve():
            visitor, _ = door.accept()
            with visitor:
                visitor.sendall(stream)

        threading.Thread(target=serve, daemon=True).start()
        yield ffmpeg, Camera("phone", str(door.getsockname()[1]))


def test_the_stream_of_a_phone_gives_pictures(phone_stream):
    seen = Pictures(*phone_stream, ())
    shot = seen.next(10)
    seen.close()
    assert shot is not None
    assert shot.pixels.std() > 10


STAND_IN = f"""
import sys
sys.stderr.write("  Stream #0:0: Video: mjpeg (MJPG / 0x47504A4D), yuvj422p, 1280x720, 30 fps\\n")
sys.stderr.write({{words!r}})
sys.stderr.flush()
for shade in {{shades}}:
    sys.stdout.buffer.write(bytes([shade]) * ({SIDE} * {SIDE} * 3))
"""


def ffmpeg_that(monkeypatch, shades=(), words=""):
    program = [sys.executable, "-c", STAND_IN.format(shades=list(shades), words=words)]
    monkeypatch.setattr(pictures, "command", lambda *_: program)


def test_only_the_newest_picture_is_kept(monkeypatch, tmp_path):
    ffmpeg_that(monkeypatch, shades=(10, 20, 200))
    stream = Pictures(tmp_path, WEBCAM, ())
    assert eventually(lambda: stream.has_ended)
    shot = stream.next(0)
    assert shot.pixels.shape == (SIDE, SIDE, 3)
    assert shot.pixels.min() == 200
    assert stream.next(0) is None
    assert Image.open(io.BytesIO(stream.small_jpeg(shot, 0))).size == (320, 180)
    assert Image.open(io.BytesIO(stream.small_jpeg(shot, 1))).size == (180, 320)
    stream.close()


@pytest.mark.parametrize(
    ("words", "told"),
    [
        ("Could not find video device with name [Desk cam]", "not found"),
        ("Could not run graph (sometimes caused by a device already in use)", "in use by"),
        ("Something else", "gives no picture"),
    ],
)
def test_why_a_webcam_gives_nothing(monkeypatch, tmp_path, words, told):
    ffmpeg_that(monkeypatch, words=words)
    stream = Pictures(tmp_path, WEBCAM, ())
    assert eventually(lambda: stream.has_ended)
    assert told in stream.problem
    stream.close()


class FakePictures:
    """Refuses every mode but the last, which gives one picture."""

    opened: list

    def __init__(self, _ffmpeg, camera, mode):
        self.opened.append(mode)
        self.refused_mode = mode != camera.modes[-1]
        self._shots = [] if self.refused_mode else [Shot(1.0, np.zeros((8, 8, 3), np.uint8))]
        self.has_ended = True
        self.problem = "It is gone"

    def next(self, _patience):
        return self._shots.pop() if self._shots else None

    def small_jpeg(self, _shot, _quarters):
        return b"jpeg"

    def close(self):
        pass


def looker(monkeypatch, tmp_path, camera) -> tuple[Looker, list, list]:
    """With the messages it sends and the modes it opens."""
    sent, opened = [], []
    monkeypatch.setattr(FakePictures, "opened", opened, raising=False)
    monkeypatch.setattr(looking, "Pictures", FakePictures)
    line = SimpleNamespace(send=sent.append)
    orders = Orders(camera, *[tmp_path] * 5)
    return (
        Looker(line, orders, Upright(lambda _pixels, at: face(at)), lambda *_: None),
        sent,
        opened,
    )


def test_a_webcam_is_asked_for_other_sizes(monkeypatch, tmp_path):
    one, sent, opened = looker(monkeypatch, tmp_path, WEBCAM)
    one.watch_once()
    assert opened == list(WEBCAM.modes)
    assert sent == [
        {PROBLEM: ""},
        seen_message(face(1.0)),
        picture_message(b"jpeg"),
        {PROBLEM: "It is gone"},
    ]


def test_a_phone_is_opened_only_once(monkeypatch, tmp_path):
    one, sent, opened = looker(monkeypatch, tmp_path, PHONE)
    one.run()
    assert len(opened) == 1
    assert sent[-1] == {PROBLEM: "It is gone"}


class FakeProcess:
    """Stands in for the process that watches: a thread that talks over a real socket."""

    def __init__(self, port, key, act):
        self.orders = None
        self.was_hung_up = threading.Event()
        self._act = act
        self._thread = threading.Thread(target=self._run, args=(port, key), daemon=True)
        self._thread.start()

    def _run(self, port, key):
        line = Line(socket.create_connection((HOST, port), 5))
        line.send({KEY: key})
        message = line.receive()
        if message is None:
            return
        self.orders = Orders.read(message)
        self._act(line)
        line.close()
        self.was_hung_up.set()

    def poll(self):
        return None if self._thread.is_alive() else 0

    def wait(self, timeout):
        self._thread.join(timeout)

    def kill(self):
        pass


@pytest.fixture
def started(monkeypatch, tmp_path):
    """Gives a function that starts a Watcher, whose processes do `act`."""
    (tmp_path / "mediapipe-face" / "helper").mkdir(parents=True)
    for name in (MODEL, BODY_MODEL, HAND_MODEL):
        (tmp_path / "mediapipe-face" / name).touch()
    monkeypatch.setattr(watcher, "AGAIN_AFTER_S", 0.05)
    watchers = []

    def start(camera, act):
        processes = []

        def start_looking(port, key):
            processes.append(FakeProcess(port, key, act))
            return processes[-1]

        monkeypatch.setattr(watcher, "start_looking", start_looking)
        one = Watcher(tmp_path, sys.executable)
        watchers.append(one)
        one.start(camera)
        return one, processes

    yield start
    for one in watchers:
        one.stop()


def until_hung_up(line):
    assert line.receive() is None


def test_the_watcher_keeps_the_newest_face(started):
    now = time.monotonic()

    def act(line):
        line.send(seen_message(face(now + 60)))
        line.send(picture_message(b"jpeg"))
        until_hung_up(line)

    one, processes = started(WEBCAM, act)
    assert eventually(lambda: one.picture == b"jpeg")
    assert one.seen == face(now + 60)
    assert one.problem == ""
    assert processes[0].orders.camera == WEBCAM
    one.stop()
    assert processes[0].was_hung_up.wait(5)
    assert (one.seen, one.picture, one.problem) == (None, None, "")


def test_an_old_face_is_no_face(started):
    def act(line):
        line.send(seen_message(face(time.monotonic() - 1)))
        line.send(picture_message(b"jpeg"))
        until_hung_up(line)

    one, _ = started(WEBCAM, act)
    assert eventually(lambda: one.picture)
    assert one.seen is None


def test_a_webcam_process_that_ends_is_replaced(started):
    one, processes = started(WEBCAM, lambda _line: None)
    assert eventually(lambda: len(processes) > 1)
    assert one.problem == watcher.STOPPED


def test_a_lost_phone_waits_for_a_new_port(started):
    one, processes = started(PHONE, lambda line: line.send({PROBLEM: "No picture"}))
    assert processes[0].was_hung_up.wait(5)
    time.sleep(0.3)
    assert len(processes) == 1
    assert one.problem == "No picture"


def test_a_stranger_is_sent_away(monkeypatch, started):
    keys = iter(["wrong"])
    real = FakeProcess._run

    def knock_first(self, port, key):
        stranger = Line(socket.create_connection((HOST, port), 5))
        stranger.send({KEY: next(keys)})
        stranger.send({SEEN: {}})
        with pytest.raises((OSError, AssertionError)):
            assert stranger.receive() is not None
        stranger.close()
        real(self, port, key)

    monkeypatch.setattr(FakeProcess, "_run", knock_first)

    def act(line):
        line.send(picture_message(b"jpeg"))
        until_hung_up(line)

    one, _ = started(WEBCAM, act)
    assert eventually(lambda: one.picture == b"jpeg")


def test_missing_parts_are_named(tmp_path):
    with pytest.raises(AppError, match="Camera tracking"):
        Watcher(tmp_path, sys.executable).start(WEBCAM)
    with pytest.raises(AppError, match="FFmpeg"):
        Watcher(tmp_path, tmp_path / "ffmpeg.exe").start(WEBCAM)
