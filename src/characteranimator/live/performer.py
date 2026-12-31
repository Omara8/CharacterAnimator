"""A character that acts by itself while it listens: every call gives the next frame."""

import numpy as np

from characteranimator.camera.seen import BodySeen, FaceSeen
from characteranimator.config import LiveViewSettings, ViewSettings
from characteranimator.figure.character import Character
from characteranimator.figure.maths import clamp
from characteranimator.figure.performance_file import FrameState
from characteranimator.live import camera_body
from characteranimator.live.camera_body import CameraBody, Posture
from characteranimator.live.camera_face import Followed
from characteranimator.live.face import MOOD_BESIDE_CAMERA, FaceNow, LiveFace
from characteranimator.live.filming import LiveCamera
from characteranimator.live.gestures import Gestures
from characteranimator.live.hearing import Heard
from characteranimator.live.looking import Looking
from characteranimator.live.moves import MovePlayer, shaking
from characteranimator.live.spring import Spring
from characteranimator.performance.body import BodySolver
from characteranimator.performance.camera import CameraPath
from characteranimator.performance.choreography import (
    BODY_S,
    BREATHS_PER_SECOND,
    HAND_S,
    Choreography,
)
from characteranimator.performance.cloth import Cloth
from characteranimator.performance.emphasis import pulse
from characteranimator.performance.face import FaceCurves
from characteranimator.performance.face_shapes import can_talk
from characteranimator.performance.footsteps import LEFT, RIGHT, plan_ground
from characteranimator.performance.hands import BY_FACE, CURL, FINGERS, HANDS, PALM, PLACE
from characteranimator.performance.mood_bearing import BEARING_S, BEARINGS, UPRIGHT
from characteranimator.performance.moods import CALM
from characteranimator.performance.move import BODY_CHANNELS
from characteranimator.performance.own_clips import ClipLayer, Run
from characteranimator.performance.plan import Walk
from characteranimator.performance.standpoint import LENS

SIDES = (LEFT, RIGHT)
WAVES = (1.0, 1.73, 2.61)  # a sum of these never quite repeats
# Slow drifts of the body: channel -> (hertz, size).
DRIFTS = {
    "forward": (0.09, 0.012),
    "side": (0.07, 0.012),
    "twist": (0.06, 0.03),
    "hip": (0.05, 0.012),
    "head_nod": (0.17, 0.012),
    "head_turn": (0.13, 0.025),
    "head_tilt": (0.11, 0.018),
}
HAND_DRIFT_HZ, HAND_DRIFT = (0.19, 0.23, 0.16), 0.007
# The head goes no further than this when a gesture comes on top of what a camera sees.
FOLLOWED_LIMITS = {"head_turn": 0.9, "head_nod": 0.6, "head_tilt": 0.55}
# What of a bend of the trunk reaches the head, after the neck has made up for some of it.
TRUNK_CARRIES = {"twist": 0.4, "forward": 0.4, "side": 0.5}
HEAD_ON_TRUNK = (("head_turn", "twist"), ("head_nod", "forward"), ("head_tilt", "side"))
LOWEST_CAMERA = np.radians(8)  # from further below, a character seems to look up
FINGER_DRIFT_HZ, FINGER_DRIFT = (0.21, 0.24, 0.27, 0.30), 0.03


