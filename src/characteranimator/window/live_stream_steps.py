"""The words that say how the live character gets into Streamlabs Desktop or OBS Studio."""

PICTURE_STEPS = (
    "Press Start above, with no background chosen.",
    "In your scene, add a source of the kind Spout2 Capture.",
    "As the sender, choose “CharacterAnimator Live”.",
    "Set the composite mode to “Premultiplied Alpha”.",
)
PICTURE_NOTE = (
    "Streamlabs Desktop has this kind of source. OBS Studio needs the free Spout2 plugin."
)
SOUND_STEPS = (
    "Add a second source, of the kind Browser Source. In OBS Studio it is called Browser.",
    "Tick “Local file”, press Browse, and paste what the button below copies as the file name.",
    "Tick “Control audio via …”. The voice then gets its own slider, and you do not hear yourself.",
)
SOUND_NOTE = "This source shows nothing. Leave it switched on, or the voice does not go out."
NOT_TWICE = "Do not add your microphone in Streamlabs or OBS as well, or you are heard twice."
