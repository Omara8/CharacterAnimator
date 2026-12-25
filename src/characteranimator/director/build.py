"""Builds `curves.npz` and the director report from the timing results and the puppet's rig."""

import numpy as np

from characteranimator.config import DirectorSettings
from characteranimator.director.motion import (
    blinks,
    crossfade,
    layer_motion,
    pose_changes,
    pose_parameters,
    stressed_words,
)
from characteranimator.director.mouth import loudness, mouth_curve, snap_mouth
from characteranimator.puppet.curves import Curves
from characteranimator.puppet.rig import Rig, expression_levels


def build_curves(
    rig: Rig,
    words: list[dict],
    cues: list[dict],
    samples: np.ndarray,
    sample_rate: int,
    fps: int,
    settings: DirectorSettings,
) -> tuple[Curves, dict]:
    """Returns the curves and a report of what the director did."""
    n_frames = round(len(samples) / sample_rate * fps)
    rms_times, rms = loudness(samples, sample_rate)
    levels = sorted(
        {
            value
            for expression in rig.expressions.values()
            for _, value in expression_levels(expression, rig.mouth_values)
        }
    )
    mouth = snap_mouth(
        mouth_curve(cues, rms_times, rms, n_frames, fps, settings),
        levels,
        settings.mouth_hysteresis,
        settings.mouth_min_hold_frames,
    )
    changes = pose_changes(words, fps, settings)
    params = layer_motion(
        rig,
        pose_parameters(rig, changes, fps, n_frames, settings),
        words,
        (rms_times, rms),
        n_frames,
        fps,
        settings,
    )
    expressions = list(rig.expressions)
    base = rig.poses["base"]
    expression_changes = [(c.frame, rig.poses[c.pose].expression) for c in changes]
    expression_from, expression_to, expression_mix = crossfade(
        expressions, base.expression, expression_changes, n_frames, settings.crossfade_frames
    )
    hand_names = list(rig.hand_poses)
    hands = {}
    for side in ("L", "R"):
        attribute = f"hand_{side}"
        initial = getattr(base, attribute)
        if initial is not None:
            hand_changes = [
                (c.frame, getattr(rig.poses[c.pose], attribute) or initial) for c in changes
            ]
            hands[side] = crossfade(
                hand_names, initial, hand_changes, n_frames, settings.crossfade_frames
            )
    curves = Curves(
        fps=fps,
        params={name: values.astype(np.float32) for name, values in params.items()},
        expression_names=expressions,
        expression_from=expression_from,
        expression_to=expression_to,
        expression_mix=expression_mix,
        hand_names=hand_names,
        hand_L=hands.get("L"),
        hand_R=hands.get("R"),
        mouth_open=mouth.astype(np.float32),
        blink=blinks(changes, n_frames, fps, settings).astype(np.float32),
    )
    return curves, report(curves, words, changes, settings)


def report(curves: Curves, words: list[dict], changes: list, settings: DirectorSettings) -> dict:
    """Per-parameter minimum, maximum and largest change between two frames, plus the counts."""
    parameters = {
        name: {
            "min": round(float(values.min()), 4),
            "max": round(float(values.max()), 4),
            "max_change_per_frame": round(float(np.abs(np.diff(values)).max()), 4)
            if len(values) > 1
            else 0.0,
        }
        for name, values in curves.params.items()
    }
    return {
        "frames": curves.n_frames,
        "fps": curves.fps,
        "pose_changes": [
            {"word": c.word, "pose": c.pose, "word_start_s": c.start, "frame": c.frame}
            for c in changes
        ],
        "stressed_words": [words[i]["word"] for i in stressed_words(words, settings)],
        "blinks": int(((curves.blink[1:] > 0) & (curves.blink[:-1] == 0)).sum()),
        "mouth_state_changes": int(np.count_nonzero(np.diff(curves.mouth_open))),
        "mouth_open": {
            "min": round(float(curves.mouth_open.min()), 4),
            "max": round(float(curves.mouth_open.max()), 4),
            "max_change_per_frame": round(float(np.abs(np.diff(curves.mouth_open)).max()), 4)
            if curves.n_frames > 1
            else 0.0,
        },
        "parameters": parameters,
    }