class LivePerformer:
    """Stands on one spot, in front of a camera that can go round it. Moves and moods come from
    outside. A face that the user's own camera sees leads the head and the face."""

    def __init__(self, character: Character, fps: int, seed: int = 0):
        self._fps, self._size, self._frames = fps, character.proportions, 0
        self._random = np.random.default_rng(seed)
        self._moves = MovePlayer()
        self._gestures = Gestures(self._moves, self._random)
        has_eyes = character.skeleton.has("LeftEye") or character.skeleton.has("RightEye")
        self._face = LiveFace(character.shape_names(), fps, self._random, has_eyes)
        self._uses_jaw = not can_talk(character.shape_names())
        self._phases = self._random.uniform(0, 2 * np.pi, (len(BODY_CHANNELS) + 14, len(WAVES)))
        self._hands = {side: Spring(HAND_S, fps, HANDS["rest"].numbers()) for side in SIDES}
        self._gesturing = {side: Spring(BODY_S, fps, np.zeros(1)) for side in SIDES}
        self._body = Spring(BODY_S, fps, np.zeros(len(BODY_CHANNELS)))
        self._bearing = Spring(BEARING_S, fps, _bearing_of(CALM))
        self._mood = CALM
        self._nod_at, self._nod_size = -9.0, 0.0
        self._now = _empty_choreography(fps)
        # Numbers of its own, so that a view changes nothing about the acting.
        view_random = np.random.default_rng(seed + 1)
        self._camera = LiveCamera(self._size, fps, view_random)
        self._looking = Looking(self._size, fps, view_random)
        self._mirror, self._strength = True, 1.0
        self.show_view(LiveViewSettings())
        self._solver = BodySolver(character.skeleton, self._size, self._now)
        self._cloth = Cloth(character.skeleton, self._size, fps)
        ground = self._now.ground
        self._stance = {side: ground.feet[side].place[0].copy() for side in SIDES}
        shoulder = float(character.skeleton.at("LeftUpperArm")[0]) / self._size.arm
        self._seen_body, self._posture = CameraBody(fps, shoulder), camera_body.NOBODY
        self._own = character.clips
        self._clips = ClipLayer(character.skeleton, character.clips, [])
        self._cloth.settle(self._solver.pose(0))

    @property
    def time(self) -> float:
        return self._frames / self._fps

    @property
    def own_moves(self) -> tuple[str, ...]:
        """The animations in the character's own file that can be played like a move."""
        return self._own.names

    def play(self, move: str) -> None:
        """Do a move now. Raises ValueError when there is no such move."""
        now, clip = self.time, self._own.named(move)
        if clip is None:
            self._gestures.play(move, now)
        self._clips.runs = [run.cut(now) for run in self._clips.runs if run.end > now]
        if clip:
            self._clips.runs.append(Run.whole(clip, now))
            self._gestures.make_way(now, now + clip.seconds)

    def set_mood(self, mood: str) -> None:
        """Raises ValueError when there is no such mood."""
        self._face.set_mood(mood)
        self._mood = mood

    def show_view(self, view: LiveViewSettings) -> None:
        """The camera glides to a new view; before the first frame it is there at once."""
        self._view, self._filmed_from = view, None
        self._follow_face()
        self._go_to(view)

    def _go_to(self, view: ViewSettings) -> None:
        for part in (self._camera, self._looking):
            part.show(view, self.time, at_once=self._frames == 0)

    def _go_to_users_camera(self) -> None:
        """When the view asks for it and that place is known; otherwise back to the view itself."""
        place = self._users_camera if self._view.from_my_camera else None
        if place == self._filmed_from:
            return
        view = self._view.filmed_from(*np.degrees(place).tolist()) if place else self._view
        if place and self._filmed_from:
            self._camera.keep_up(view)
        else:
            self._go_to(view)
        self._filmed_from = place

    def follow(self, mirror: bool, strength: float) -> None:
        """How the character copies a seen face: `strength` 1 moves as far as the person does."""
        self._mirror, self._strength = mirror, strength
        self._follow_face()

    @property
    def _users_camera(self) -> tuple[float, float] | None:
        """The angle and height to film the character from. In a mirror it is the other side, and a
        camera that stands low only counts as a little below the eyes."""
        place = self._face.camera.camera_place
        if place is None:
            return None
        angle, height = place
        if height < 0:
            height = LOWEST_CAMERA * float(np.tanh(height / LOWEST_CAMERA))
        return -angle if self._mirror else angle, height

    def _follow_face(self) -> None:
        self._face.camera.follow(self._mirror, self._strength)
        self._face.camera.come_round(self._view.from_my_camera)

    def forget_camera(self) -> None:
        """It is gone or another one: what is straight ahead has to be found out again."""
        self._face.camera.find_straight()
        self._seen_body.forget_stance()

    def look_straight(self) -> None:
        """What the camera sees now becomes straight ahead, with a relaxed face."""
        self._face.camera.look_straight()
        self._seen_body.forget_stance()

    def act(
        self, heard: Heard, seen: FaceSeen | None = None, body: BodySeen | None = None
    ) -> FrameState:
        """The next frame, after the sound of the last one and with the person seen last."""
        time = self.time
        if heard.is_stressed:
            self._lean_on(time, heard.level)
        nod = self._nod_size * float(pulse(time, self._nod_at, 0.12, 0.42))
        face = self._face.act(time, heard, nod, seen)
        self._posture = self._seen_body.step(
            body,
            self._face.camera.straight,
            mirror=self._mirror,
            as_filmed=self._view.from_my_camera,
            has_limbs=self._view.body != "shoulders",
        )
        self._go_to_users_camera()
        self._film(time, heard.is_stressed, face.followed.share)
        self._pose_body(time, nod, face.followed)
        for side in SIDES:
            self._pose_hand(side, time, nod)
        self._show_face(face)
        if not self._clips.breathes:
            self._now.breath[0] = np.sin(2 * np.pi * BREATHS_PER_SECOND * time)
        self._frames += 1
        return self._frame(time, face)

    def _film(self, time: float, is_stressed: bool, led: float) -> None:
        camera, looking, now = self._camera, self._looking, self._now
        camera.step(time)
        looking.step(time, camera.eye, camera.angle, is_stressed, led)
        now.camera.eye[0], now.camera.target[0] = camera.eye, camera.target
        now.looked_at[0], now.head_aim[0] = looking.spot, looking.head_aim

    def _lean_on(self, time: float, level: float) -> None:
        """A nod, and when the hands are free now and then a small move."""
        self._nod_at, self._nod_size = time, self._random.uniform(0.6, 1.2)
        self._gestures.beat(level, time)

    def _drift(self, which: int, hertz: float, size: float, time: float) -> float:
        waves = np.sin(2 * np.pi * hertz * np.array(WAVES) * time + self._phases[which])
        return float(size * waves.sum() / 2)

    def _pose_body(self, time: float, nod: float, followed: Followed) -> None:
        moved = self._body.step(self._moves.body(time))
        bearing = self._bearing.step(_bearing_of(self._mood))
        for place, name in enumerate(BODY_CHANNELS):
            is_led = name in FOLLOWED_LIMITS
            mood_share = 1 - (1 - MOOD_BESIDE_CAMERA) * followed.share if is_led else 1
            value = moved[place] * (shaking(time) if name == "shake" else 1)
            value += bearing[place] * mood_share
            if name in DRIFTS:
                drift_share = 1 - followed.share if is_led else 1
                value += self._drift(place, *DRIFTS[name], time) * drift_share
            self._now.body[name][0] = value
        self._now.body["twist"][0] += self._looking.chest
        self._now.body["forward"][0] += 0.012 * nod
        self._now.body["head_nod"][0] += 0.055 * nod * (1 - followed.share)
        self._lead_body(self._posture)
        if followed.share:
            self._lead_head(followed)

    def _lead_body(self, posture: Posture) -> None:
        """The camera's trunk and legs take the place of the automatic ones."""
        body, ground = self._now.body, self._now.ground
        for name, value in posture.trunk.items():
            body[name][0] += (value - body[name][0]) * posture.trunk_share
        for name, value in (("sink", posture.sink), ("hip", posture.sideways)):
            body[name][0] += (value - body[name][0]) * posture.leg_share
        for side in SIDES:
            step = posture.steps.get(side, np.zeros(3)) * posture.leg_share
            ground.feet[side].place[0] = self._stance[side] + step

    def _lead_head(self, followed: Followed) -> None:
        """The seen head is measured against the room, and the trunk already carries a part."""
        trunk, share = self._posture.trunk, self._posture.trunk_share * followed.share
        carried = {name: trunk[way] * TRUNK_CARRIES[way] * share for name, way in HEAD_ON_TRUNK}
        seen = {
            "head_turn": followed.turn - carried["head_turn"],
            "head_nod": followed.nod - carried["head_nod"],
            "head_tilt": followed.tilt - carried["head_tilt"],
        }
        for name, limit in FOLLOWED_LIMITS.items():
            self._now.body[name][0] = clamp(self._now.body[name][0] + seen[name], -limit, limit)

    def _pose_hand(self, side: int, time: float, nod: float) -> None:
        goal, is_gesture = self._moves.hand(side, time)
        hand = self._hands[side].step(goal).copy()
        # The arm itself smooths these two, as real turns.
        hand[FINGERS], hand[PALM] = goal[FINGERS], goal[PALM]
        gesturing = float(self._gesturing[side].step(np.array([float(is_gesture)]))[0])
        away = 1 - hand[BY_FACE]
        beat = nod * gesturing * away
        hand[PLACE] += beat * np.array([0.012, -0.045, 0.035])
        hand[FINGERS.start + 1] -= beat * 0.4
        hand[FINGERS.start] += self._moves.wag(side, time)
        first = len(BODY_CHANNELS) + (0 if side == LEFT else 7)
        for axis, hertz in enumerate(HAND_DRIFT_HZ):
            hand[axis] += self._drift(first + axis, hertz, HAND_DRIFT, time) * away
        for finger, hertz in enumerate(FINGER_DRIFT_HZ):
            hand[CURL.start + finger] += self._drift(first + 3 + finger, hertz, FINGER_DRIFT, time)
        share = self._posture.arm_shares[side]
        if share:
            hand += (self._posture.arms[side] - hand) * share
        self._now.hands[side][0] = hand

    def _show_face(self, face: FaceNow) -> None:
        self._now.face.gaze[0] = face.gaze
        self._now.jaw[0] = face.opened if self._uses_jaw else 0.0

    def _frame(self, time: float, face: FaceNow) -> FrameState:
        camera, ground, leg = self._now.camera, self._now.ground, self._size.leg
        posed = self._solver.pose(0)
        bends = self._clips.dress(posed, time, ground.root[0] * leg, ground.facing[0])
        self._cloth.step(posed, bends)
        posed.follow_the_rest()
        own = self._clips.shapes(time)
        more = {name: max(value, face.shapes.get(name, 0.0)) for name, value in own.items()}
        return FrameState(
            bones=posed.matrices(),
            shapes={**face.shapes, **more},
            eye=camera.eye[0].copy(),
            target=camera.target[0].copy(),
            lens=float(camera.lens[0]),
            root=ground.root[0] * leg,
            feet=np.stack([ground.feet[side].place[0] for side in SIDES]) * leg,
        )


def _bearing_of(mood: str) -> np.ndarray:
    bearing = BEARINGS.get(mood, UPRIGHT)
    return np.array([getattr(bearing, name, 0.0) for name in BODY_CHANNELS])


def _empty_choreography(fps: int) -> Choreography:
    """A single frame, written over again and again. The body always poses frame 0 of it."""
    # The ground is planned over two frames, because its speeds need a next one.
    ground = plan_ground([Walk(0.0, 0.0, 0.0)], 2, fps)
    return Choreography(
        fps=fps,
        hands={side: HANDS["rest"].numbers()[None] for side in SIDES},
        body={name: np.zeros(1) for name in BODY_CHANNELS},
        head_aim=np.zeros(1),
        looked_at=np.array([[0.0, 1.5, 1.0]]),
        breath=np.zeros(1),
        ground=ground,
        camera=CameraPath(np.zeros((1, 3)), np.zeros((1, 3)), np.full(1, LENS)),
        face=FaceCurves({}, np.zeros((1, 2)), np.zeros(1)),
        stride=np.zeros(1),
        jaw=np.zeros(1),
    )
