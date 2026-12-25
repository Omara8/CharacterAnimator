"""The live character follows the face that a camera sees."""

import numpy as np
import pytest

from characteranimator.camera.seen import FaceSeen
from characteranimator.figure.character import load_character
from characteranimator.figure.performance_file import FrameState
from characteranimator.live.camera_face import NOBODY, CameraFace, Followed, other_side
from characteranimator.live.face import FaceNow, LiveFace
from characteranimator.live.hearing import SILENCE, Heard
from characteranimator.live.performer import LivePerformer
from people import Person, write_person

FPS = 60
PICTURE_S = 1 / 30
TALKING = Heard(0.8, {"D": 1.0}, False)
FULL_FACE = {
    f"{name}{side}"
    for name in ("eyeBlink", "eyeSquint", "eyeWide", "browDown", "browOuterUp", "mouthSmile")
    for side in ("Left", "Right")
} | {"browInnerUp", "jawOpen", "mouthPucker"}


@pytest.fixture(scope="module")
def character(tmp_path_factory):
    return load_character(write_person(tmp_path_factory.mktemp("seen") / "person.glb", Person()))


class Filmed:
    """Hands over a new picture on every second frame, as a camera does."""

    def __init__(self):
        self._frame = 0
        self._seen: FaceSeen | None = None

    def picture(self, turn=0.0, nod=0.0, tilt=0.0, **shapes: float) -> FaceSeen:
        if self._frame % 2 == 0:
            self._seen = FaceSeen(self._frame // 2 * PICTURE_S, shapes, turn, nod, tilt)
        self._frame += 1
        return self._seen


def followed(
    camera: CameraFace, filmed: Filmed, seconds: float, silent: float = 1.0, **pose
) -> Followed:
    steps = [
        camera.step(filmed.picture(**pose), silent, 1 - silent) for _ in range(round(seconds * FPS))
    ]
    return steps[-1]


def looking(mirror: bool, strength: float = 1.0) -> tuple[CameraFace, Filmed]:
    """A camera that has found out where straight ahead is."""
    camera, filmed = CameraFace(FPS), Filmed()
    camera.follow(mirror, strength)
    followed(camera, filmed, 1.5)
    return camera, filmed


def head_of(character, frame: FrameState) -> np.ndarray:
    return frame.bones[character.skeleton.index["Head"], :, :3]


@pytest.mark.parametrize("mirror", [True, False])
def test_the_character_turns_and_leans_to_the_right_side(character, mirror):
    """The character faces the viewer, so its own left (+x) is on the right of the screen."""
    performer, filmed = LivePerformer(character, FPS), Filmed()
    performer.follow(mirror, 1.0)

    def act(**pose) -> np.ndarray:
        frames = [performer.act(SILENCE, filmed.picture(**pose)) for _ in range(FPS * 3 // 2)]
        return head_of(character, frames[-1])

    act()
    screen_right = -1 if mirror else 1
    assert act(turn=0.4)[0, 2] * screen_right > 0.25  # where the nose points
    assert act(tilt=0.3)[0, 1] * screen_right > 0.15  # where the top of the head goes
    assert act(nod=0.3)[1, 2] < -0.15


def test_a_mirror_swaps_the_sides_of_the_face():
    assert other_side("eyeLookInLeft") == "eyeLookInRight"
    for mirror, winking, open_eye in (
        (True, "eyeBlinkRight", "eyeBlinkLeft"),
        (False, "eyeBlinkLeft", "eyeBlinkRight"),
    ):
        camera, filmed = looking(mirror)
        now = followed(camera, filmed, 0.5, eyeBlinkLeft=0.7, mouthLeft=0.6)
        assert now.blinks[winking] > 0.95
        assert now.blinks[open_eye] == 0
        assert now.shapes["mouthRight" if mirror else "mouthLeft"] > 0.95


def test_eyes_that_stay_on_the_camera_while_the_head_turns_give_no_glance():
    camera, filmed = looking(mirror=False)
    held = followed(camera, filmed, 1, turn=0.3, eyeLookInLeft=0.6, eyeLookOutRight=0.6)
    assert held.turn > 0.25
    assert held.gaze[0] == pytest.approx(0, abs=0.01)
    away = followed(camera, filmed, 1, eyeLookOutLeft=0.6, eyeLookInRight=0.6)
    assert away.gaze[0] == pytest.approx(0.3, abs=0.01)
    camera.follow(mirror=True, strength=1.0)
    away = followed(camera, filmed, 1, eyeLookOutLeft=0.6, eyeLookInRight=0.6)
    assert away.gaze[0] == pytest.approx(-0.3, abs=0.01)


def test_the_first_second_tells_where_straight_ahead_is():
    camera, filmed = CameraFace(FPS), Filmed()
    aside = followed(camera, filmed, 2, turn=0.3, nod=-0.2)
    assert (aside.turn, aside.nod) == pytest.approx((0, 0), abs=0.01)
    assert abs(followed(camera, filmed, 1).turn) > 0.25


@pytest.mark.parametrize("mirror", [True, False])
def test_the_place_of_the_users_camera_is_known_after_a_second(mirror):
    """Someone who looks past the camera shows it a turned face."""
    camera, filmed = CameraFace(FPS), Filmed()
    camera.follow(mirror, 1.0)
    followed(camera, filmed, 0.5, turn=0.5)
    assert camera.camera_angle is None
    followed(camera, filmed, 1, turn=0.5)
    assert camera.camera_angle == pytest.approx(0.5 if mirror else -0.5)


def test_look_straight_takes_the_head_and_the_face_as_relaxed():
    camera, filmed = looking(mirror=False)
    pose = {"turn": 0.3, "browInnerUp": 0.4}
    before = followed(camera, filmed, 1, **pose)
    assert before.turn > 0.25 and before.shapes["browInnerUp"] > 0.3
    camera.look_straight()
    after = followed(camera, filmed, 1, **pose)
    assert after.turn == pytest.approx(0, abs=0.01)
    assert after.shapes["browInnerUp"] == pytest.approx(0, abs=0.01)
    assert followed(camera, filmed, 1, browInnerUp=0.8).shapes["browInnerUp"] > 0.95


def test_the_strength_makes_more_of_the_same_face_within_limits():
    turns, smiles = [], []
    for strength in (0.5, 1.0, 2.0):
        camera, filmed = looking(mirror=False, strength=strength)
        now = followed(camera, filmed, 1, turn=0.3, mouthSmileLeft=0.3, eyeBlinkLeft=0.55)
        turns.append(now.turn)
        smiles.append(now.shapes["mouthSmileLeft"])
        assert now.blinks["eyeBlinkLeft"] > 0.95  # an eye shuts at any strength
    assert turns == sorted(turns) and smiles == sorted(smiles)
    assert smiles[0] < 0.6 * smiles[1]
    assert followed(*looking(mirror=False, strength=2.0), 1, turn=1.5).turn <= 0.7


def test_the_voice_has_the_mouth_and_the_camera_only_while_it_is_quiet():
    camera, filmed = looking(mirror=False)
    pose = {"jawOpen": 0.6, "mouthSmileLeft": 0.75}
    assert followed(camera, filmed, 2, **pose).shapes["jawOpen"] > 0.95
    talking = followed(camera, filmed, 0.5, silent=0.0, **pose)
    assert talking.shapes["jawOpen"] < 0.01
    assert talking.shapes["mouthSmileLeft"] > 0.5


def test_it_fades_in_and_out_without_a_leap():
    camera, filmed = looking(mirror=False)
    followed(camera, filmed, 1, turn=0.4)
    fading = [camera.step(None, 1.0, 0.0) for _ in range(FPS)]
    turns = [now.turn for now in fading]
    assert turns[0] > 0.3 and turns[-1] == 0
    assert np.abs(np.diff(turns)).max() < 0.05
    assert fading[-1] is NOBODY
    assert 0.3 < sum(now.share > 0 for now in fading) / FPS < 0.5


def test_after_a_face_has_gone_it_acts_as_if_there_never_was_one(character):
    """The automatic acting goes on beneath, so the same seed gives the same numbers again."""
    alone, watched, filmed = LivePerformer(character, FPS), LivePerformer(character, FPS), Filmed()
    for frame in range(FPS * 8):
        seen = filmed.picture(turn=0.4, browInnerUp=0.8) if frame < FPS * 2 else None
        expected, now = alone.act(SILENCE), watched.act(SILENCE, seen)
    assert now.shapes == expected.shapes
    assert np.allclose(now.bones, expected.bones, atol=1e-4)


def live_face(model_shapes: set[str], mood: str = "calm") -> LiveFace:
    face = LiveFace(model_shapes, FPS, np.random.default_rng(0), has_eye_bones=True)
    face.set_mood(mood)
    return face


def show(face: LiveFace, seconds: float, heard: Heard = SILENCE, **shapes: float) -> list[FaceNow]:
    filmed = Filmed()
    return [
        face.act(frame / FPS, heard, 0.0, filmed.picture(**shapes))
        for frame in range(round(seconds * FPS))
    ]


def test_automatic_blinks_and_glances_stop_and_a_mood_only_colours():
    face = live_face(FULL_FACE, "surprised")
    shown = show(face, 12)[FPS:]
    assert max(now.shapes["eyeBlinkLeft"] for now in shown) < 0.01
    assert max(np.abs(now.gaze).max() for now in shown) < 0.01
    assert shown[-1].shapes["browInnerUp"] == pytest.approx(0.3 * 0.75, abs=0.01)


def test_a_shut_eye_is_not_wide_open_at_the_same_time():
    face = live_face(FULL_FACE, "surprised")
    pose = {f"{name}{side}": 0.7 for name in ("eyeBlink", "eyeWide") for side in ("Left", "Right")}
    last = show(face, 2, **pose)[-1].shapes
    assert last["eyeBlinkLeft"] > 0.95 and last["eyeWideLeft"] < 0.05


@pytest.mark.parametrize(
    ("model_shapes", "mouth", "blink"),
    [
        ({"aa", "happy", "sad", "blinkLeft", "blinkRight"}, "aa", "blinkLeft"),
        ({"viseme_aa", "eyesClosed"}, "viseme_aa", "eyesClosed"),
        ({"mouthOpen", "blink"}, "mouthOpen", "blink"),
    ],
)
def test_other_kinds_of_characters_open_the_mouth_and_blink_too(model_shapes, mouth, blink):
    pose = {"jawOpen": 0.6, "eyeBlinkLeft": 0.7, "eyeBlinkRight": 0.7}
    last = show(live_face(model_shapes), 2.5, **pose)[-1].shapes
    assert last[mouth] > 0.7 and last[blink] > 0.95


def test_a_character_without_any_shapes_still_follows_with_its_head():
    face = live_face(set())
    assert show(face, 1, browInnerUp=0.8)[-1].shapes == {}


def test_a_gesture_of_the_head_is_still_seen(character):
    performer, filmed = LivePerformer(character, FPS), Filmed()
    for _ in range(FPS * 3 // 2):
        before = performer.act(SILENCE, filmed.picture())
    performer.play("look up")
    heads = [head_of(character, performer.act(TALKING, filmed.picture()))[1, 2] for _ in range(FPS)]
    assert max(heads) > head_of(character, before)[1, 2] + 0.15
