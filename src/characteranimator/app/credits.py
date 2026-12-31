"""Who made a character, and the line that thanks them in a video's description."""

from pydantic import BaseModel, ConfigDict

CREDITS_FILE = "character.json"


class Credits(BaseModel):
    """The content of character.json. Anything else in the file is kept."""

    model_config = ConfigDict(extra="allow")

    name: str = ""
    author: str = ""
    licence: str = ""
    source: str = ""  # usually the web address the character came from
    voice: str | None = None  # the id of the character's default voice


def credits_text(credits: Credits) -> str:
    """One line to paste in a video's description. Empty when there is nobody to credit.

    It says that the character was animated because many licences ask to mention changes.
    """
    if not (credits.author or credits.licence or credits.source):
        return ""
    line = f'Character: "{credits.name}"' if credits.name else "Character"
    if credits.author:
        line += f" by {credits.author}"
    if credits.source:
        line += f" ({credits.source})"
    if credits.licence:
        line += f", licence: {credits.licence}"
    return f"{line}. Animated with CharacterAnimator."
