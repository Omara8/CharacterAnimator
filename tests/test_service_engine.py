"""The live character as a service, without another program that receives it or a real sound."""

import threading
import time

import numpy as np
import pytest
from PIL import Image
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.camera.seen import FaceSeen
from characteranimator.character_kind import MODEL_FILE, RIG_FILE, CharacterKind
from characteranimator.config import LiveViewSettings
from characteranimator.live.hearing import SILENCE
from characteranimator.live.pace import FPS
from characteranimator.live.words import LiveWords
from characteranimator.performance.moods import MOODS
from characteranimator.service import engine as engine_module
from characteranimator.service.client import CharacterName, Listening, Pixels, Watching
from characteranimator.service.controls import LiveControls
from characteranimator.service.engine import LiveEngine
from characteranimator.service.eyes import NO_CAMERA, UsualCamera
from characteranimator.service.usual_character import usual_character
from people import Animation, Person, write_person

WIDTH, HEIGHT = 480, 270  # small, for computers that draw on the processor
SHADOW_SIZE = 512


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QGuiApplication.instance() or QApplication([])


class MadeUpBroadcast:
    """Has a canvas like the real one, but nobody receives it."""

    def __init__(self, gpu):
        self.gpu, self.canvas = gpu, gpu.simple_framebuffer((WIDTH, HEIGHT), 4)
        self.pictures, self.is_on_air = 0, False

    def send(self) -> None:
        self.pictures, self.is_on_air = self.pictures + 1, True

    def small_picture(self) -> Image.Image:
        return Image.new("RGBa", (2, 1), (102, 0, 0, 102))

    def stop(self) -> None:
        self.is_on_air = False


class MadeUpSound(QObject):
    heard = Signal(int, object)
    ended = Signal(str)

    def __init__(self, name, parent):
        super().__init__(parent)
        self.name, self.is_on = name, False

    def start(self) -> None:
        if self.name == "Unplugged":
            raise AppError("Unplugged is not connected", "Connect it")
        self.is_on = True

    def stop(self) -> None:
        self.is_on = False


class MadeUpEar:
    """Reads the same text in everything it hears."""

    def __init__(self):
        self.text, self.is_awake = "", False

    def wake(self) -> None:
        self.is_awake = True

    def hear(self, _rate: int, _samples: np.ndarray) -> str:
        return self.text

    def sleep(self) -> None:
        self.is_awake = False


class MadeUpEyes:
    """Notes what to watch. The face is put there by the test."""

    def __init__(self):
        self.watching, self.seen, self.picture, self.problem = NO_CAMERA, None, None, ""

    def watch(self, watching) -> None:
        self.watching = watching

    def close(self) -> None:
        self.watching = NO_CAMERA


@pytest.fixture
def eyes():
    return MadeUpEyes()


@pytest.fixture
def ear():
    return MadeUpEar()


@pytest.fixture
def characters(tmp_path):
    library = CharacterLibrary(tmp_path / "puppets", {CharacterKind.MODEL: lambda _file: []})
    library.add_model(write_person(tmp_path / "ada.glb", Person()))
    (library.get("ada").folder.parent / "flat").mkdir()
    (library.get("ada").folder.parent / "flat" / RIG_FILE).write_text("{}")
    return library


@pytest.fixture
def broadcast(gpu):
    return MadeUpBroadcast(gpu)


@pytest.fixture
def engine(broadcast, characters, ear, eyes, monkeypatch):
    monkeypatch.setattr(engine_module, "WIDTH", WIDTH)
    monkeypatch.setattr(engine_module, "HEIGHT", HEIGHT)
    monkeypatch.setattr(engine_module, "SHADOW_SIZE", SHADOW_SIZE)
    monkeypatch.setattr(engine_module, "MicrophoneSound", MadeUpSound)
    monkeypatch.setattr(engine_module, "RecordingSound", MadeUpSound)
    monkeypatch.setattr(engine_module, "microphone_names", lambda: ["Headset", "Desk"])
    monkeypatch.setattr(engine_module, "webcam_names", lambda: ["Cam", "Other cam"])
    engine = LiveEngine(broadcast, characters, LiveWords(ear, FPS), eyes)
    yield engine
    engine.quit()


@pytest.fixture
def live(engine):
    engine.begin(lambda: "ada", lambda: "Headset")
    return engine


def bring_on(engine: LiveEngine, character_id: str) -> None:
    engine.bring_on(engine.load(character_id))


def wait_for(happened, seconds: float = 20) -> None:
    end = time.monotonic() + seconds
    while not happened():
        assert time.monotonic() < end, "it never happened"
        QTest.qWait(5)


def picture(broadcast) -> np.ndarray:
    pixels = np.frombuffer(broadcast.canvas.read(components=4), "u1")
    return pixels.reshape(HEIGHT, WIDTH, 4)


