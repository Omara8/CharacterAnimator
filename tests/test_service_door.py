"""The door of the live service: right and wrong requests, and who may come in at all."""

import http.client
import json
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace

import pytest

from characteranimator.app.errors import AppError
from characteranimator.service.client import (
    HOST,
    PORT,
    VOICE_PAGE,
    CharacterName,
    Listening,
    LiveChoices,
    LiveClient,
    LiveState,
    NotRunning,
    Pixels,
    Watching,
)
from characteranimator.service.door import LONGEST_WISH, QUESTIONS, Door, json_reply

STATE = LiveState("ada", "calm", Listening("microphone", "Desk"), "green", True, 30, "")
WATCHING = replace(STATE, watching=Watching("webcam", "Cam é"), sees_face=True)
CHOICES = LiveChoices(
    ("wave",), ("calm", "happy"), (CharacterName("ada", "Ada"),), ("Desk",), ("Cam",)
)


class FakeControls:
    """Notes what it is asked for."""

    def __init__(self):
        self.asked, self.now, self.jpeg = [], STATE, None
        self.pixels = None

    def state(self):
        return self.now

    def choices(self):
        return CHOICES

    def play(self, move):
        if move == "moonwalk":
            raise AppError("There is no move called 'moonwalk'", "Choose another")
        if move == "slow":
            raise TimeoutError
        if move == "broken":
            raise KeyError("inside")
        self.asked.append(("move", move))

    def set_mood(self, mood):
        self.asked.append(("mood", mood))

    def use_character(self, character_id):
        self.asked.append(("character", character_id))

    def listen(self, to, name):
        self.asked.append(("listen", to, name))

    def use_preset(self, preset_id):
        self.asked.append(("preset", preset_id))

    def mute(self, muted):
        self.asked.append(("mute", muted))

    def voice(self):
        yield from (b"one", b"two")

    def watch(self, to, name):
        self.asked.append(("watch", to, name))

    def follow_face(self, mirror, strength):
        self.asked.append(("follow", mirror, strength))

    def look_straight(self):
        self.asked.append(("straight",))

    def change_view(self, /, **changes):
        self.asked.append(("view", changes))

    def camera_picture(self):
        return self.jpeg

    def preview(self):
        return self.pixels

    def set_ground(self, name):
        self.asked.append(("ground", name))

    def show(self, shown):
        self.asked.append(("show", shown))

    def quit(self):
        self.asked.append(("quit",))


@pytest.fixture(scope="module")
def shared_controls():
    return FakeControls()


@pytest.fixture
def controls(shared_controls):
    shared_controls.asked.clear()
    return shared_controls


@pytest.fixture(scope="module")
def door(shared_controls):
    """One for all tests: closing it takes half a second."""
    door = Door(shared_controls, port=0)
    yield door
    door.close()


@pytest.fixture
def client(door):
    return LiveClient(door.port)


def ask(door, method: str, path: str, body=None, headers=None) -> tuple[int, dict]:
    connection = http.client.HTTPConnection(HOST, door.port, timeout=10)
    connection.request(method, path, body, headers or {})
    response = connection.getresponse()
    answer = json.loads(response.read())
    connection.close()
    return response.status, answer


def ask_raw(door, request: bytes) -> bytes:
    with socket.create_connection((HOST, door.port), 10) as line:
        line.sendall(request)
        answer = b""
        while piece := line.recv(4096):
            answer += piece
    return answer


def test_the_client_and_the_door_understand_each_other(client, controls):
    assert client.is_running()
    assert client.state() == STATE
    assert client.choices() == CHOICES
    client.play("wave")
    client.set_mood("happy")
    client.use_character("ada")
    client.listen("microphone")
    client.listen("recording", "folder/voice é.wav")
    client.set_ground("clear")
    client.show(False)
    client.watch("phone", "back")
    client.watch("nothing")
    client.follow_face(False, 1.5)
    client.look_straight()
    client.change_view(camera_angle=30, microphone=True)
    client.use_preset("giant")
    client.mute(True)
    assert controls.asked == [
        ("move", "wave"),
        ("mood", "happy"),
        ("character", "ada"),
        ("listen", "microphone", None),
        ("listen", "recording", "folder/voice é.wav"),
        ("ground", "clear"),
        ("show", False),
        ("watch", "phone", "back"),
        ("watch", "nothing", None),
        ("follow", False, 1.5),
        ("straight",),
        ("view", {"camera_angle": 30, "microphone": True}),
        ("preset", "giant"),
        ("mute", True),
    ]


