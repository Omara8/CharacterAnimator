"""The live character copies the trunk, arms, hands and legs that a camera sees."""

from types import SimpleNamespace

import numpy as np
import pytest

from characteranimator.camera.body_tracker import ARMS, hands_by_side, lead_arm
from characteranimator.camera.head import angles_of, matrix_of
from characteranimator.camera.seen import BodySeen, FaceSeen
from characteranimator.config import LiveViewSettings
from characteranimator.figure.character import load_character
from characteranimator.figure.maths import euler
from characteranimator.live.camera_body import Steady, curls, shared
from characteranimator.live.hearing import SILENCE
from characteranimator.live.performer import LivePerformer
from people import Person, write_person

FPS = 30
ASIDE = np.radians(35)
LOW_AND_ASIDE = matrix_of(0, np.radians(-15), 0) @ matrix_of(-ASIDE, 0, 0)
STANDING = {
    7: (0.08, 0.62, 0.0),  # ears
    8: (-0.08, 0.62, 0.0),
    11: (0.18, 0.45, 0.0),  # shoulders
    12: (-0.18, 0.45, 0.0),
    13: (0.22, 0.17, -0.02),  # elbows
    14: (-0.22, 0.17, -0.02),
    15: (0.24, -0.08, 0.05),  # wrists
    16: (-0.24, -0.08, 0.05),
    17: (0.24, -0.16, 0.05),  # little fingers
    18: (-0.24, -0.16, 0.05),
    19: (0.24, -0.16, 0.11),  # first fingers
    20: (-0.24, -0.16, 0.11),
    23: (0.1, 0.0, 0.0),  # hips
    24: (-0.1, 0.0, 0.0),
    25: (0.1, -0.42, 0.03),  # knees
    26: (-0.1, -0.42, 0.03),
    27: (0.1, -0.82, 0.0),  # ankles
    28: (-0.1, -0.82, 0.0),
}
ABOVE_THE_HIPS = tuple(range(7, 21))
RAISED = {
    "p13": (0.42, 0.42, 0.05),
    "p15": (0.42, 0.68, 0.1),
    "p17": (0.44, 0.76, 0.1),
    "p19": (0.38, 0.76, 0.1),
}


@pytest.fixture(scope="module")
def character(tmp_path_factory):
    return load_character(write_person(tmp_path_factory.mktemp("body") / "person.glb", Person()))


def filmed(at: float, unseen: tuple[int, ...] = (), turn=None, **moved) -> BodySeen:
    """What a low camera at the side sees. `moved` are other places, as p15=(x, y, z), and `turn`
    turns everything above the hips."""
    points = np.zeros((33, 3))
    for place, spot in (STANDING | {int(k[1:]): v for k, v in moved.items()}).items():
        points[place] = turn @ spot if turn is not None and place in ABOVE_THE_HIPS else spot
    sure = [0.0 if place in unseen or place not in STANDING else 1.0 for place in range(33)]
    return BodySeen(at, (points @ LOW_AND_ASIDE.T).tolist(), sure, {})


class Copied:
    """A character that stood before the camera for a while, so its usual stance is known."""

    def __init__(self, character, mirror: bool = False, **usual):
        self._skeleton, self._frame = character.skeleton, 0
        self.performer = LivePerformer(character, FPS)
        self.performer.show_view(LiveViewSettings(from_my_camera=not mirror))
        self.performer.follow(mirror, 1.0)
        self.frame = self.act(3, **usual)

    def act(self, seconds: float = 2, head=None, is_seen=True, has_face=True, **pose):
        seen = LOW_AND_ASIDE if head is None else LOW_AND_ASIDE @ head
        for _ in range(round(seconds * FPS)):
            at = self._frame / FPS
            self._frame += 1
            body = filmed(at, **pose) if is_seen else None
            face = FaceSeen(at, {}, *angles_of(seen)) if has_face else None
            self.frame = self.performer.act(SILENCE, face, body)
        return self.frame

    def _now(self, bone: str) -> np.ndarray:
        return self.frame.bones[self._skeleton.index[bone]]

    def spot(self, bone: str) -> np.ndarray:
        return self._now(bone) @ np.append(self._skeleton.at(bone), 1)

    def turns_in_the_picture(self) -> list[float]:
        """Of the chest and the head: 0 faces the character's camera, above 0 its right side."""
        gap = self.frame.eye - self.frame.target
        across = self.spot("LeftUpperArm") - self.spot("RightUpperArm")
        ahead = self.way("Head")[:, 2]
        turns = [np.arctan2(-across[2], across[0]), np.arctan2(ahead[0], ahead[2])]
        return [turn - np.arctan2(gap[0], gap[2]) for turn in turns]

    def way(self, bone: str) -> np.ndarray:
        return self._now(bone)[:, :3]


