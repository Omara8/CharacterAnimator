"""Puts the parts of the live service together and runs them until it is told to quit."""

from PySide6.QtCore import QCoreApplication, QTimer

from characteranimator.ai_folder import ai_folder
from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.data_folder import ready_characters_folder
from characteranimator.app.settings_store import SettingsStore
from characteranimator.config import CONFIG_FILE, PROJECT_ROOT
from characteranimator.live.pace import FPS
from characteranimator.live.words import LiveWords
from characteranimator.service.broadcast import Broadcast
from characteranimator.service.controls import LiveControls
from characteranimator.service.door import Door
from characteranimator.service.engine import LiveEngine
from characteranimator.service.eyes import usual_camera, usual_eyes
from characteranimator.service.usual_character import usual_character
from characteranimator.service.usual_microphone import usual_microphone
from characteranimator.transcribing.quick_ear import QuickEar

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
    words = LiveWords(
        QuickEar(
            lambda: settings.effective().speech, lambda: ai_folder(settings.load(), PROJECT_ROOT)
        ),
        FPS,
    )
    eyes = usual_eyes(settings, PROJECT_ROOT)
    engine = LiveEngine(Broadcast(), characters, words, eyes)
    engine.leaving.connect(application.quit)
    door = Door(LiveControls(engine))

    def find_character() -> str:
        return character_id or usual_character(settings, characters)

    QTimer.singleShot(
        0,
        lambda: engine.begin(
            find_character,
            lambda: usual_microphone(settings),
            lambda: usual_camera(settings),
            lambda: settings.effective().live_view,
        ),
    )
    application.exec()
    eyes.wait_until_closed(PUT_AWAY_S)
    door.close()
