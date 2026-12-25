"""Body motion: pose changes, crossfades, emphasis, blinking, breathing, sway and the cape."""

from dataclasses import dataclass

import numpy as np

from characteranimator.config import DirectorSettings
from characteranimator.director.mouth import smooth_damp
from characteranimator.puppet.rig import Rig

OVERSHOOT = 0.3
NOD_SECONDS = 0.25
SPEECH_SMOOTH_S = 0.4
TILT_HZ = 0.45
WEIGHT_SHIFT_SMOOTH_S = 0.8
LOUD_PERCENTILE = 95
RIGHT_ROLES = ("arm_upper_R", "arm_lower_R", "hand_R")
SWAY_HZ = (0.13, 0.31)
SUBSTEPS = 4


@dataclass(frozen=True)
class PoseChange:
    word_index: int
    word: str
    pose: str
    start: float  # when the first word after the tag starts
    time: float  # when the move begins: the word start minus the anticipation
    frame: int


def pose_changes(words: list[dict], fps: int, settings: DirectorSettings) -> list[PoseChange]:
    """One change wherever a word's tag differs from the tag before it (`base` before the first)."""
    changes = []
    previous = "base"
    for index, word in enumerate(words):
        if word["tag"] != previous:
            time = max(0.0, word["start"] - settings.anticipation_s)
            changes.append(
                PoseChange(index, word["word"], word["tag"], word["start"], time, round(time * fps))
            )
            previous = word["tag"]
    return changes


def ease(progress: np.ndarray) -> np.ndarray:
    """Start gently, speed up, slow down and settle: with a slight pull-back and a slight overshoot.

    This is the standard "ease in and out with back" curve with a small strength, so a move never
    snaps into motion and never lands with a jolt. It finishes at exactly 1.
    """
    x = np.clip(progress, 0.0, 1.0)
    c2 = OVERSHOOT * 1.525
    first = ((2 * x) ** 2 * ((c2 + 1) * 2 * x - c2)) / 2
    second = ((2 * x - 2) ** 2 * ((c2 + 1) * (2 * x - 2) + c2) + 2) / 2
    return np.where(x < 0.5, first, second)


def pose_parameters(
    rig: Rig, changes: list[PoseChange], fps: int, n_frames: int, settings: DirectorSettings
) -> dict[str, np.ndarray]:
    """Every parameter's value over time, easing from pose to pose at each change.

    A change that arrives mid-move starts from wherever the previous move had reached.
    """
    times = np.arange(n_frames) / fps
    duration = settings.pose_transition_s
    tracks = {}
    for name, parameter in rig.parameters.items():
        base = float(rig.poses["base"].params.get(name, parameter.default))
        track = np.full(n_frames, base, dtype=np.float64)
        previous_start, previous_origin, previous_target = 0.0, base, base
        starts = [change.time for change in changes] + [np.inf]
        for index, change in enumerate(changes):
            start = starts[index]
            reached = float(ease(np.array([(start - previous_start) / duration]))[0])
            origin = previous_origin + (previous_target - previous_origin) * reached
            target = float(rig.poses[change.pose].params.get(name, parameter.default))
            mask = (times >= start) & (times < starts[index + 1])
            track[mask] = origin + (target - origin) * ease((times[mask] - start) / duration)
            previous_start, previous_origin, previous_target = start, origin, target
        tracks[name] = np.clip(track, *parameter.range)
    return tracks