def test_an_arm_goes_where_the_persons_arm_goes(character):
    copied = Copied(character)
    right = copied.spot("RightHand")
    copied.act(
        p13=(0.42, 0.42, 0.05), p15=(0.42, 0.68, 0.1), p17=(0.44, 0.76, 0.1), p19=(0.38, 0.76, 0.1)
    )
    shoulder, hand = copied.spot("LeftUpperArm"), copied.spot("LeftHand")
    assert hand[1] - shoulder[1] > 0.15  # up beside the head
    assert hand[0] - shoulder[0] > 0.15
    assert np.linalg.norm(copied.spot("RightHand") - right) < 0.06


def test_from_so_far_away_that_no_face_is_found_the_body_is_still_copied(character):
    copied = Copied(character, has_face=False)
    copied.act(has_face=False, **RAISED)
    assert copied.spot("LeftHand")[1] - copied.spot("LeftUpperArm")[1] > 0.12
    assert copied.performer._posture.leg_share == 1


def test_a_mirror_image_lifts_the_other_arm(character):
    copied = Copied(character, mirror=True)
    copied.act(
        p13=(0.42, 0.42, 0.05), p15=(0.42, 0.68, 0.1), p17=(0.44, 0.76, 0.1), p19=(0.38, 0.76, 0.1)
    )
    assert copied.spot("RightHand")[1] - copied.spot("RightUpperArm")[1] > 0.15
    assert copied.spot("LeftHand")[1] < copied.spot("LeftUpperArm")[1]


def test_the_trunk_turns_and_the_head_ends_where_the_persons_does(character):
    copied = Copied(character)
    turned = euler(0, 0.5, 0)
    copied.act(turn=turned, head=turned)
    chest, head = copied.turns_in_the_picture()
    assert chest == pytest.approx(0.5 - ASIDE, abs=0.12)
    assert head == pytest.approx(0.5 - ASIDE, abs=0.12)


@pytest.mark.parametrize("further", (-0.6, -0.25, 0.4))
def test_a_camera_that_is_moved_to_any_angle_is_followed(character, further):
    copied = Copied(character)
    moved = euler(0, further, 0)
    for seconds in (2, 30):
        copied.act(seconds, turn=moved, head=moved)
        assert copied.turns_in_the_picture() == pytest.approx([further - ASIDE] * 2, abs=0.12)
    round_to = np.degrees(copied.performer._camera.angle)
    assert round_to == pytest.approx(np.degrees(ASIDE - further), abs=6)
    assert abs(copied.performer._posture.trunk["twist"]) < 0.1


def test_leaning_to_a_side_moves_the_shoulders_with_the_head(character):
    copied = Copied(character)
    leaning = euler(0, 0, 0.3)
    copied.act(turn=leaning, head=leaning)
    assert copied.spot("LeftUpperArm")[1] - copied.spot("RightUpperArm")[1] > 0.05


