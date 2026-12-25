"""Plants the feet: turns walks into single steps, and steps into foot and body paths."""

from dataclasses import dataclass, replace

import numpy as np

from characteranimator.figure.maths import blur, smooth_step
from characteranimator.performance.plan import Walk

LEFT, RIGHT = 1, -1
LONG_WALK_M = 1.5
LONG_STRIDE_M, SHORT_STRIDE_M = 0.62, 0.30
LONG_STEP_S, SHORT_STEP_S = 0.56, 0.52
SWING_S = 0.42
STANDING_HALF_WIDTH_M, WALKING_HALF_WIDTH_M = 0.135, 0.10
STANDING_TOE_OUT, WALKING_TOE_OUT = 0.17, 0.02
BACKING_OFF = 0.15  # going back more than this share of the way sideways
STRAIGHT_M = 0.05  # a walk that goes less than this to the side counts as straight
LIFT_M = 0.085
TURN_TO_TRAVEL = 0.6  # how far the body turns towards a sideways walk
HEEL_OFF_S = 0.17


@dataclass(frozen=True)
class Step:
    lands: float
    foot: int
    x: float
    z: float
    facing: float


@dataclass(frozen=True)
class FootPath:
    """One row per frame: where the foot is, its facing, and heel (+) or toe (-) lift."""

    place: np.ndarray
    facing: np.ndarray
    pitch: np.ndarray


@dataclass(frozen=True)
class GroundPlan:
    feet: dict[int, FootPath]
    root: np.ndarray  # x, 0, z of the body per frame
    facing: np.ndarray
    walking: np.ndarray  # 0 standing .. 1 walking
    support: np.ndarray  # -1..1, positive while standing on the left foot


def _backs_off(dx: float, dz: float) -> bool:
    return dz < -BACKING_OFF * abs(dx)


def _travel_facing(dx: float, dz: float, facing: float) -> float:
    """Turn towards a sideways walk; small and backward moves keep facing the viewer."""
    if abs(dx) < 0.2 or abs(dz) > abs(dx) * 3 or _backs_off(dx, dz):
        return facing
    return facing * 0.4 + float(np.sign(dx)) * np.pi / 2 * TURN_TO_TRAVEL


def _footfall(spot: Walk, foot: int, time: float, half_width: float, toe_out: float) -> Step:
    """One foot beside the middle of a spot, as if standing there turned by its facing."""
    x = spot.x + float(np.cos(spot.facing)) * half_width * foot
    z = spot.z - float(np.sin(spot.facing)) * half_width * foot
    return Step(time, foot, x, z, spot.facing + toe_out * foot)


def _standing(spot: Walk, foot: int, time: float) -> Step:
    return _footfall(spot, foot, time, STANDING_HALF_WIDTH_M, STANDING_TOE_OUT)


def _passing(spot: Walk, foot: int, time: float) -> Step:
    return _footfall(spot, foot, time, WALKING_HALF_WIDTH_M, WALKING_TOE_OUT)


def _lead_foot(dx: float, last_foot: int) -> int:
    """The foot on the side they go to; straight ahead, simply the other one."""
    if abs(dx) < STRAIGHT_M:
        return -last_foot
    return LEFT if dx > 0 else RIGHT


def _on_the_way(dx: float, dz: float, last_foot: int) -> list[tuple[int, float]]:
    """(foot, share of the way) for every step before the last two, which end the walk.

    Sideways, the foot on that side goes first and also arrives first. Backing off, each foot
    closes up to the other instead of passing it. Either way the legs never cross.
    """
    distance = float(np.hypot(dx, dz))
    stride = LONG_STRIDE_M if distance > LONG_WALK_M else SHORT_STRIDE_M
    count = max(1, int(np.ceil(distance / stride - 0.2)))
    first = _lead_foot(dx, last_foot)
    if _backs_off(dx, dz):
        return [(foot, k / count) for k in range(1, count) for foot in (first, -first)]
    if abs(dx) >= STRAIGHT_M:
        count += (count + 1) % 2
    return [(first if k % 2 else -first, k / count) for k in range(1, count)]


