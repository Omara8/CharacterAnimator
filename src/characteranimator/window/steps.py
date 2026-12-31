"""What each step of making a video is called, and what it does, in words for people."""

from characteranimator.window.icons import Drawing

STEPS = {
    "lines": ("Voices", "Speaks every line, to fit them to each other"),
    "voice": ("Voice", "Gets the voice ready"),
    "timing": ("Timing", "Finds when each word is said"),
    "acting": ("Acting", "Plans the movements, the face and the camera"),
    "director": ("Acting", "Plans the poses"),
    "overlay": ("Filming", "Draws every frame, see-through"),
    "film": ("Filming", "Draws every frame"),
    "render_encode": ("Filming", "Draws every frame, see-through"),
    "sound": ("Sound", "Gives the voice its final sound"),
    "export": ("Hand over", "Puts it where you asked"),
}

DRAWINGS = {
    "lines": Drawing.MICROPHONE,
    "voice": Drawing.MICROPHONE,
    "timing": Drawing.CLOCK,
    "acting": Drawing.PERSON,
    "director": Drawing.PERSON,
    "overlay": Drawing.CLAPPER,
    "film": Drawing.CLAPPER,
    "render_encode": Drawing.CLAPPER,
    "sound": Drawing.WAVES,
    "export": Drawing.OPEN_OUT,
}