def test_the_character_comes_on_with_no_background_and_keeps_moving(live, broadcast):
    assert broadcast.is_on_air
    wait_for(lambda: broadcast.pictures > 3)
    before = picture(broadcast)
    assert tuple(before[-1, 0]) == (0, 0, 0, 0)
    assert (before[..., 3] == 255).any()  # someone is there
    count = broadcast.pictures
    wait_for(lambda: broadcast.pictures > count + 3)
    assert (picture(broadcast) != before).any()
    assert live.state.character == "ada"
    assert live.state.problem == ""


def test_it_listens_to_the_microphone_from_the_start(live):
    assert live.state.listening == Listening("microphone", "Headset")


def test_without_its_microphone_it_still_comes_on_and_says_why(engine):
    engine.begin(lambda: "ada", lambda: "Unplugged")
    assert engine.state.character == "ada"
    assert engine.state.listening == Listening("nothing")
    assert "Unplugged is not connected" in engine.state.problem


def test_the_ground_can_be_green(live, broadcast):
    live.set_ground("green")
    count = broadcast.pictures
    wait_for(lambda: broadcast.pictures > count + 1)
    assert tuple(picture(broadcast)[-1, 0]) == (0, 255, 0, 255)
    assert live.state.ground == "green"
    with pytest.raises(AppError, match="purple"):
        live.set_ground("purple")


def test_the_view_changes_only_where_asked_and_stays_for_the_next_character(live):
    live.change_view({"camera_angle": 30, "body": "full"})
    live.change_view({"looks_at": "screen"})
    view = live.state.view
    assert (view["camera_angle"], view["body"], view["looks_at"]) == (30, "full", "screen")
    for wrong in ({"camera_angle": 500}, {"body": "legs"}, {"hat": True}):
        with pytest.raises(AppError):
            live.change_view(wrong)
    assert live.state.view == view
    bring_on(live, "ada")
    performer = live._on_stage.performer
    performer.act(SILENCE)
    assert performer._camera.angle == pytest.approx(np.radians(30))


def test_the_view_from_the_settings_is_used_from_the_start(engine):
    view = LiveViewSettings(camera_angle=-40)
    engine.begin(lambda: "ada", lambda: "Headset", find_view=lambda: view)
    assert engine.state.view == view.model_dump()


def test_the_angle_of_the_users_camera_is_taken_over(live, eyes, monkeypatch):
    with pytest.raises(AppError, match="does not see a face"):
        live.match_camera()
    eyes.seen = FaceSeen(0.0, {}, 0.5, 0.0, 0.0)
    performer = type(live._on_stage.performer)
    monkeypatch.setattr(performer, "camera_angle", None)
    with pytest.raises(AppError, match="long enough"):
        live.match_camera()
    monkeypatch.setattr(performer, "camera_angle", 0.5)
    live.match_camera()
    assert live.state.view["camera_angle"] == 29
    monkeypatch.setattr(performer, "camera_angle", -2.0)
    live.match_camera()
    assert live.state.view["camera_angle"] == -70


def test_while_hidden_nothing_is_heard_or_drawn(live, broadcast):
    live.listen("microphone", "Desk")
    sound = live._sound
    live.show(False)
    count = broadcast.pictures
    QTest.qWait(150)
    assert broadcast.pictures == count
    assert not sound.is_on and not broadcast.is_on_air
    assert live.state.pictures_per_second == 0 and not live.state.shown
    assert live.state.listening == Listening("microphone", "Desk")
    live.show(True)
    wait_for(lambda: broadcast.pictures > count + 2)
    assert live._sound.is_on and broadcast.is_on_air


def test_wishes_are_carried_out_or_refused(live):
    live.play("wave")
    assert live._on_stage.performer._moves.is_busy(live._on_stage.performer.time + 0.1)
    live.set_mood("happy")
    assert live.state.mood == "happy"
    with pytest.raises(AppError, match="moonwalk"):
        live.play("moonwalk")
    with pytest.raises(AppError, match="hangry"):
        live.set_mood("hangry")
    assert live.state.mood == "happy"


def test_every_choice_is_listed(engine):
    choices = engine.choices()
    assert "wave" in choices.moves
    assert choices.moods == MOODS
    assert choices.characters == (CharacterName("ada", "ada"),)  # the 2D puppet cannot go live
    assert choices.microphones == ("Headset", "Desk")
    assert choices.webcams == ("Cam", "Other cam")


@pytest.mark.parametrize("missing", ["nobody", "flat"])
def test_a_character_that_cannot_come_on_leaves_the_other_one_there(live, missing):
    with pytest.raises(AppError):
        bring_on(live, missing)
    assert live.state.character == "ada"
    assert live.state.problem == ""