def test_the_knees_bend_and_a_foot_is_lifted(character):
    copied = Copied(character)
    hips, foot = copied.spot("Hips"), copied.spot("LeftFoot")
    copied.act(
        p25=(0.12, -0.35, 0.2), p26=(-0.12, -0.35, 0.2), p27=(0.1, -0.6, 0), p28=(-0.1, -0.6, 0)
    )
    assert hips[1] - copied.spot("Hips")[1] > 0.12
    copied.act(p25=(0.1, -0.3, 0.25), p27=(0.1, -0.5, 0.1))
    assert copied.spot("LeftFoot")[1] - foot[1] > 0.15


def test_only_what_is_seen_is_copied_and_the_rest_acts_by_itself(character):
    copied, alone = Copied(character), Copied(character)
    copied.act(unseen=(15, 23, 24, 25, 26, 27, 28), **RAISED)
    alone.act(is_seen=False)
    assert copied.performer._posture.arm_shares == {1: 0.0, -1: 1.0}
    assert copied.performer._posture.leg_share == 0
    assert np.allclose(copied.spot("LeftFoot"), alone.spot("LeftFoot"), atol=0.01)


def test_shoulders_up_follows_the_shoulders_and_leaves_arms_and_legs_alone(character):
    copied, alone = Copied(character), Copied(character, is_seen=False)
    copied.act(**RAISED)
    for one in (copied, alone):
        one.performer.show_view(LiveViewSettings(body="shoulders"))
    copied.act(**RAISED)
    alone.act(2 + 2, is_seen=False)
    posture = copied.performer._posture
    assert set(posture.arm_shares.values()) == {0} and posture.leg_share == 0
    assert posture.trunk_share == 1
    assert np.allclose(copied.spot("LeftHand"), alone.spot("LeftHand"), atol=0.06)


def test_nothing_leaps_when_the_body_comes_and_goes(character):
    copied, last = Copied(character, is_seen=False), None
    for is_seen in (True, False, True, True):
        for _ in range(FPS):
            copied.act(1 / FPS, is_seen=is_seen, **RAISED)
            now = copied.spot("LeftHand")
            assert last is None or np.linalg.norm(now - last) < 0.12
            last = now


def test_a_fist_is_bent_and_a_flat_hand_is_not():
    flat = np.zeros((21, 3))
    for finger in range(5):
        flat[1 + finger * 4 : 5 + finger * 4, 0] = (finger - 2) * 0.02
        flat[1 + finger * 4 : 5 + finger * 4, 1] = [0.08, 0.11, 0.13, 0.15]
    fist = flat.copy()
    for finger in range(1, 5):
        fist[2 + finger * 4 : 5 + finger * 4, 1:] = [[0.08, 0.03], [0.05, 0.03], [0.05, 0.01]]
    assert curls(flat)[0].max() < 0.1
    assert curls(fist)[0].min() > 1.0


def hand_at(x: float, side: str, score: float = 0.95) -> SimpleNamespace:
    point = [SimpleNamespace(x=x, y=0.5, z=0.0)] * 21
    return SimpleNamespace(points=point, looks=[SimpleNamespace(category_name=side, score=score)])


def found(*hands: SimpleNamespace) -> SimpleNamespace:
    points = [one.points for one in hands]
    looks = [one.looks for one in hands]
    return SimpleNamespace(hand_landmarks=points, hand_world_landmarks=points, handedness=looks)


def test_a_hand_belongs_to_the_wrist_it_is_at_or_to_the_side_it_looks_like():
    spots, sure = np.full((33, 3), 0.5), np.ones(33)
    spots[15, 0], spots[16, 0] = 0.6, 0.2
    assert list(hands_by_side(found(hand_at(0.21, "Left")), spots, sure, 16 / 9)) == ["right"]
    unseen = sure * 0
    assert list(hands_by_side(found(hand_at(0.21, "Left")), spots, unseen, 16 / 9)) == ["left"]
    assert not hands_by_side(found(hand_at(0.21, "Left", 0.6)), spots, unseen, 16 / 9)


