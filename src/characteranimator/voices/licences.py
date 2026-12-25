"""What each voice model's licence lets the user do with the voice it makes.

Only facts read on the model's official page are listed. Anything else is "unknown".
"""

from dataclasses import dataclass
from enum import Enum


class CommercialUse(Enum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Licence:
    statement: str
    commercial_use: CommercialUse

    @property
    def warning(self) -> str:
        """What to tell someone about to publish; empty when there is nothing to warn about."""
        return "" if self.commercial_use is CommercialUse.YES else self.statement


OMNIVOICE = Licence(
    "This voice model is for non-commercial use only (CC-BY-NC). Do not use its voice in videos "
    "that earn money, such as monetised YouTube videos.",
    CommercialUse.NO,
)
BREEZE = Licence(
    "This voice model is for research and non-commercial use only. Do not use its voice in videos "
    "that earn money, such as monetised YouTube videos.",
    CommercialUse.NO,
)
APACHE = Licence(
    "You may use this voice model's voice in videos that earn money (Apache 2.0).",
    CommercialUse.YES,
)
MIT = Licence(
    "You may use this voice model's voice in videos that earn money (MIT).", CommercialUse.YES
)
CREDIT_NEEDED = Licence(
    "You may use this voice model's voice in videos that earn money, as long as you credit its "
    "makers (CC-BY 4.0).",
    CommercialUse.YES,
)
UNKNOWN = Licence(
    "We could not confirm whether this voice model may be used in videos that earn money. Check "
    "its licence before you publish.",
    CommercialUse.UNKNOWN,
)

LICENCES = {
    "qwen3-tts-1.7b": APACHE,
    "omnivoice": OMNIVOICE,
    "omnivoice-subprocess": OMNIVOICE,
    "omnivoice-gguf": OMNIVOICE,
    "audiocpp": BREEZE,
    "voxcpm2": APACHE,
    "kittentts": APACHE,
    "moss-tts-v15": APACHE,
    "dots-tts": APACHE,
    "gpt-sovits": MIT,
    "pockettts": CREDIT_NEEDED,
}


def licence_for(model_id: str) -> Licence:
    return LICENCES.get(model_id, UNKNOWN)
