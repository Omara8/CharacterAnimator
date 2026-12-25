"""Where the character looks: into the camera, or at a screen with glances into the camera."""

import numpy as np

from characteranimator.figure.maths import ease
from characteranimator.figure.proportions import MODEL_LANDMARKS, Proportions
from characteranimator.performance.directions import CAMERA, SCREEN
from characteranimator.performance.meaning import find_moments
from characteranimator.performance.plan import Look
from characteranimator.performance.speech import Phrase, Speech

GREETING_S = 1.8  # a video begins with a look into the camera
GLANCE_S = 1.6
GLANCE_GAP_S = 5.0
LEAST_AT_SCREEN_S = 0.8
RARELY_S = 14.0  # after this long at the screen they look up anyway
MATTERS = 0.75
EYES_TURN_S = 0.05
SCREEN_AWAY_M, SCREEN_BELOW_EYES_M = 1.0, 0.10


def screen_looks(speech: Speech) -> list[Look]:
    """At the screen, and into the camera for the words that matter or when a tag asks for it."""
    first = speech.phrases[0].start if speech.phrases else 0.0
    glances = [(0.0, first + GREETING_S)]
    for phrase in speech.phrases:
        asked = _asked_for(phrase)
        waited = phrase.start - glances[-1][1]
        if asked == CAMERA:
            glances.append((phrase.start, phrase.end))
        elif asked == SCREEN:
            begun, ends = glances[-1]
            glances[-1] = begun, min(ends, phrase.start)
        elif waited >= RARELY_S or (waited >= GLANCE_GAP_S and _matters(phrase)):
            glances.append((phrase.start, phrase.start + GLANCE_S))
    return [
        Look(round(time, 3), at)
        for begin, end in _joined(glances)
        for time, at in ((begin, CAMERA), (end, SCREEN))
    ]


def _joined(glances: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Makes one of those with less than a moment at the screen between them."""
    joined = glances[:1]
    for begin, end in glances[1:]:
        if begin - joined[-1][1] < LEAST_AT_SCREEN_S:
            joined[-1] = joined[-1][0], max(end, joined[-1][1])
        else:
            joined.append((begin, end))
    return joined


def camera_looks(speech: Speech) -> list[Look]:
    """Into the camera, except where a tag asks for the screen."""
    looks = [Look(0.0, CAMERA)]
    for phrase in speech.phrases:
        at = SCREEN if _asked_for(phrase) == SCREEN else CAMERA
        if at != looks[-1].at:
            looks.append(Look(round(phrase.start, 3), at))
    return looks


def _asked_for(phrase: Phrase) -> str:
    return phrase.words[0].tag.lower()


def _matters(phrase: Phrase) -> bool:
    return any(moment.weight >= MATTERS for moment in find_moments(phrase))


def screen_spot(size: Proportions) -> np.ndarray:
    """The middle of a screen, for someone who stands at the origin."""
    eyes = float(size.height(np.array(MODEL_LANDMARKS[3])))
    return np.array([0.0, eyes - SCREEN_BELOW_EYES_M, SCREEN_AWAY_M])


def looked_at(
    looks: list[Look], eye: np.ndarray, root: np.ndarray, size: Proportions, fps: int
) -> np.ndarray:
    """The spot that is looked at on every frame. `eye` is where the camera is."""
    if not looks:
        return eye
    time = np.arange(len(eye)) / fps
    which = np.maximum(np.searchsorted([look.time for look in looks], time, "right") - 1, 0)
    at_camera = np.array([look.at == "camera" for look in looks], float)[which]
    share = ease(at_camera, EYES_TURN_S, fps)[:, None]
    return between(root + screen_spot(size), eye, share)


def between(screen: np.ndarray, eye: np.ndarray, share: np.ndarray | float) -> np.ndarray:
    """From the screen (0) to the camera (1)."""
    return screen + (eye - screen) * share