@pytest.mark.parametrize("side", ["left", "right"])
def test_a_hand_leads_its_arm_when_no_elbow_is_seen(side):
    size, away = np.array([1280, 720]), 0.75 * 1280
    way, (shoulder, elbow, wrist) = (1 if side == "left" else -1), ARMS[side]
    points, sure = np.zeros((33, 3)), np.zeros(33)
    points[11], points[12] = (0.18, 0.4, 0), (-0.18, 0.4, 0)
    sure[[11, 12]] = 1.0
    truth = np.array([0.05 * way, 0.62, 0.25])  # before the face
    solid = np.zeros((21, 3))
    solid[[5, 9, 13, 17], 0], solid[[5, 9, 13, 17], 1] = [0.03, 0.01, -0.01, -0.03], 0.09

    def filmed_at(places: np.ndarray) -> np.ndarray:
        """By a camera one metre before the shoulders, at their height."""
        flat = (places[:, :2] - [0, 0.4]) * [1, -1] * away / (1.0 - places[:, 2:])
        return flat + size / 2

    spots = filmed_at(points)
    lead_arm(side, filmed_at(truth + solid), solid, spots, points, sure, size)
    assert points[wrist] == pytest.approx(truth, abs=0.03)
    assert sure[wrist] == 1
    upper, lower = points[elbow] - points[shoulder], points[wrist] - points[elbow]
    assert np.linalg.norm(upper) == pytest.approx(np.linalg.norm(lower), abs=0.01)
    assert points[elbow][1] < 0.45 and points[elbow][0] * way > 0.1


def test_what_both_feet_do_is_the_hips():
    assert (shared(0.3, 0.1), shared(-0.2, -0.3), shared(0.3, -0.1)) == (0.1, -0.2, 0.0)


def test_a_still_point_is_calmed_and_a_quick_one_is_kept_up_with():
    noise = np.random.default_rng(1).normal(0, 0.01, (90, 1, 3))
    steady = Steady()
    calm = np.array([steady.step(i / FPS, spot) for i, spot in enumerate(noise)])
    assert np.diff(calm[30:], axis=0).std() < np.diff(noise[30:], axis=0).std() / 3
    quick, way = Steady(), np.array([[2.0, 0.0, 0.0]])
    for i in range(FPS):
        spot = quick.step(i / FPS, way * i / FPS)
    assert way[0, 0] * (FPS - 1) / FPS - spot[0, 0] < 0.1


def test_an_arm_that_is_lost_for_a_moment_stays_up(character):
    copied = Copied(character)
    copied.act(**RAISED)
    height = copied.spot("LeftHand")[1]
    copied.act(0.3, unseen=(15,), **RAISED)
    assert copied.spot("LeftHand")[1] == pytest.approx(height, abs=0.03)
    copied.act(2, unseen=(15,), **RAISED)
    assert copied.spot("LeftHand")[1] < height - 0.3


def test_a_stronger_face_does_not_turn_the_head_further(character):
    turned, ways = euler(0, 0.3, 0), []
    for strength in (1.0, 2.0):
        copied = Copied(character)
        copied.performer.follow(False, strength)
        copied.act(head=turned)
        ways.append(copied.way("Head")[:, 2])
    assert np.allclose(*ways, atol=0.03)


@pytest.mark.parametrize("below", (10, 25, 40))
def test_the_height_of_the_camera_is_found_while_the_person_moves(character, below):
    performer = LivePerformer(character, FPS)
    performer.show_view(LiveViewSettings())
    for i in range(6 * FPS):
        moving = 0.2 * np.sin(i / FPS * 4)
        face = FaceSeen(i / FPS, {}, moving, np.radians(-below), 0.0)
        frame = performer.act(SILENCE, face, None)
    gap = frame.eye - frame.target
    height = np.degrees(np.arctan2(gap[1], np.hypot(gap[0], gap[2])))
    assert -8 <= height < -6  # never as low as the camera, or it would seem to look up
    place = np.degrees(performer._face.camera.camera_place)
    assert place[1] == pytest.approx(-below, abs=3)
