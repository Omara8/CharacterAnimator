"""The words the speaker leans on, and the small nods and brow lifts that go with them."""

import numpy as np

from characteranimator.performance.speech import Speech

NODS_PER_SECOND = 0.45
SHORTEST_GAP_S = 0.7
SHORT_WORD_LETTERS = 3


def pulse(time: np.ndarray, at: float, rise: float, fall: float) -> np.ndarray:
    """0 to 1 in `rise` seconds, back to 0 in `fall` seconds."""
    since = time - at
    up = np.sin(np.pi / 2 * np.clip(since / rise, 0, 1)) ** 2
    down = np.cos(np.pi / 2 * np.clip((since - rise) / fall, 0, 1)) ** 2
    return np.where(since < rise, up, down)


def stressed_times(speech: Speech) -> list[float]:
    words = speech.words
    scores = [
        speech.loudness_during(word)
        * min(word.end - word.start, 0.6)
        * (1.0 if len(word.text) > SHORT_WORD_LETTERS else 0.5)
        for word in words
    ]
    wanted = int(speech.duration * NODS_PER_SECOND)
    times: list[float] = []
    for index in np.argsort(scores)[::-1][:wanted]:
        start = words[index].start
        if all(abs(start - other) > SHORTEST_GAP_S for other in times):
            times.append(start)
    return sorted(times)


def nods_and_brows(
    speech: Speech, time: np.ndarray, random: np.random.Generator
) -> tuple[np.ndarray, np.ndarray]:
    nod, brow = np.zeros(len(time)), np.zeros(len(time))
    for at in stressed_times(speech):
        size = random.uniform(0.6, 1.2)
        nod = np.maximum(nod, size * pulse(time, at - 0.05, 0.16, 0.42))
        brow = np.maximum(brow, size * pulse(time, at - 0.13, 0.14, 0.45))
    return nod, brow