def crossfade(
    names: list[str], initial: str, changes: list[tuple[int, str]], n_frames: int, frames: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """From, to and mix per frame for a sprite swap (expression or hand pose).

    Each change fades over `frames` frames. A change that interrupts a fade starts from whichever
    side is currently stronger.
    """
    first = np.full(n_frames, names.index(initial), dtype=np.int32)
    second = first.copy()
    mix = np.zeros(n_frames, dtype=np.float32)
    current_from = current_to = names.index(initial)
    start_frame, pending = 0, list(changes)
    progress = 1.0
    for frame in range(n_frames):
        while pending and pending[0][0] <= frame:
            _, pose = pending.pop(0)
            target = names.index(pose)
            if target != current_to:
                strongest = current_to if progress >= 0.5 else current_from
                current_from, current_to = strongest, target
                start_frame, progress = frame, 0.0
        if current_from != current_to:
            progress = min(1.0, (frame - start_frame + 1) / frames)
            first[frame], second[frame], mix[frame] = current_from, current_to, progress
            if progress >= 1.0:
                current_from = current_to
        else:
            first[frame] = second[frame] = current_to
    return first, second, mix


def stressed_words(words: list[dict], settings: DirectorSettings) -> list[int]:
    """Words that are long, or that come right before a pause."""
    stressed = []
    for index, word in enumerate(words):
        letters = sum(character.isalpha() for character in word["word"])
        gap = words[index + 1]["start"] - word["end"] if index + 1 < len(words) else 0.0
        if letters >= settings.stressed_word_letters or gap >= settings.pause_s:
            stressed.append(index)
    return stressed


def bump(times: np.ndarray, start: float, length: float) -> np.ndarray:
    """A smooth 0 -> 1 -> 0 pulse beginning at `start`, exactly 0 everywhere else."""
    inside = (times >= start) & (times < start + length)
    return np.where(inside, np.sin(np.pi * (times - start) / length) ** 2, 0.0)


def blinks(
    changes: list[PoseChange],
    n_frames: int,
    fps: int,
    settings: DirectorSettings,
) -> np.ndarray:
    """Eyes-closed amount per frame: random blinks every 2 to 6 s, plus one at each pose change."""
    rng = np.random.default_rng(settings.seed)
    times = np.arange(n_frames) / fps
    starts = [change.time for change in changes]
    cursor = float(rng.uniform(settings.blink_min_s, settings.blink_max_s))
    while cursor < n_frames / fps:
        starts.append(cursor)
        cursor += float(rng.uniform(settings.blink_min_s, settings.blink_max_s))
    shut = np.zeros(n_frames)
    for start in starts:
        shut = np.maximum(shut, bump(times, start, settings.blink_duration_s))
    return shut


def parameter_for(rig: Rig, role: str, kind: str) -> str | None:
    """The parameter of a given type that moves the node playing a role, if the rig has one."""
    node = rig.roles.get(role)
    return next(
        (name for name, p in rig.parameters.items() if p.node == node and p.type == kind), None
    )


def speech_envelope(rms_times: np.ndarray, rms: np.ndarray, n_frames: int, fps: int) -> np.ndarray:
    """How loud the voice is at each frame, 0 (silent) to 1 (loudest), smoothed a little."""
    if not len(rms) or rms.max() <= 0:
        return np.zeros(n_frames)
    times = np.arange(n_frames) / fps
    level = np.clip(np.interp(times, rms_times, rms) / np.percentile(rms, LOUD_PERCENTILE), 0, 1)
    return _moving_average(level, round(0.08 * fps))


def _moving_average(values: np.ndarray, width: int) -> np.ndarray:
    width = max(1, width)
    padded = np.pad(values, (width // 2, width - 1 - width // 2), mode="edge")
    return np.convolve(padded, np.ones(width) / width, mode="valid")


def gesture_events(words: list[dict], settings: DirectorSettings) -> list[tuple[float, str]]:
    """When a gesture comes, and with which arm: at the start of each phrase and on stressed words.

    Events are at least `gesture_gap_s` apart and alternate between the left and right arm.
    """
    candidates = [0] if words else []
    candidates += [
        index
        for index in range(1, len(words))
        if words[index]["start"] - words[index - 1]["end"] >= settings.pause_s
    ]
    candidates = sorted(set(candidates) | set(stressed_words(words, settings)))
    events: list[tuple[float, str]] = []
    for index in candidates:
        start = words[index]["start"]
        if not events or start - events[-1][0] >= settings.gesture_gap_s:
            side = "R" if events and events[-1][1] == "L" else "L"
            events.append((start, side))
    return events


def weight_shift(
    times: np.ndarray, fps: int, rng: np.random.Generator, settings: DirectorSettings
) -> np.ndarray:
    """A slow, smooth wander between -1 and 1: the weight shifts every few seconds."""
    targets = np.zeros(len(times))
    cursor = 0
    while cursor < len(times):
        length = round(rng.uniform(settings.weight_shift_min_s, settings.weight_shift_max_s) * fps)
        targets[cursor : cursor + length] = rng.uniform(-1.0, 1.0)
        cursor += max(length, 1)
    return smooth_damp(targets, WEIGHT_SHIFT_SMOOTH_S, 1.0 / fps)


def delayed(values: np.ndarray, frames: int) -> np.ndarray:
    """The same curve, `frames` frames later (the first value is held)."""
    if frames <= 0:
        return values
    return np.concatenate([np.full(frames, values[0]), values[:-frames]])


def layer_motion(
    rig: Rig,
    tracks: dict[str, np.ndarray],
    words: list[dict],
    loudness: tuple[np.ndarray, np.ndarray],
    n_frames: int,
    fps: int,
    settings: DirectorSettings,
) -> dict[str, np.ndarray]:
    """Add life on top of the pose tracks, so the body is never still.

    The right arm trails the left by a few frames. The head bobs and tilts with the voice.
    Each phrase gets a gesture, the weight shifts, the chest breathes, the arms drift a little,
    and the cape follows.
    """
    layers = _Layers(rig, tracks, n_frames, fps, settings)
    layers.trail_right_arm()
    layers.follow_voice(words, speech_envelope(*loudness, n_frames, fps))
    layers.shift_weight()
    layers.gesture(words)
    layers.drift_arms()
    layers.breathe()
    layers.sway_cape()
    return layers.within_range()


class _Layers:
    """The pose tracks with movement added on top. The order of the calls is part of the look:
    they share one source of random numbers."""

    def __init__(
        self,
        rig: Rig,
        tracks: dict[str, np.ndarray],
        n_frames: int,
        fps: int,
        settings: DirectorSettings,
    ):
        self._rig, self._fps, self._settings = rig, fps, settings
        self._times = np.arange(n_frames) / fps
        self._rng = np.random.default_rng(settings.seed + 1)
        self._tracks = {name: track.copy() for name, track in tracks.items()}

    def trail_right_arm(self) -> None:
        roles = self._rig.roles
        right_nodes = {roles[role] for role in RIGHT_ROLES if role in roles}
        lag = round(self._settings.right_lag_s * self._fps)
        for name, parameter in self._rig.parameters.items():
            if parameter.node in right_nodes:
                self._tracks[name] = delayed(self._tracks[name], lag)

    def follow_voice(self, words: list[dict], envelope: np.ndarray) -> None:
        settings, times = self._settings, self._times
        head = settings.head_motion
        speaking = _moving_average(envelope, round(SPEECH_SMOOTH_S * self._fps))
        if nod := self._parameter("head", "translate_y"):
            for index in stressed_words(words, settings):
                pulse = bump(times, words[index]["start"], NOD_SECONDS)
                self._add(nod, head * settings.nod_fraction, pulse)
            bob = envelope - speaking
            bob = bob / max(np.abs(bob).max(), 1e-9)
            self._add(nod, head * settings.speech_bob_fraction, bob)
        if tilt := self._parameter("head", "rotate"):
            phase = self._rng.uniform(0, 2 * np.pi)
            wave = np.sin(2 * np.pi * TILT_HZ * times + phase) * speaking
            self._add(tilt, head * settings.speech_tilt_fraction, wave)
            self._add(tilt, head * settings.sway_fraction, _noise(times, self._rng))

    def shift_weight(self) -> None:
        if lean := self._parameter("torso", "rotate"):
            settings = self._settings
            shift = weight_shift(self._times, self._fps, self._rng, settings)
            self._add(lean, settings.torso_motion * settings.weight_shift_fraction, shift)

    def gesture(self, words: list[dict]) -> None:
        settings = self._settings
        shares = {
            "arm_upper": settings.gesture_shoulder_fraction,
            "arm_lower": settings.gesture_elbow_fraction,
        }
        for time, side in gesture_events(words, settings):
            pulse = bump(self._times, time, settings.gesture_s)
            for part, share in shares.items():
                if joint := self._parameter(f"{part}_{side}", "rotate"):
                    self._add(joint, settings.arm_motion * share, pulse)

    def drift_arms(self) -> None:
        share = self._settings.arm_motion * self._settings.arm_drift_fraction
        for role in ("arm_upper_L", "arm_upper_R", "arm_lower_L", "arm_lower_R"):
            if joint := self._parameter(role, "rotate"):
                self._add(joint, share, _noise(self._times, self._rng))

    def breathe(self) -> None:
        breath = self._parameter("torso", "scale_y")
        if not breath:
            return
        settings, parameter = self._settings, self._rig.parameters[breath]
        low, high = parameter.range
        room = min(high - parameter.default, parameter.default - low)
        wave = np.sin(2 * np.pi * settings.breathing_hz * self._times)
        self._tracks[breath] += settings.torso_motion * settings.breath_fraction * room * wave

    def sway_cape(self) -> None:
        cape, lean = self._parameter("back_layer", "sway"), self._parameter("torso", "rotate")
        if not (cape and lean):
            return
        shoulders = [self._parameter(role, "rotate") for role in ("arm_upper_L", "arm_upper_R")]
        drive = self._tracks[lean] + 0.05 * sum(self._tracks[name] for name in shoulders if name)
        settings = self._settings
        swing = _cape(drive, self._fps, settings) * settings.cape_gain * settings.cape_motion
        self._tracks[cape] += swing

    def within_range(self) -> dict[str, np.ndarray]:
        parameters = self._rig.parameters
        return {
            name: np.clip(values, *parameters[name].range) for name, values in self._tracks.items()
        }

    def _parameter(self, role: str, kind: str) -> str | None:
        return parameter_for(self._rig, role, kind)

    def _add(self, name: str, share: float, curve: np.ndarray) -> None:
        """`share` is how much of half the parameter's range the curve may use."""
        low, high = self._rig.parameters[name].range
        self._tracks[name] += share * ((high - low) / 2) * curve


def _noise(times: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Slow, smooth, repeatable wandering between -1 and 1 (a few sines with random phases)."""
    wave = sum(np.sin(2 * np.pi * hz * times + rng.uniform(0, 2 * np.pi)) for hz in SWAY_HZ)
    return wave / len(SWAY_HZ)


def _cape(lean: np.ndarray, fps: int, settings: DirectorSettings) -> np.ndarray:
    """A damped spring pulled by how fast the torso leans, so the cape lags and settles."""
    dt = 1.0 / fps / SUBSTEPS
    omega = 2 * np.pi * settings.cape_hz
    velocity_of_lean = np.gradient(lean) * fps
    position = speed = 0.0
    out = np.empty(len(lean))
    for index, push in enumerate(velocity_of_lean):
        for _ in range(SUBSTEPS):
            acceleration = -(omega**2) * position - 2 * settings.cape_damping * omega * speed - push
            speed += acceleration * dt
            position += speed * dt
        out[index] = position
    return out
