"""The live character follows the face that a camera sees."""

import numpy as np
import pytest

from characteranimator.camera.head import angles_of, matrix_of
from characteranimator.camera.seen import FaceSeen
from characteranimator.config import LiveViewSettings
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
    steps = [camera.step(filmed.picture(**pose), 1 - silent) for _ in range(round(seconds * FPS))]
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
    performer.show_view(LiveViewSettings(from_my_camera=False))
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


def low_and_aside(turn=0.0, nod=0.0, tilt=0.0) -> dict[str, float]:
    """What a camera 40 degrees to the person's left and 25 below the eyes sees of a head."""
    beside = matrix_of(0, np.radians(-25), 0) @ matrix_of(np.radians(-40), 0, 0)
    return dict(
        zip(("turn", "nod", "tilt"), angles_of(beside @ matrix_of(turn, nod, tilt)), strict=True)
    )


def test_the_place_of_the_users_camera_is_known_after_a_still_second():
    camera, filmed = CameraFace(FPS), Filmed()
    followed(camera, filmed, 0.5, **low_and_aside())
    assert camera.camera_place is None
    followed(camera, filmed, 1, **low_and_aside())
    assert np.degrees(camera.camera_place) == pytest.approx((40, -25))
    camera.find_straight()
    assert camera.camera_place is None


def test_a_lasting_look_up_is_a_low_camera_and_a_short_one_is_a_look_up():
    camera, filmed = looking(mirror=False)
    up = {"nod": np.radians(-20), "eyeLookUpLeft": 0.5, "eyeLookUpRight": 0.5}
    short = followed(camera, filmed, 1.5, **up)
    assert np.degrees(short.nod) == pytest.approx(-20, abs=0.5)
    lasting = followed(camera, filmed, 6, **up)
    assert np.degrees(lasting.nod) == pytest.approx(0, abs=3)
    assert abs(lasting.gaze[1]) < 0.06
    down = followed(camera, filmed, 1, nod=0.0, eyeLookUpLeft=0.5, eyeLookUpRight=0.5)
    assert np.degrees(down.nod) > 15


@pytest.mark.parametrize("turn", [0.0, 0.4, -0.4])
def test_on_the_screen_a_mirror_image_faces_the_other_side(character, turn):
    def across_the_screen(mirror: bool) -> float:
        performer, filmed = LivePerformer(character, FPS), Filmed()
        performer.follow(mirror, 1.0)
        for frame in range(FPS * 5):
            now = performer.act(
                SILENCE, filmed.picture(**low_and_aside(turn if frame > FPS * 3 else 0.0))
            )
        away = now.eye - now.target
        screen_right = np.array([away[2], 0, -away[0]]) / np.hypot(away[0], away[2])
        return float(screen_right @ head_of(character, now)[:, 2])

    filmed, mirrored = across_the_screen(mirror=False), across_the_screen(mirror=True)
    assert abs(filmed) > 0.2
    assert mirrored == pytest.approx(-filmed, abs=0.1)


@pytest.mark.parametrize("moved", ["turn", "nod", "tilt"])
def test_from_any_side_a_head_moves_only_the_way_the_person_does(moved):
    camera, filmed = CameraFace(FPS), Filmed()
    camera.follow(mirror=False, strength=1.0)
    followed(camera, filmed, 1.5, **low_and_aside())
    now = followed(camera, filmed, 1, **low_and_aside(**{moved: 0.2}))
    others = {"turn", "nod", "tilt"} - {moved}
    assert abs(getattr(now, moved)) > 0.17
    assert [getattr(now, other) for other in others] == pytest.approx([0, 0], abs=0.005)


def test_a_head_that_moves_is_not_taken_as_straight_and_a_short_absence_changes_nothing():
    camera, filmed = CameraFace(FPS), Filmed()
    for turn in (0.0, 0.4) * 6:
        followed(camera, filmed, 0.25, turn=turn)
    assert camera.camera_place is None
    followed(camera, filmed, 1.5)
    for _ in range(FPS * 5):
        camera.step(None, 0.0)
    assert abs(followed(camera, filmed, 1.5, turn=0.3).turn) > 0.25


@pytest.mark.parametrize("mirror", [True, False])
def test_filmed_from_the_users_camera_it_looks_ahead_and_all_of_it_can_be_mirrored(
    character, mirror
):
    performer, filmed = LivePerformer(character, FPS), Filmed()
    performer.follow(mirror, 1.0)
    side = -1 if mirror else 1

    def act(seconds: float, **pose) -> FrameState:
        for _ in range(round(seconds * FPS)):
            frame = performer.act(SILENCE, filmed.picture(**low_and_aside(**pose)))
        return frame

    frame = act(6)
    away = frame.eye - frame.target
    assert np.degrees(np.arctan2(away[0], away[2])) == pytest.approx(40 * side, abs=1)
    assert -8 <= np.degrees(np.arcsin(away[1] / np.linalg.norm(away))) < -7
    assert abs(head_of(character, frame)[0, 2]) < 0.1
    assert head_of(character, act(1.5, turn=0.4))[0, 2] * side > 0.25
    performer.forget_camera()
    for _ in range(FPS * 6):
        frame = performer.act(SILENCE)
    away = frame.eye - frame.target
    assert away[:2] == pytest.approx([0, 0], abs=0.02)
    assert abs(head_of(character, frame)[0, 2]) < 0.1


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
        now = followed(camera, filmed, 1, turn=0.2, mouthSmileLeft=0.3, eyeBlinkLeft=0.55)
        turns.append(now.turn)
        smiles.append(now.shapes["mouthSmileLeft"])
        assert now.blinks["eyeBlinkLeft"] > 0.95  # an eye shuts at any strength
    assert turns == sorted(turns) and smiles == sorted(smiles)
    assert smiles[0] < 0.6 * smiles[1]
    assert followed(*looking(mirror=False, strength=2.0), 1, turn=1.5).turn <= 0.9


