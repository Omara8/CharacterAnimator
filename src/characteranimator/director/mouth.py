"""The mouth: Rhubarb's mouth shapes and the voice's loudness become `mouth_open` per frame."""

import numpy as np

from characteranimator.config import DirectorSettings

RMS_HOP_S = 0.01
LOUD_PERCENTILE = 95


def smooth_damp(targets: np.ndarray, smooth_time: float, dt: float) -> np.ndarray:
    """Follow `targets` with a critically damped spring (no overshoot, no hard minimum hold)."""
    omega = 2.0 / smooth_time
    x = omega * dt
    decay = 1.0 / (1.0 + x + 0.48 * x * x + 0.235 * x * x * x)
    out = np.empty_like(targets, dtype=np.float64)
    position, velocity = float(targets[0]), 0.0
    for index, target in enumerate(targets):
        change = position - target
        temp = (velocity + omega * change) * dt
        velocity = (velocity - omega * temp) * decay
        position = target + (change + temp) * decay
        out[index] = position
    return out


def loudness(samples: np.ndarray, sample_rate: int) -> tuple[np.ndarray, np.ndarray]:
    """Short-time RMS of the voice about every 10 ms: (times in seconds, values)."""
    mono = samples.mean(axis=1) if samples.ndim > 1 else samples
    hop = max(1, round(RMS_HOP_S * sample_rate))
    windows = len(mono) // hop
    trimmed = mono[: windows * hop].reshape(windows, hop).astype(np.float64)
    rms = np.sqrt((trimmed**2).mean(axis=1))
    return (np.arange(windows) + 0.5) * hop / sample_rate, rms


def mouth_curve(
    cues: list[dict],
    rms_times: np.ndarray,
    rms: np.ndarray,
    n_frames: int,
    fps: int,
    settings: DirectorSettings,
) -> np.ndarray:
    """`mouth_open` (0..1) for every frame.

    Each Rhubarb shape has a target openness. The voice's loudness scales it between the floor and
    1.0 so quiet syllables open less. The curve is shifted earlier by the lead time and smoothed.
    """
    starts = np.array([cue["start"] for cue in cues])
    openness = np.array([settings.shape_openness[cue["value"]] for cue in cues])
    times = np.arange(n_frames) / fps + settings.mouth_lead_ms / 1000.0
    index = np.clip(np.searchsorted(starts, times, side="right") - 1, 0, len(cues) - 1)
    target = openness[index]
    loud = np.percentile(rms, LOUD_PERCENTILE) if len(rms) and rms.max() > 0 else 1.0
    level = np.clip(np.interp(times, rms_times, rms) / loud, 0.0, 1.0) if len(rms) else 1.0
    scale = settings.loudness_floor + (1.0 - settings.loudness_floor) * level
    smooth = smooth_damp(target * scale, settings.mouth_smooth_ms / 1000.0, 1.0 / fps)
    return np.clip(smooth, 0.0, 1.0)


def snap_mouth(
    values: np.ndarray, levels: list[float], hysteresis: float, min_hold_frames: int
) -> np.ndarray:
    """Hold `mouth_open` on one of the puppet's mouth levels, so only one mouth picture shows.

    The level changes only when the value has gone past the halfway point to the next level by
    `hysteresis` (so it does not flicker at a boundary), and each level is kept for at least
    `min_hold_frames` frames.
    """
    ladder = np.array(sorted(set(levels)))
    out = np.empty(len(values))
    current = int(np.argmin(np.abs(ladder - values[0])))
    held = min_hold_frames
    for index, value in enumerate(values):
        held += 1
        if held >= min_hold_frames:
            target = int(np.argmin(np.abs(ladder - value)))
            if target != current:
                edge = (ladder[current] + ladder[target]) / 2
                direction = 1 if target > current else -1
                if direction * (value - edge) >= hysteresis:
                    current, held = target, 0
        out[index] = ladder[current]
    return out
