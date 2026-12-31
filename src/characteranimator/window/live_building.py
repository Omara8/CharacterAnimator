"""Puts together the screens for the live character. Only loaded where it can run."""

from collections.abc import Callable
from pathlib import Path

from characteranimator.ai_folder import ai_folder
from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.hotkeys import HotkeyLibrary
from characteranimator.app.portraits import Portraits
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.portrait import draw_portrait
from characteranimator.service.client import LiveClient
from characteranimator.service.key_switch import KeySwitch
from characteranimator.service.together import Together
from characteranimator.window.background import Background
from characteranimator.window.hotkeys_page import HotkeysPage
from characteranimator.window.keys_remote import KeysRemote
from characteranimator.window.live_camera import LiveCamera
from characteranimator.window.live_page import LivePage
from characteranimator.window.live_preview import LivePreview
from characteranimator.window.live_remote import LiveRemote
from characteranimator.window.models_work import ModelWork
from characteranimator.window.phone_guide import PhoneSearch


def build_live_page(
    settings: SettingsStore,
    characters: CharacterLibrary,
    project_root: Path,
    client: LiveClient,
    models: ModelWork,
    work: Background,
    open_hotkeys: Callable[[], None],
) -> LivePage:
    phones = PhoneSearch(lambda: ai_folder(settings.load(), project_root).path)
    page = LivePage(
        settings,
        characters,
        Portraits(draw_portrait),
        PresetLibrary(settings),
        LiveRemote(client, work),
        work,
        Together(),
        LiveCamera(settings, work, models, client.camera_picture, phones.look),
        LivePreview(work, client.preview),
    )
    page.hotkeys_wanted.connect(open_hotkeys)
    return page


def build_hotkeys_page(
    settings: SettingsStore, characters: CharacterLibrary, work: Background
) -> HotkeysPage:
    switch = KeySwitch(HotkeyLibrary(settings))
    return HotkeysPage(settings, characters, KeysRemote(switch, work))