@pytest.mark.parametrize(("moved", "degrees"), [("turn", 35), ("nod", 23), ("tilt", 21)])
def test_a_usual_movement_is_copied_in_full(moved, degrees):
    now = followed(*looking(mirror=False), 2, **{moved: np.radians(degrees)})
    assert abs(np.degrees(getattr(now, moved))) == pytest.approx(degrees, abs=0.5)


def test_the_real_mouth_is_copied_while_the_voice_is_heard_too():
    camera, filmed = looking(mirror=False)
    pose = {"jawOpen": 0.6, "mouthLowerDownLeft": 0.6, "mouthShrugLower": 0.9}
    talking = followed(camera, filmed, 0.5, silent=0.0, **pose)
    assert talking.shapes["jawOpen"] > 0.95 and talking.shapes["mouthLowerDownLeft"] > 0.95
    assert talking.shapes["mouthShrugLower"] < 0.05  # an open mouth is not pressed shut
    smiling = followed(camera, filmed, 0.5, mouthSmileLeft=0.75, mouthSmileRight=0.75)
    talking = followed(camera, filmed, 0.5, silent=0.0, mouthSmileLeft=0.75, mouthSmileRight=0.75)
    assert 0.4 < talking.shapes["mouthSmileLeft"] < smiling.shapes["mouthSmileLeft"]


def test_the_lower_lip_goes_down_with_the_jaw_and_the_voice_never_makes_the_mouth_smaller():
    names = {"jawOpen", "mouthLowerDownLeft", "mouthLowerDownRight", "mouthFunnel", "mouthPucker"}
    face, filmed = LiveFace(names, FPS, np.random.default_rng(0), has_eye_bones=True), Filmed()

    def act(heard: Heard, **pose) -> dict[str, float]:
        for _ in range(FPS):
            now = face.act(0.5, heard, 0.0, filmed.picture(**pose))
        return now.shapes

    act(SILENCE)
    voice, real, both = act(TALKING), act(SILENCE, jawOpen=0.6), act(TALKING, jawOpen=0.6)
    assert voice["mouthLowerDownLeft"] > 0.2
    assert real["mouthLowerDownLeft"] > 0.4
    assert both["jawOpen"] >= max(voice["jawOpen"], real["jawOpen"]) - 0.01


def test_lips_that_only_look_pressed_from_this_angle_rest():
    camera, filmed = looking(mirror=False)
    now = followed(camera, filmed, 20, mouthShrugLower=0.42)
    assert now.shapes["mouthShrugLower"] < 0.05


def test_it_fades_in_and_out_without_a_leap():
    camera, filmed = looking(mirror=False)
    followed(camera, filmed, 1, turn=0.4)
    fading = [camera.step(None, 0.0) for _ in range(FPS)]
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


@pytest.mark.parametrize("mirror", [True, False])
@pytest.mark.parametrize("side", ["Left", "Right"])
def test_an_eye_the_camera_cannot_see_does_what_the_other_one_does(mirror, side):
    camera, filmed = looking(mirror)
    turn = 0.6 if side == "Left" else -0.6
    guessed = {f"eyeBlink{side}": 0.55, f"browDown{side}": 0.6, f"mouthSmile{side}": 0.7}
    now = followed(camera, filmed, 1, turn=turn, **guessed)
    assert max(now.blinks.values()) < 0.05
    assert max(now.shapes[f"browDown{one}"] for one in ("Left", "Right")) < 0.05
    assert max(now.shapes[f"mouthSmile{one}"] for one in ("Left", "Right")) < 0.05
    both = followed(camera, filmed, 0.5, turn=turn, eyeBlinkLeft=0.7, eyeBlinkRight=0.7)
    assert min(both.blinks.values()) > 0.95


def test_eyes_that_look_half_closed_from_below_are_open_and_still_blink():
    camera, filmed = looking(mirror=False)
    followed(camera, filmed, 20, nod=-0.4, eyeBlinkLeft=0.3, eyeBlinkRight=0.3)
    now = followed(camera, filmed, 1, nod=-0.4, eyeBlinkLeft=0.3, eyeBlinkRight=0.3)
    assert max(now.blinks.values()) < 0.05
    closed = followed(camera, filmed, 0.3, nod=-0.4, eyeBlinkLeft=0.7, eyeBlinkRight=0.7)
    assert min(closed.blinks.values()) > 0.9


def test_eyes_that_look_down_are_open_and_a_blink_still_shuts_them():
    camera, filmed = looking(mirror=False)
    reading = {f"eyeLookDown{side}": 0.85 for side in ("Left", "Right")}
    lowered = {f"eyeBlink{side}": 0.72 for side in ("Left", "Right")}
    now = followed(camera, filmed, 2, **reading, **lowered)
    assert max(now.blinks.values()) < 0.15
    shut = {f"eyeBlink{side}": 0.95 for side in ("Left", "Right")}
    assert min(followed(camera, filmed, 0.2, **reading, **shut).blinks.values()) > 0.9


def test_a_quick_blink_that_also_looks_like_looking_down_is_whole():
    camera, filmed = looking(mirror=False)
    names = [f"{kind}{side}" for kind in ("eyeLookDown", "eyeBlink") for side in ("Left", "Right")]
    now = [followed(camera, filmed, 1 / 30, **dict.fromkeys(names, 0.7)) for _ in range(5)]
    assert max(min(one.blinks.values()) for one in now) > 0.8