def test_the_client_learns_what_the_camera_sees(client, controls, monkeypatch):
    assert client.camera_picture() is None
    monkeypatch.setattr(controls, "now", WATCHING)
    monkeypatch.setattr(controls, "jpeg", b"\xff\xd8 a face")
    assert client.state() == WATCHING
    assert client.camera_picture() == b"\xff\xd8 a face"


def test_the_client_gets_a_picture_of_the_character(client, controls, monkeypatch):
    assert client.preview() is None
    picture = Pixels(2, 1, bytes(range(8)))
    monkeypatch.setattr(controls, "pixels", picture)
    assert client.preview() == picture


def test_a_picture_that_is_not_complete_is_refused(client, controls, monkeypatch):
    monkeypatch.setattr(controls, "pixels", Pixels(2, 2, bytes(8)))
    with pytest.raises(AppError):
        client.preview()


def test_the_reason_why_there_is_no_picture_is_passed_on(client, controls, monkeypatch):
    def refuse():
        raise AppError("The graphics card is lost", "Start again")

    monkeypatch.setattr(controls, "preview", refuse)
    with pytest.raises(AppError, match="The graphics card is lost"):
        client.preview()


def test_the_view_in_use_is_told_and_an_empty_change_is_refused(client, controls, monkeypatch):
    now = replace(STATE, view={"body": "full", "camera_angle": 30})
    monkeypatch.setattr(controls, "now", now)
    assert client.state() == now
    with pytest.raises(AppError, match="what to change"):
        client.change_view()


def test_an_older_service_that_knows_no_camera_is_understood(client, monkeypatch):
    state, choices = asdict(STATE), asdict(CHOICES)
    del state["watching"], state["sees_face"], state["view"], choices["webcams"]
    monkeypatch.setitem(QUESTIONS, "/state", lambda _controls: json_reply(state))
    monkeypatch.setitem(QUESTIONS, "/choices", lambda _controls: json_reply(choices))
    assert client.state() == STATE
    assert client.choices() == replace(CHOICES, webcams=())


def test_a_refused_wish_reaches_the_caller_in_plain_words(client):
    with pytest.raises(AppError, match="moonwalk") as refused:
        client.play("moonwalk")
    assert refused.value.fix == "Choose another"


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/move", b"{not json"),
        ("/move", b"\xff\xfe"),
        ("/move", b"[" * 60000),
        ("/move", b"[1, 2]"),
        ("/move", b""),
        ("/move", b'{"name": 5}'),
        ("/move", b'{"name": ""}'),
        ("/move", b'{"name": "moonwalk"}'),
        ("/character", b'{"name": "ada"}'),
        ("/listen", b'{"to": "microphone", "name": []}'),
        ("/show", b'{"shown": "yes"}'),
        ("/show", b'{"shown": 1}'),
        ("/preset", b"{}"),
        ("/mute", b'{"muted": "yes"}'),
        ("/watch", b'{"name": "Cam"}'),
        ("/follow", b'{"mirror": true}'),
        ("/follow", b'{"mirror": true, "strength": true}'),
        ("/follow", b'{"mirror": 1, "strength": 1.0}'),
    ],
)
def test_wrong_input_is_refused_with_a_reason_and_a_fix(door, controls, path, body):
    status, answer = ask(door, "POST", path, body)
    assert status == 400
    assert answer["error"] and answer["fix"]
    assert not controls.asked


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("GET", "/", 404),
        ("GET", "/../config.yaml", 404),
        ("POST", "/dance", 404),
        ("GET", "/move", 405),
        ("GET", "/quit", 405),
        ("GET", "/watch", 405),
        ("POST", "/picture", 405),
        ("POST", "/state", 405),
        ("DELETE", "/state", 501),
    ],
)
def test_unknown_places_and_methods_are_refused_as_json(door, controls, method, path, status):
    answered, answer = ask(door, method, path)
    assert answered == status
    assert answer["error"] and answer["fix"]
    assert not controls.asked


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://example.com"},
        {"Origin": "null"},
        {"Origin": "http://127.0.0.1:39170"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
        {"Host": "example.com"},
        {"Host": "127.0.0.1.example.com:39170"},
        {"Host": ""},
    ],
)
@pytest.mark.parametrize(
    ("method", "path"), [("GET", "/state"), ("GET", "/voice/sound"), ("POST", "/quit")]
)
def test_web_pages_cannot_come_in(door, controls, headers, method, path):
    assert ask(door, method, path, headers=headers)[0] == 403
    assert not controls.asked


def test_the_voice_goes_on_until_it_ends_and_has_no_length(door):
    request = b"GET /voice/sound HTTP/1.1\r\nHost: localhost\r\nSec-Fetch-Site: same-origin\r\n\r\n"
    head, _, sound = ask_raw(door, request).partition(b"\r\n\r\n")
    assert b" 200 " in head and b"Content-Length" not in head
    assert sound == b"onetwo"


