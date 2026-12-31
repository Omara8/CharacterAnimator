"""`CharacterAnimator.exe live ...`: starts the live service, or tells the running one something.

Only the service itself loads Qt and the graphics, so that telling it something is quick.
"""

import json
import os
import sys
from collections.abc import Callable
from pathlib import Path

from characteranimator.app.errors import AppError
from characteranimator.service.client import LiveClient
from characteranimator.service.follow import follow_streamlabs, stop_following
from characteranimator.service.keys_door import KeysLine
from characteranimator.service.support import LIVE_IS_SUPPORTED, not_supported
from characteranimator.sound.effects import NORMAL

SETTINGS = {
    "microphone": "live_microphone",
    "recording": "live_recording",
    "webcam": "live_webcam",
    "phone": "live_phone_side",
}


def _listen(client: LiveClient, words: str) -> None:
    """Without a name it is the microphone or the recording chosen in the app."""
    to, _, name = words.partition(" ")
    if to == "recording" and name:
        name = str(Path(name).absolute())
    client.listen(to, name or _chosen_in_the_app(to))


def _watch(client: LiveClient, words: str) -> None:
    """Without a name it is the webcam, or the side of the phone, chosen in the app."""
    to, _, name = words.partition(" ")
    client.watch(to, name or _chosen_in_the_app(to))


def _chosen_in_the_app(to: str) -> str | None:
    if to not in SETTINGS:
        return None
    from characteranimator.app.settings_store import SettingsStore
    from characteranimator.config import CONFIG_FILE

    return SettingsStore(CONFIG_FILE).value(SETTINGS[to])


def _use_preset(client: LiveClient, words: str) -> None:
    """By its id, or by the name it has in the app."""
    from characteranimator.app.hotkeys import known_now
    from characteranimator.app.settings_store import SettingsStore
    from characteranimator.config import CONFIG_FILE

    known = known_now(SettingsStore(CONFIG_FILE), {}).presets
    names = {name.casefold(): preset_id for preset_id, name in reversed(known.items())}
    client.use_preset(names.get(words.casefold(), words or NORMAL))


def _change_view(client: LiveClient, words: str) -> None:
    """The name of one of the `live_view:` settings, and its new value."""
    name, _, value = words.partition(" ")
    if not value:
        raise AppError("It is not clear what to change", "Use: live view camera_angle 30")
    client.change_view(**{name: _value_of(value)})


def _value_of(word: str) -> object:
    """A number, true or false; anything else is text."""
    try:
        value = json.loads(word)
    except ValueError:
        return word
    return value if isinstance(value, int | float) else word


COMMANDS: dict[str, Callable[[LiveClient, str], None]] = {
    "move": lambda client, words: client.play(words),
    "mood": lambda client, words: client.set_mood(words),
    "preset": _use_preset,
    "mute": lambda client, _words: client.mute(True),
    "unmute": lambda client, _words: client.mute(False),
    "listen": _listen,
    "watch": _watch,
    "straight": lambda client, _words: client.look_straight(),
    "view": _change_view,
    "match": lambda client, _words: client.change_view(from_my_camera=True),
    "ground": lambda client, words: client.set_ground(words),
    "show": lambda client, _words: client.show(True),
    "hide": lambda client, _words: client.show(False),
}
CHARACTER, QUIT = "character", "quit"
FOLLOW, UNFOLLOW = "follow", "unfollow"
KEYS, NO_KEYS = "keys", "nokeys"
REMINDER = "reminder"  # the list of hotkeys, which the one that hears them starts
LOOK = "look"  # the camera's own process, which the service starts


def _listen_to_keys() -> None:
    from characteranimator.service.keys import listen_to_keys

    listen_to_keys()


def _show_reminder() -> None:
    from characteranimator.service.reminder import show_reminder

    show_reminder()


KEY_COMMANDS: dict[str, Callable[[], None]] = {
    KEYS: _listen_to_keys,
    NO_KEYS: lambda: KeysLine().stop(),
    REMINDER: _show_reminder,
}


def main(arguments: list[str]) -> None:
    """`arguments` is everything after the word `live`."""
    try:
        if arguments[:1] == [LOOK]:
            _look(arguments[1:])
        else:
            _obey(arguments, LiveClient())
    except AppError as error:
        sys.exit(f"{error}. {error.fix}")


def _look(words: list[str]) -> None:
    """Finds the face in the camera's pictures, and tells the service at a port of this PC."""
    if len(words) != 2 or not (words[0].isascii() and words[0].isdigit()):
        raise AppError("The camera is only opened by the live character", "Use: live watch webcam")
    from characteranimator.camera.looking import look

    look(int(words[0]), words[1])


def _obey(arguments: list[str], client: LiveClient) -> None:
    if not LIVE_IS_SUPPORTED:
        raise not_supported()
    if not arguments:
        _start(client)
        return
    command, words = arguments[0], " ".join(arguments[1:])
    if command == CHARACTER:
        _start(client, words)
        return
    if command == FOLLOW:
        follow_streamlabs()
        return
    if command == UNFOLLOW:
        stop_following()
        return
    if command in KEY_COMMANDS:
        KEY_COMMANDS[command]()
        return
    if command == QUIT:
        if client.is_running():
            client.quit()
        return
    if command not in COMMANDS:
        known = ", ".join([*COMMANDS, CHARACTER, FOLLOW, UNFOLLOW, KEYS, NO_KEYS, QUIT])
        raise AppError(f"The live character does not know '{command}'", f"Use one of: {known}")
    client.start()
    COMMANDS[command](client, words)


def _start(client: LiveClient, character_id: str | None = None) -> None:
    """Becomes the service, or leaves the wish to the one that runs."""
    if not client.is_running():
        try:
            _serve(character_id)
            return
        except AppError:
            if not client.is_running():  # else another start was a moment quicker
                raise
    if character_id is None:
        client.show(True)
    else:
        client.use_character(character_id)


def _serve(character_id: str | None) -> None:
    # Both are read once, while the libraries load.
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"  # one pixel is one pixel on every screen
    os.environ["OPENBLAS_NUM_THREADS"] = "1"  # its sums are small; more threads only cost
    from characteranimator.service.program import run

    run(character_id)