def _steps_between(here: Walk, there: Walk, last: Step) -> list[Step]:
    dx, dz = there.x - here.x, there.z - here.z
    seconds = LONG_STEP_S if np.hypot(dx, dz) > LONG_WALK_M else SHORT_STEP_S
    facing = _travel_facing(dx, dz, there.facing)
    time = max(there.time, last.lands + 0.05) + SWING_S
    steps = []
    for foot, share in _on_the_way(dx, dz, last.foot):
        spot = replace(there, x=here.x + dx * share, z=here.z + dz * share, facing=facing)
        steps.append(_passing(spot, foot, time))
        last, time = steps[-1], time + seconds
    lead = _lead_foot(dx, last.foot)
    return [*steps, _standing(there, lead, time), _standing(there, -lead, time + seconds)]


def plan_steps(walks: list[Walk]) -> list[Step]:
    here = walks[0]
    in_stride = len(walks) > 1 and walks[1].time <= here.time
    place = _passing if in_stride else _standing
    steps = [place(here, foot, here.time - 1) for foot in (LEFT, RIGHT)]
    for there in walks[1:]:
        steps += _steps_between(here, there, steps[-1])
        here = there
    return steps


def _foot_path(steps: list[Step], time: np.ndarray) -> FootPath:
    first = steps[0]
    place = np.tile([first.x, 0.0, first.z], (len(time), 1))
    facing, pitch = np.full(len(time), first.facing), np.zeros(len(time))
    for start, end in zip(steps, steps[1:], strict=False):
        since = time - (end.lands - SWING_S)
        progress = since / SWING_S
        moved, going = smooth_step(progress), progress > 0
        place[going, 0] = (start.x + (end.x - start.x) * moved)[going]
        place[going, 2] = (start.z + (end.z - start.z) * moved)[going]
        facing[going] = (start.facing + (end.facing - start.facing) * moved)[going]
        dx, dz = end.x - start.x, end.z - start.z
        size = min(1.0, float(np.hypot(dx, dz)) / 0.9 + 0.2)
        swinging = going & (progress < 1)
        place[swinging, 1] = LIFT_M * size * np.sin(np.pi * progress[swinging]) ** 1.2
        if np.cos(end.facing) * dz + np.sin(end.facing) * dx > 0.2:
            pitch += size * _heel_and_toe(since)
    return FootPath(place, facing, pitch)


def _heel_and_toe(since: np.ndarray) -> np.ndarray:
    """A forward step: the heel peels off before the swing, the toe is up at landing."""
    peel = np.where(
        (since > -HEEL_OFF_S) & (since <= 0), smooth_step((since + HEEL_OFF_S) / HEEL_OFF_S), 0
    )
    early = SWING_S * 0.45
    follow_through = np.where((since > 0) & (since < early), 1 - smooth_step(since / early), 0)
    late = SWING_S * 0.55
    toe_up = np.where(
        (since > late) & (since <= SWING_S), smooth_step((since - late) / (SWING_S - late)), 0
    )
    flatten = np.where(
        (since > SWING_S) & (since < SWING_S + 0.11), 1 - smooth_step((since - SWING_S) / 0.11), 0
    )
    return 0.62 * (peel + follow_through) - 0.30 * (toe_up + flatten)


def plan_ground(walks: list[Walk], frames: int, fps: int) -> GroundPlan:
    time = np.arange(frames) / fps
    steps = plan_steps(walks)
    feet = {foot: _foot_path([s for s in steps if s.foot == foot], time) for foot in (LEFT, RIGHT)}
    middle = (feet[LEFT].place + feet[RIGHT].place) / 2
    root = np.zeros((frames, 3))
    for axis in (0, 2):
        root[:, axis] = blur(blur(middle[:, axis], 0.13, fps), 0.13, fps)
    facing = blur((feet[LEFT].facing + feet[RIGHT].facing) / 2, 0.17, fps)
    speed = np.hypot(np.gradient(root[:, 0]), np.gradient(root[:, 2])) * fps
    in_air = {foot: (feet[foot].place[:, 1] > 0.005).astype(float) for foot in feet}
    return GroundPlan(
        feet=feet,
        root=root,
        facing=facing,
        walking=blur(np.clip(speed / 0.8, 0, 1), 0.12, fps),
        support=blur(in_air[RIGHT] - in_air[LEFT], 0.09, fps),
    )