def test_a_damaged_character_is_refused_in_plain_words(live, characters):
    (characters.get("ada").folder / MODEL_FILE).write_bytes(b"not a model")
    with pytest.raises(AppError, match="not a GLB file"):
        bring_on(live, "ada")


def test_a_start_without_the_character_says_so_and_goes_on(engine, broadcast):
    engine.begin(lambda: "nobody", lambda: "Headset")
    assert engine.state.character is None
    assert "nobody" in engine.state.problem
    wait_for(lambda: broadcast.pictures > 2)
    with pytest.raises(AppError, match="no character on stage"):
        engine.play("wave")
    bring_on(engine, "ada")
    assert engine.state.problem == ""


def test_a_missing_microphone_is_a_problem_until_another_is_chosen(live):
    with pytest.raises(AppError):
        live.listen("microphone", "Unplugged")
    assert "Unplugged is not connected" in live.state.problem
    assert live.state.listening == Listening("nothing")
    live.listen("microphone", None)
    assert live.state.problem == ""
    assert live.state.listening == Listening("microphone", None)


def test_only_one_sound_is_heard_at_a_time(live, tmp_path):
    live.listen("microphone", "Desk")
    microphone = live._sound
    live.listen("recording", str(tmp_path / "voice.wav"))
    assert not microphone.is_on and live._sound.is_on
    live._sound.ended.emit("")
    assert live.state.listening == Listening("nothing") and live.state.problem == ""


def test_a_microphone_that_is_pulled_out_says_so(live):
    live.listen("microphone", "Desk")
    live._sound.ended.emit("The microphone stopped")
    assert live.state.listening == Listening("nothing")
    assert live.state.problem == "The microphone stopped."


@pytest.mark.parametrize(
    ("to", "name"), [("radio", None), ("recording", None), ("recording", "a.wav")]
)
def test_it_must_be_clear_what_to_listen_to(live, to, name):
    with pytest.raises(AppError):
        live.listen(to, name)


def test_a_fault_while_drawing_does_not_end_the_service(live, broadcast, monkeypatch):
    monkeypatch.setattr(live._on_stage.view, "draw", lambda *_, **__: 1 / 0)
    wait_for(lambda: live.state.character is None)
    assert "stopped" in live.state.problem
    count = broadcast.pictures
    wait_for(lambda: broadcast.pictures > count + 2)


def test_quitting_is_the_end(live, broadcast):
    left = []
    live.leaving.connect(lambda: left.append(True))
    live.quit()
    assert left and live.state.character is None and not broadcast.is_on_air
    count = broadcast.pictures
    QTest.qWait(100)
    assert broadcast.pictures == count


def test_wishes_from_another_thread_are_done_in_this_one(live):
    controls, done = LiveControls(live), []

    def work() -> None:
        controls.set_mood("angry")
        try:
            controls.play("moonwalk")
        except AppError as error:
            done.append(str(error))

    worker = threading.Thread(target=work)
    worker.start()
    wait_for(lambda: done)
    worker.join()
    assert live.state.mood == "angry"
    assert "moonwalk" in done[0]


def test_the_preview_is_see_through_while_the_character_is_shown(live):
    controls, got = LiveControls(live), []

    def preview() -> Pixels | None:
        worker = threading.Thread(target=lambda: got.append(controls.preview()))
        worker.start()
        count = len(got)
        wait_for(lambda: len(got) > count)
        worker.join()
        return got[-1]

    assert preview() == Pixels(2, 1, bytes((102, 0, 0, 102) * 2))
    live.show(False)
    assert preview() is None


def test_the_one_on_stage_goes_on_while_another_is_loaded(live, broadcast, characters, monkeypatch):
    characters.add_model(characters.get("ada").folder / MODEL_FILE, "zoe")
    load, drawn = live.load, []

    def slowly(character_id):
        """Loading ends when enough pictures came meanwhile, or never did."""
        before, end = broadcast.pictures, time.monotonic() + 10
        while broadcast.pictures <= before + 5 and time.monotonic() < end:
            time.sleep(0.01)
        drawn.append(broadcast.pictures - before)
        return load(character_id)

    monkeypatch.setattr(live, "load", slowly)
    worker = threading.Thread(target=LiveControls(live).use_character, args=("zoe",))
    live.set_mood("happy")
    worker.start()
    wait_for(lambda: live.state.character == "zoe")
    worker.join()
    assert drawn[0] > 5
    assert live._on_stage.performer._mood == "happy"


def test_the_character_from_the_settings_comes_first(tmp_path, characters):
    characters.add_model(write_person(tmp_path / "zoe.glb", Person()))
    settings = SettingsStore(tmp_path / "config.yaml")
    assert usual_character(settings, characters) == "ada"
    settings.change("puppet", "zoe")
    assert usual_character(settings, characters) == "zoe"
    settings.change("puppet", "flat")
    assert usual_character(settings, characters) == "ada"
    settings.change("puppet", "gone")
    with pytest.raises(AppError, match="gone"):
        usual_character(settings, characters)


