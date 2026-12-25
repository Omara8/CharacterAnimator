"""Finds out which microphone to listen to when nobody named one."""

from characteranimator.app.settings_store import SettingsStore
from characteranimator.service.sounds import microphones_by_id
from characteranimator.service.streamlabs import Streamlabs, StreamlabsGone


def usual_microphone(settings: SettingsStore) -> str | None:
    """The Mic/Aux of Streamlabs while that is open, else the one chosen in the app.

    None is the one Windows uses, which is also what Streamlabs calls "Default".
    """
    in_streamlabs = _streamlabs_microphone()
    if in_streamlabs == "default":
        return None
    return microphones_by_id().get(in_streamlabs) or settings.value("live_microphone")


def _streamlabs_microphone() -> str | None:
    try:
        streamlabs = Streamlabs()
    except StreamlabsGone:
        return None
    try:
        return streamlabs.microphone()
    except StreamlabsGone:
        return None
    finally:
        streamlabs.close()
