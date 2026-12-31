"""What a voice preset changes about a voice, and the presets that are always there."""

from pydantic import BaseModel, ConfigDict, Field

NORMAL = "normal"  # the id that stands for the untouched voice


class VoiceEffects(BaseModel):
    """The defaults leave a voice as it is."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    pitch: float = Field(0.0, ge=-12, le=12)  # semitones
    size: float = Field(0.0, ge=-1, le=1)  # of the speaker's body: -1 tiny, 1 gigantic
    bass: float = Field(0.0, ge=-12, le=12)  # decibels
    treble: float = Field(0.0, ge=-12, le=12)  # decibels
    gravel: float = Field(0.0, ge=0, le=1)  # how rough the vocal cords are
    robot: float = Field(0.0, ge=0, le=1)
    radio: float = Field(0.0, ge=0, le=1)
    echo: float = Field(0.0, ge=0, le=1)
    room: float = Field(0.0, ge=0, le=1)
    quiet_background: float = Field(0.0, ge=0, le=1)  # how firmly noise between words is muted

    @property
    def change_nothing(self) -> bool:
        return self == VoiceEffects()


class VoicePreset(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    effects: VoiceEffects = VoiceEffects()


READY_PRESETS: dict[str, VoicePreset] = {
    "giant": VoicePreset(
        name="Giant",
        effects=VoiceEffects(
            pitch=-5, size=0.5, bass=4, treble=-2, echo=0.1, room=0.25, quiet_background=0.4
        ),
    ),
    "deep": VoicePreset(
        name="Deep", effects=VoiceEffects(pitch=-3, size=0.2, bass=3, quiet_background=0.3)
    ),
    "small creature": VoicePreset(
        name="Small creature",
        effects=VoiceEffects(pitch=6, size=-0.6, bass=-4, treble=2, quiet_background=0.3),
    ),
    "robot": VoicePreset(
        name="Robot", effects=VoiceEffects(robot=0.8, treble=2, room=0.05, quiet_background=0.4)
    ),
    "old radio": VoicePreset(
        name="Old radio", effects=VoiceEffects(radio=0.9, bass=-3, quiet_background=0.2)
    ),
    "phone call": VoicePreset(
        name="Phone call", effects=VoiceEffects(radio=0.5, quiet_background=0.4)
    ),
    "big hall": VoicePreset(
        name="Big hall", effects=VoiceEffects(echo=0.2, room=0.8, quiet_background=0.3)
    ),
    "monster": VoicePreset(
        name="Monster",
        effects=VoiceEffects(
            pitch=-8, size=0.7, bass=5, treble=1, robot=0.25, room=0.15, quiet_background=0.5
        ),
    ),
}
