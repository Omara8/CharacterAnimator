"""Stands in for the live service: it only remembers what it was asked for."""

from dataclasses import replace

from characteranimator.app.errors import AppError
from characteranimator.config import LiveViewSettings
from characteranimator.service.client import Listening, LiveState, NotRunning, Pixels, Watching

FRESH = LiveState(
    "someone else",
    "calm",
    Listening("nothing"),
    "clear",
    True,
    30.0,
    view=LiveViewSettings().model_dump(),
)


class FakeLive:
    def __init__(self):
        self.now: LiveState | None = None
        self.asked: list[tuple] = []
        self.picture: bytes | None = None  # what its camera sees
        self.character_picture: Pixels | None = None
        self.matched_angle = -40  # where its camera turns out to be
        self.refusal: AppError | None = None  # given to the next wish

    def start(self, character_id: str) -> None:
        self._note("start", character_id)
        self.now = self.now or replace(FRESH, character=character_id)

    def state(self) -> LiveState:
        if self.now is None:
            raise NotRunning
        return self.now

    def play(self, move: str) -> None:
        self._note("play", move)

    def set_mood(self, mood: str) -> None:
        self._change("mood", mood=mood)

    def use_character(self, character_id: str) -> None:
        self._change("character", character=character_id)

    def listen(self, to: str, name: str | None = None) -> None:
        self._change("listening", listening=Listening(to, name))

    def watch(self, to: str, name: str | None = None) -> None:
        self._change("watching", watching=Watching(to, name))

    def follow_face(self, mirror: bool, strength: float) -> None:
        self._note("follow_face", mirror, strength)

    def look_straight(self) -> None:
        self._note("look_straight")

    def change_view(self, **changes: object) -> None:
        self._note("change_view", changes)
        self.now = replace(self.now, view=self.now.view | changes)

    def match_camera(self) -> None:
        self._note("match_camera")
        self.now = replace(self.now, view=self.now.view | {"camera_angle": self.matched_angle})

    def camera_picture(self) -> bytes | None:
        self.state()  # refuses while it does not run
        return self.picture

    def preview(self) -> Pixels | None:
        self.state()
        return self.character_picture

    def set_ground(self, name: str) -> None:
        self._change("ground", ground=name)

    def show(self, shown: bool) -> None:
        self._change("shown", shown=shown)

    def quit(self) -> None:
        self._note("quit")
        self.now = None

    def _change(self, word: str, **new: object) -> None:
        self._note(word, *new.values())
        self.now = replace(self.now, **new)

    def _note(self, *asked: object) -> None:
        self.asked.append(asked)
        if self.refusal:
            refusal, self.refusal = self.refusal, None
            raise refusal
