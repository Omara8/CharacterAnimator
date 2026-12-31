"""Puts the parts of the live service together and runs them until it is told to quit."""

from PySide6.QtCore import QCoreApplication, QTimer

from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.data_folder import ready_characters_folder
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.config import CONFIG_FILE, PROJECT_ROOT
from characteranimator.service.broadcast import Broadcast
from characteranimator.service.controls import LiveControls
from characteranimator.service.door import Door
from characteranimator.service.engine import LiveEngine
from characteranimator.service.eyes import usual_camera, usual_eyes
from characteranimator.service.usual_character import usual_character
from characteranimator.service.voice_out import VoiceOut

PUT_AWAY_S = 8  # for a camera, before the service ends


def run(character_id: str | None) -> None:
    """Without an id the usual character comes on.

    Raises AppError when the port is in use, the graphics card cannot draw, or the
    folder for characters cannot be made.
    """
    application = QCoreApplication(["CharacterAnimator"])  # the kind that has no windows
    # Only for reading: nothing is added.
    characters = CharacterLibrary(ready_characters_folder(PROJECT_ROOT), checks={})
    settings = SettingsStore(CONFIG_FILE)
    eyes = usual_eyes(settings, PROJECT_ROOT)
    engine = LiveEngine(Broadcast(), characters, eyes, PresetLibrary(settings), VoiceOut())
    engine.leaving.connect(application.quit)
    door = Door(LiveControls(engine))

    def find_character() -> str:
        return character_id or usual_character(settings, characters)

    QTimer.singleShot(
        0,
        lambda: engine.begin(
            find_character,
            lambda: settings.value("live_microphone"),
            lambda: usual_camera(settings),
            lambda: settings.effective().live_view,
            lambda: settings.effective().live_preset,
        ),
    )
    application.exec()
    eyes.wait_until_closed(PUT_AWAY_S)
    door.close()
