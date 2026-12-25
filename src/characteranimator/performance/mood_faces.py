"""What each mood looks like on a face. This is data for `face.py`.

`Left` and `Right` are the character's own sides, and are added to names ending in `*`. A one-sided
smile is stronger on the left, because a model with a single smile shape follows that side. No mood
opens the jaw: the lips could then not close for an m, b or p.
"""

from characteranimator.performance.moods import CALM

# mood -> shape -> amount, in the names of the 52 ARKit shapes.
MOOD_FACES: dict[str, dict[str, float]] = {
    "happy": {"mouthSmile*": 0.5, "cheekSquint*": 0.35, "browOuterUp*": 0.25, "eyeSquint*": 0.15},
    "smug": {
        "mouthSmileLeft": 0.55,
        "mouthSmileRight": 0.18,
        "browOuterUpRight": 0.65,
        "browDownLeft": 0.25,
        "eyeSquint*": 0.35,
        "cheekSquintLeft": 0.4,
    },
    "surprised": {"browInnerUp": 0.75, "browOuterUp*": 0.55, "eyeWide*": 0.5},
    "angry": {"browDown*": 0.75, "eyeSquint*": 0.4, "noseSneer*": 0.35, "mouthFrown*": 0.1},
    "sad": {"browInnerUp": 0.7, "mouthFrown*": 0.4, "eyeSquint*": 0.15},
    CALM: {"browInnerUp": 0.06},
    "excited": {
        "mouthSmile*": 0.75,
        "cheekSquint*": 0.4,
        "browInnerUp": 0.45,
        "browOuterUp*": 0.6,
        "eyeWide*": 0.35,
    },
    "laugh": {
        "mouthSmile*": 0.9,
        "cheekSquint*": 0.8,
        "eyeSquint*": 0.7,
        "browInnerUp": 0.25,
        "noseSneer*": 0.15,
    },
    "cunning": {"mouthSmile*": 0.35, "browDown*": 0.5, "eyeSquint*": 0.6},
    "shocked": {
        "browInnerUp": 1.0,
        "browOuterUp*": 0.9,
        "eyeWide*": 1.0,
        "mouthStretch*": 0.4,
    },
    "cringe": {
        "mouthStretch*": 1.0,
        "eyeSquint*": 0.8,
        "eyeBlink*": 0.15,
        "browInnerUp": 0.65,
        "noseSneer*": 0.25,
        "cheekSquint*": 0.4,
    },
    "disappointed": {
        "mouthFrown*": 0.7,
        "mouthShrugLower": 0.4,
        "mouthPress*": 0.3,
        "eyeBlink*": 0.14,
        "browInnerUp": 0.3,
    },
    "proud": {
        "mouthSmile*": 0.35,
        "mouthPress*": 0.35,
        "browOuterUp*": 0.45,
        "eyeBlink*": 0.18,
    },
    "hopeful": {"browInnerUp": 0.75, "mouthSmile*": 0.35, "eyeWide*": 0.35},
    "playful": {
        "mouthSmileLeft": 0.75,
        "mouthSmileRight": 0.4,
        "browOuterUpLeft": 0.7,
        "eyeSquintRight": 0.8,
        "cheekSquintRight": 0.7,
    },
    "tender": {
        "mouthSmile*": 0.28,
        "browInnerUp": 0.4,
        "eyeBlink*": 0.2,
        "cheekSquint*": 0.25,
    },
    "serious": {"browDown*": 0.45, "mouthPress*": 0.35},
    "confused": {
        "browDownLeft": 0.65,
        "browOuterUpRight": 0.5,
        "browInnerUp": 0.25,
        "eyeSquintLeft": 0.45,
        "mouthPucker": 0.3,
        "mouthLeft": 0.25,
    },
    "skeptical": {
        "browOuterUpLeft": 0.95,
        "browDownRight": 0.3,
        "eyeBlink*": 0.15,
        "mouthFrown*": 0.35,
        "mouthPress*": 0.3,
    },
    "suspicious": {"eyeSquint*": 1.0, "browDown*": 0.3, "mouthPress*": 0.3, "mouthRight": 0.6},
    "worried": {
        "browInnerUp": 1.0,
        "eyeWide*": 0.35,
        "mouthStretch*": 0.35,
        "mouthFrown*": 0.25,
    },
    "embarrassed": {
        "mouthSmile*": 0.35,
        "mouthStretch*": 0.4,
        "browInnerUp": 0.6,
        "cheekSquint*": 0.45,
        "eyeSquint*": 0.35,
    },
    "bored": {
        "eyeBlink*": 0.33,
        "browOuterUp*": 0.3,
        "mouthLeft": 0.4,
        "mouthPress*": 0.25,
    },
    "tired": {"eyeBlink*": 0.4, "browInnerUp": 0.5, "mouthFrown*": 0.15},
    "disgusted": {
        "noseSneer*": 0.9,
        "mouthUpperUp*": 0.25,
        "mouthFrown*": 0.4,
        "browDown*": 0.45,
        "eyeSquint*": 0.45,
    },
}

# The same moods for models that only have ready-made faces, as VRM characters do. Six moods
# are not here: they reach such models through the closest single shapes.
READY_MADE_FACES: dict[str, dict[str, float]] = {
    "excited": {"happy": 0.55, "surprised": 0.3},
    "laugh": {"happy": 0.8},
    "cunning": {"happy": 0.3, "angry": 0.35},
    "shocked": {"surprised": 0.8},
    "cringe": {"sad": 0.3, "angry": 0.25, "eyeBlink*": 0.25},
    "disappointed": {"sad": 0.6},
    "proud": {"relaxed": 0.4, "happy": 0.2},
    "hopeful": {"happy": 0.25, "surprised": 0.3},
    "playful": {"happy": 0.45, "relaxed": 0.25, "eyeBlinkRight": 0.3},
    "tender": {"relaxed": 0.65},
    "serious": {"angry": 0.22},
    "confused": {"surprised": 0.25, "angry": 0.2, "eyeBlinkLeft": 0.25},
    "skeptical": {"angry": 0.2, "surprised": 0.2, "eyeBlink*": 0.15},
    "suspicious": {"angry": 0.3, "eyeBlink*": 0.35},
    "worried": {"sad": 0.4, "surprised": 0.35},
    "embarrassed": {"sad": 0.3, "happy": 0.3},
    "bored": {"relaxed": 0.25, "eyeBlink*": 0.4},
    "tired": {"sad": 0.25, "eyeBlink*": 0.5},
    "disgusted": {"angry": 0.45, "sad": 0.35},
}