def test_the_page_with_the_voice_may_be_opened_from_a_file(door):
    request = b"GET /voice HTTP/1.1\r\nHost: localhost\r\nSec-Fetch-Site: cross-site\r\n\r\n"
    head, _, page = ask_raw(door, request).partition(b"\r\n\r\n")
    assert b"text/html" in head
    assert page == VOICE_PAGE.read_bytes()


def test_the_page_with_the_voice_knows_where_the_service_is():
    assert f"http://{HOST}:{PORT}/voice" in VOICE_PAGE.read_text(encoding="utf-8")


def test_two_hosts_or_none_are_refused(door):
    assert b" 403 " in ask_raw(door, b"GET /state HTTP/1.0\r\n\r\n")
    two = b"GET /state HTTP/1.1\r\nHost: localhost\r\nHost: example.com\r\n\r\n"
    assert b" 403 " in ask_raw(door, two)


def test_this_pc_may_be_called_localhost(door):
    assert ask(door, "GET", "/state", headers={"Host": f"LOCALHOST:{door.port}"})[0] == 200


def test_a_huge_body_is_refused_and_the_door_stays_open(door, client):
    status, answer = ask(door, "POST", "/move", b"x" * (LONGEST_WISH * 40))
    assert status == 413 and answer["error"]
    assert client.is_running()


@pytest.mark.parametrize("length", [b"-5", b"many", b"1e3", b"\xb2"])
def test_a_body_of_unclear_length_is_refused(door, length):
    request = b"POST /move HTTP/1.1\r\nHost: localhost\r\nContent-Length: " + length
    assert b" 411 " in ask_raw(door, request + b"\r\n\r\n")


def test_what_goes_wrong_inside_is_told_and_does_no_harm(door, client):
    assert ask(door, "POST", "/move", b'{"name": "slow"}')[0] == 503
    assert ask(door, "POST", "/move", b'{"name": "broken"}')[0] == 500
    assert client.is_running()


def test_many_callers_at_once_all_get_an_answer(client, controls):
    with ThreadPoolExecutor(60) as callers:
        states = list(callers.map(lambda _: client.state(), range(300)))
        list(callers.map(client.play, ["wave"] * 300))
    assert states == [STATE] * 300
    assert controls.asked == [("move", "wave")] * 300


def test_a_silent_caller_does_not_hold_up_the_others(door, client):
    with socket.create_connection((HOST, door.port)):
        assert client.is_running()


def test_quitting_is_answered_first(door, controls):
    assert ask(door, "POST", "/quit") == (200, {})
    end = time.monotonic() + 5
    while not controls.asked and time.monotonic() < end:  # the wish comes after the answer
        time.sleep(0.01)
    assert controls.asked == [("quit",)]


def test_two_services_cannot_share_the_port(door, controls):
    with pytest.raises(AppError, match="Another program uses port"):
        Door(controls, door.port)


def test_the_port_is_free_again_at_once(controls):
    door = Door(controls, port=0)
    port = door.port
    assert LiveClient(port).is_running()
    door.close()
    assert not LiveClient(port).is_running()
    Door(controls, port).close()


def test_nobody_there_is_said_plainly():
    with socket.socket() as unused:
        unused.bind((HOST, 0))
        port = unused.getsockname()[1]
        client = LiveClient(port)
        assert not client.is_running()
        with pytest.raises(NotRunning, match="not running"):
            client.play("wave")


@pytest.mark.parametrize("words", [b"", b"SSH-2.0-other\r\n", b"HTTP/1.0 200 OK\r\n\r\n[]"])
def test_another_program_on_the_port_is_not_taken_for_the_service(words):
    def answer(listening: socket.socket) -> None:
        while True:
            try:
                line, _ = listening.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with line:
                line.recv(4096)
                line.sendall(words)

    started = []
    with ThreadPoolExecutor(1) as other, socket.create_server((HOST, 0)) as listening:
        listening.settimeout(0.05)  # Linux does not wake a thread that waits on a closed socket
        other.submit(answer, listening)
        client = LiveClient(listening.getsockname()[1], started.append)
        assert not client.is_running()
        with pytest.raises(AppError, match="Another program uses port"):
            client.start()
        listening.close()
    assert not started


def test_starting_waits_until_the_door_is_open(controls):
    door = Door(controls, port=0)
    port = door.port
    door.close()
    opened = []
    client = LiveClient(port, lambda who: opened.append((who, Door(controls, port))))
    client.start("ada")
    client.start()  # already there
    assert [who for who, _ in opened] == ["ada"]
    opened[0][1].close()