def test_without_any_3d_character_it_says_what_to_do(tmp_path):
    empty = CharacterLibrary(tmp_path / "none", {})
    with pytest.raises(AppError, match="no 3D character"):
        usual_character(SettingsStore(tmp_path / "config.yaml"), empty)


def test_what_is_said_reaches_the_character(live, ear):
    ear.text = "No, no."
    wait_for(lambda: ear.is_awake)
    voice = 0.3 * np.sin(np.arange(1600) * 0.1)
    performer = live._on_stage.performer

    def acts_it_out() -> bool:
        live._sound.heard.emit(16000, voice)
        return performer._moves.is_busy(performer.time)

    wait_for(acts_it_out)


def test_words_are_only_understood_while_there_is_something_to_hear(live, ear):
    wait_for(lambda: ear.is_awake)
    live.show(False)
    wait_for(lambda: not ear.is_awake)
    live.show(True)
    wait_for(lambda: ear.is_awake)
    live.listen("nothing", None)
    wait_for(lambda: not ear.is_awake)


def test_the_animations_of_the_character_on_stage_can_be_played(live, characters, tmp_path):
    nod = Animation((0.0, 1.0), {"Head": np.array([[0, 0, 0, 1.0], [0.6, 0, 0, 0.8]])})
    bow = {"Big_Bow": nod, "Wave": nod}
    characters.add_model(write_person(tmp_path / "bob.glb", Person(), bow))
    with pytest.raises(AppError, match="big bow"):
        live.play("big bow")
    bring_on(live, "bob")
    moves = live.choices().moves
    assert moves[:2] == ("big bow", "wave") and moves.count("wave") == 1
    live.play("big bow")
    bring_on(live, "ada")
    assert "big bow" not in live.choices().moves


def test_the_camera_from_the_settings_is_used_from_the_start(engine, eyes):
    usual = UsualCamera(Watching("webcam"), mirror=False, strength=1.5)
    engine.begin(lambda: "ada", lambda: "Headset", lambda: usual)
    assert engine.state.watching == eyes.watching == Watching("webcam", "Cam")
    assert (engine._mirror, engine._strength) == (False, 1.5)


def test_without_its_webcam_it_still_comes_on_and_says_why(engine, monkeypatch):
    monkeypatch.setattr(engine_module, "webcam_names", list)
    engine.begin(lambda: "ada", lambda: "Headset", lambda: UsualCamera(Watching("webcam")))
    assert engine.state.character == "ada"
    assert "no webcam" in engine.state.problem
    engine.watch("nothing", None)
    assert engine.state.problem == ""


def test_the_face_that_is_seen_reaches_the_character(live, eyes, monkeypatch):
    performer, acted, asked = live._on_stage.performer, [], []
    act = performer.act
    monkeypatch.setattr(performer, "act", lambda heard, seen: acted.append(seen) or act(heard))
    monkeypatch.setattr(performer, "follow", lambda *how: asked.append(how))
    monkeypatch.setattr(performer, "look_straight", lambda: asked.append("straight"))
    with pytest.raises(AppError, match="does not see a face"):
        live.look_straight()
    live.watch("phone", None)
    eyes.seen = FaceSeen(time.monotonic(), {"browInnerUp": 1.0}, 0.1, 0.0, 0.0)
    wait_for(lambda: eyes.seen in acted)
    assert live.state.sees_face and live.state.watching == Watching("phone", "front")
    live.follow_face(False, 2)
    live.look_straight()
    assert asked == [(False, 2.0), "straight"]


def test_the_camera_is_off_while_hidden(live, eyes):
    live.watch("webcam", "Other cam")
    live.show(False)
    assert eyes.watching == NO_CAMERA
    live.watch("phone", "back")
    assert eyes.watching == NO_CAMERA
    live.show(True)
    assert eyes.watching == live.state.watching == Watching("phone", "back")


def test_trouble_with_the_camera_is_told(live, eyes):
    eyes.problem = "The phone is gone."
    assert live.state.problem == "The phone is gone."


@pytest.mark.parametrize(("to", "name"), [("mirror", None), ("phone", "left")])
def test_an_unknown_camera_changes_nothing(live, to, name):
    live.watch("webcam", "Cam")
    with pytest.raises(AppError):
        live.watch(to, name)
    assert live.state.watching == Watching("webcam", "Cam")


@pytest.mark.parametrize("strength", [0, 2.1, float("nan"), float("inf")])
def test_the_strength_has_limits(live, strength):
    with pytest.raises(AppError, match="strength"):
        live.follow_face(True, strength)
