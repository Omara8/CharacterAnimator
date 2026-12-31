"""Hotkeys in the settings: how keys are written, names, sets, and what the reminder says."""

import pytest

from characteranimator.app.errors import AppError
from characteranimator.app.hotkey_settings import STREAMING, Hotkey, HotkeySettings
from characteranimator.app.hotkeys import (
    LIVE,
    VOICE,
    HotkeyLibrary,
    Known,
    full_name,
    grouped,
    is_gone,
    known_now,
    reminder_of,
    used_twice,
    wanted_keys,
)
from characteranimator.app.key_names import Keys, pressed_keys, read_keys
from characteranimator.app.settings_store import SettingsStore

WAVE = Hotkey(action="move", value="wave", keys="Ctrl+Alt+1")


@pytest.fixture
def settings(tmp_path):
    return SettingsStore(tmp_path / "config.yaml")


@pytest.fixture
def library(settings):
    return HotkeyLibrary(settings)


@pytest.mark.parametrize(
    ("words", "keys"),
    [
        ("Ctrl+Alt+K", Keys(("Ctrl", "Alt"), "K")),
        (" alt + ctrl + page  up", Keys(("Ctrl", "Alt"), "Page Up")),
        ("F13", Keys((), "F13")),
        ("Ctrl+C", None),  # every program needs it
        ("Shift+A", None),
        ("Ctrl+Alt+F12", None),
        ("Ctrl+Alt", None),
        ("Ctrl+A+B", None),
        ("nonsense", None),
        ("", None),
        (None, None),
    ],
)
def test_keys_are_read_as_people_write_them(words, keys):
    assert read_keys(words) == keys


def test_every_suggested_key_can_be_used():
    suggested = HotkeySettings()
    with_keys = [hotkey for hotkey in suggested.in_use if hotkey.keys]
    assert len(wanted_keys(suggested)) == len(with_keys) + 1  # and the reminder
    assert not used_twice(suggested)


def test_pressed_keys_that_are_needed_for_typing_are_refused():
    assert str(pressed_keys(ord("K"), {"Alt", "Ctrl"})) == "Ctrl+Alt+K"
    for code, held in ((ord("K"), {"Shift"}), (0x1B, {"Ctrl", "Alt"})):
        with pytest.raises(AppError, match="cannot be a hotkey"):
            pressed_keys(code, held)


def test_the_first_of_two_hotkeys_with_the_same_keys_counts():
    twice = HotkeySettings(sets={STREAMING: [WAVE, Hotkey(action="mute", keys="ctrl+alt+1")]})
    (keys,) = used_twice(twice)
    assert wanted_keys(twice)[keys] == WAVE


def test_keys_that_are_used_already_are_refused_with_the_name(library):
    mute = next(one for one in library.now.in_use if one.action == "mute")
    with pytest.raises(AppError, match="already used by “Wave”"):
        library.set_keys(mute, "Ctrl+Alt+1")
    with pytest.raises(AppError, match="Quick reminder"):
        library.set_keys(mute, "Ctrl+Alt+K")
    with pytest.raises(AppError, match="“Wave”"):
        library.change_reminder(keys="Ctrl+Alt+1")
    library.set_keys(mute, mute.keys)
    library.set_keys(mute, "Ctrl+Shift+M")
    assert mute.model_copy(update={"keys": "Ctrl+Shift+M"}) in library.now.in_use


def test_a_removed_hotkey_stays_away_and_a_missing_fixed_one_can_get_keys(library):
    library.remove(WAVE)
    assert WAVE not in library.now.in_use
    for hotkey in library.now.in_use:
        library.remove(hotkey)
    live = grouped(library.now.in_use)[LIVE][0]
    assert live == Hotkey(action="live")
    library.set_keys(live, "Ctrl+Alt+L")
    assert library.now.in_use == [Hotkey(action="live", keys="Ctrl+Alt+L")]


def test_adding_the_same_twice_changes_nothing(library):
    library.add(Hotkey(action="move", value="wave"))
    assert [one for one in library.now.in_use if one.value == "wave"] == [WAVE]


def test_sets_are_copied_renamed_and_removed(library):
    library.add_set("Gaming")
    library.remove(WAVE)
    assert library.now.current == "Gaming" and WAVE not in library.now.in_use
    with pytest.raises(AppError, match="already a set"):
        library.rename_set(STREAMING.lower())
    library.rename_set("Games")
    assert list(library.now.sets) == [STREAMING, "Games"]
    library.remove_set()
    assert library.now.current == STREAMING and WAVE in library.now.in_use
    with pytest.raises(AppError, match="only set"):
        library.remove_set()


def test_the_other_settings_stay(settings, library):
    settings.change("live_microphone", "Desk")
    library.turn(True)
    assert settings.effective().live_microphone == "Desk" and library.now.on


def test_names_follow_the_user_and_say_what_is_gone(settings):
    known = known_now(settings, {"ada": "Ada"})
    giant = Hotkey(action="preset", value="giant")
    assert full_name(giant, known) == "Preset: Giant"
    assert full_name(WAVE, known) == "Wave"
    assert full_name(Hotkey(action="character", value="ada"), known) == "Character: Ada"
    assert not is_gone(giant, known) and not is_gone(Hotkey(action="character"), known)
    assert is_gone(Hotkey(action="preset", value="own 1"), known)
    assert is_gone(Hotkey(action="character", value="bob"), known)
    assert is_gone(Hotkey(action="camera", value="close"), known)


def test_the_fixed_ones_come_first_in_their_group():
    groups = grouped([Hotkey(action="preset", value="giant"), Hotkey(action="mute")])
    assert [(one.action, one.value) for one in groups[VOICE]] == [
        ("mute", None),
        ("preset", "normal"),
        ("preset", "giant"),
    ]


def test_the_reminder_says_the_shared_keys_once(settings):
    hotkeys = HotkeySettings(
        sets={
            STREAMING: [
                WAVE,
                Hotkey(action="mute", keys="Ctrl+Alt+M"),
                Hotkey(action="straight"),
                Hotkey(action="mood", value="happy", keys="Ctrl+Shift+H"),
                Hotkey(action="preset", value="own 9", keys="Ctrl+Alt+9"),
            ]
        }
    )
    reminder = reminder_of(hotkeys, known_now(settings, {}))
    assert reminder.shared == "Ctrl + Alt"
    assert reminder.groups == {
        "Live": [("Mute", "M")],
        "Moves": [("Wave", "1")],
        "Mood": [("Happy", "Ctrl+Shift+H")],
    }
    assert reminder_of(HotkeySettings(sets={}), Known()).groups == {}
