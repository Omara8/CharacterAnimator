"""The Hotkeys page: which keys steer the live character, in every program."""

from collections.abc import Callable, Mapping

from PySide6.QtCore import QTimer
from PySide6.QtGui import QHideEvent, QResizeEvent, QShowEvent
from PySide6.QtWidgets import QBoxLayout, QWidget

from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.errors import AppError
from characteranimator.app.hotkey_settings import Action, Hotkey
from characteranimator.app.hotkeys import (
    GROUNDS,
    LIVE,
    MOODS,
    MOVES,
    VOICE,
    HotkeyLibrary,
    Known,
    full_name,
    grouped,
    is_fixed,
    known_now,
    reminder_of,
    used_twice,
)
from characteranimator.app.settings_store import SettingsStore
from characteranimator.character_kind import CharacterKind
from characteranimator.performance.moods import MOODS as ALL_MOODS
from characteranimator.performance.tags import Tag, own_tags, usable_tags
from characteranimator.service.reminder_window import ReminderWindow
from characteranimator.window.folding import Notice
from characteranimator.window.hotkey_cards import ReminderCard, SwitchCard, open_below
from characteranimator.window.hotkey_lines import HotkeyGroup, HotkeyLine, KeyFaults
from characteranimator.window.icons import Drawing
from characteranimator.window.keys_remote import KeysNews, KeysRemote
from characteranimator.window.material import dialogs
from characteranimator.window.material.buttons import Button, Look
from characteranimator.window.material.menu import Menu
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.settings_parts import scroll_into_view
from characteranimator.window.tag_picker import pick_tag
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, error_words, text

NARROW_BELOW = 1080  # the groups then stand below each other
HOW_IT_WORKS = (
    "“Start or stop” works at any time, the other keys while your character is live. Windows only "
    "tells the app about these keys, never what you type."
)


class HotkeysPage(QWidget):
    def __init__(self, settings: SettingsStore, characters: CharacterLibrary, remote: KeysRemote):
        super().__init__()
        self._settings, self._characters, self._remote = settings, characters, remote
        self._hotkeys = HotkeyLibrary(settings)
        self._known = Known()
        self._taken: frozenset[str] = frozenset()
        self._shown_reminder: ReminderWindow | None = None
        self._problem = Notice(Tone.BAD)
        self._switch, self._reminder = SwitchCard(), ReminderCard()
        self._add_character = _adding("Add a character", self._offer_characters)
        self._add_preset = _adding("Add a preset", self._offer_presets)
        self._add_other = _adding("Add one", self._offer_others)
        self._groups = {
            LIVE: HotkeyGroup(LIVE, self._add_character),
            VOICE: HotkeyGroup(VOICE, self._add_preset),
            MOVES: HotkeyGroup(MOVES, _adding("Add a move", self._ask_for_move)),
            MOODS: HotkeyGroup(MOODS, self._add_other),
        }
        self._sides = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._sides.setSpacing(12)
        for titles in ((LIVE, VOICE), (MOVES, MOODS)):
            self._sides.addLayout(column(*(self._groups[one] for one in titles), None, gap=12))
        cards = column(self._problem, self._switch, self._reminder, gap=12)
        cards.addLayout(self._sides)
        cards.addWidget(text(HOW_IT_WORKS, "faint", wrap=True))
        cards.addStretch(1)
        layout = column(ScrollArea(cards))
        layout.setContentsMargins(24, 8, 16, 16)
        self.setLayout(layout)
        self._arrange(narrow=False)
        self._connect()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not event.spontaneous():
            self._refresh()
            self._remote.ask(lambda keys: keys.mend())

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        if not event.spontaneous():
            self._close_reminder()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._arrange(narrow=self.width() < NARROW_BELOW)

    def _arrange(self, narrow: bool) -> None:
        directions = QBoxLayout.Direction
        self._sides.setDirection(directions.TopToBottom if narrow else directions.LeftToRight)
        for side in range(self._sides.count()):
            self._sides.setStretch(side, 0 if narrow else 1)
        self._reminder.set_narrow(narrow)

    def _connect(self) -> None:
        self._remote.changed.connect(self._take_news)
        self._switch.switched.connect(self._turn)
        self._switch.set_picked.connect(
            lambda name: self._save(lambda: self._hotkeys.use_set(name))
        )
        self._switch.new_set_wanted.connect(self._ask_for_set)
        self._switch.renaming_wanted.connect(self._ask_for_set_name)
        self._switch.removing_wanted.connect(self._ask_to_remove_set)
        reminder = self._reminder
        reminder.side_picked.connect(lambda side: self._change_reminder(side=side))
        reminder.see_through_picked.connect(lambda how: self._change_reminder(see_through=how))
        reminder.keys_wanted.connect(self._set_reminder_keys)
        reminder.clearing_wanted.connect(lambda: self._set_reminder_keys(None))
        reminder.try_wanted.connect(self._try_reminder)
        reminder.field.listening.connect(self._let_keys_through)
        for group in self._groups.values():
            group.keys_wanted.connect(self._set_keys)
            group.clearing_wanted.connect(self._clear)
            group.listening.connect(self._let_keys_through)

    def _refresh(self) -> None:
        """Shows what is in the settings now."""
        try:
            now = self._hotkeys.now
            self._known = known_now(self._settings, self._character_names())
        except AppError as error:
            self._problem.say(error_words(error), Tone.BAD)
            return
        self._switch.show_settings(now)
        self._reminder.show_settings(now.reminder)
        for title, hotkeys in grouped(now.in_use).items():
            self._groups[title].show_hotkeys(hotkeys, self._known)
        self._add_character.setVisible(len(self._known.characters) > 1)
        self._add_character.setEnabled(bool(self._missing("character", self._known.characters)))
        self._add_preset.setEnabled(bool(self._missing("preset", self._known.presets)))
        self._show_faults()

    def _show_faults(self) -> None:
        now = self._hotkeys.now
        faults = KeyFaults(self._taken, used_twice(now))
        self._reminder.show_faults(faults, now.reminder.keys)
        for group in self._groups.values():
            group.show_faults(faults)

    def _character_names(self) -> dict[str, str]:
        everyone = self._characters.all()
        return {one.id: one.name for one in everyone if one.kind is CharacterKind.MODEL}

    def _take_news(self, news: KeysNews) -> None:
        self._taken = news.taken
        if news.problem:
            self._problem.say(news.problem, Tone.BAD)
        try:
            self._switch.show_settings(self._hotkeys.now)
            self._show_faults()
        except AppError as error:
            self._problem.say(error_words(error), Tone.BAD)

    def _turn(self, on: bool) -> None:
        self._problem.leave()
        self._remote.ask(lambda keys: keys.turn_on() if on else keys.turn_off())

    def _save(self, change: Callable[[], object]) -> bool:
        """Whether the change was saved. Afterwards the page shows what is really there."""
        self._problem.leave()
        try:
            change()
        except AppError as error:
            self._problem.say(error_words(error), Tone.BAD)
            return False
        finally:
            self._refresh()
        self._remote.look()
        return True

    def _let_keys_through(self, is_listening: bool) -> None:
        """Keys that are a hotkey already would else never arrive here."""
        self._remote.ask(lambda keys: keys.rest() if is_listening else keys.go_on())

    def _set_keys(self, line: HotkeyLine, keys: str) -> None:
        try:
            self._hotkeys.set_keys(line.hotkey, keys)
        except AppError as error:
            line.advise(error_words(error))
            return
        line.field.rest()
        self._refresh()

    def _clear(self, line: HotkeyLine) -> None:
        line.field.rest()
        if is_fixed(line.hotkey):
            self._save(lambda: self._hotkeys.set_keys(line.hotkey, None))
        else:
            self._save(lambda: self._hotkeys.remove(line.hotkey))

    def _set_reminder_keys(self, keys: str | None) -> None:
        try:
            self._hotkeys.change_reminder(keys=keys)
        except AppError as error:
            self._reminder.advise(error_words(error))
            return
        self._reminder.field.rest()
        self._refresh()

    def _change_reminder(self, **changes: str) -> None:
        if self._save(lambda: self._hotkeys.change_reminder(**changes)) and self._shown_reminder:
            self._close_reminder()
            self._try_reminder()

    def _try_reminder(self) -> None:
        """The same list as the hotkey shows, until it is pressed again or the page is left."""
        if self._shown_reminder:
            self._close_reminder()
            return
        now = self._hotkeys.now
        self._shown_reminder = ReminderWindow(reminder_of(now, self._known), now.reminder)
        self._shown_reminder.show_at_the_side()
        self._reminder.show_trying(True)

    def _close_reminder(self) -> None:
        if self._shown_reminder:
            self._shown_reminder.close()
            self._shown_reminder.deleteLater()
            self._shown_reminder = None
        self._reminder.show_trying(False)

    def _ask_for_set(self) -> None:
        name = dialogs.ask_text(self, "New set of keys", "Name", "Add")
        if name:
            self._save(lambda: self._hotkeys.add_set(name))

    def _ask_for_set_name(self) -> None:
        old = self._hotkeys.now.current
        name = dialogs.ask_text(self, "Rename this set", "Name", "Rename", old)
        if name:
            self._save(lambda: self._hotkeys.rename_set(name))

    def _ask_to_remove_set(self) -> None:
        name = self._hotkeys.now.current
        words = "Its keys are gone then. The other sets stay."
        if dialogs.ask(self, f"Remove the set “{name}”?", words, "Remove", danger=True):
            self._save(self._hotkeys.remove_set)

    def _ask_for_move(self) -> None:
        moves = [tag for tag in usable_tags() if tag.kind == "move"]
        own = dict.fromkeys(
            move for one in self._known.characters for move in self._characters.own_moves(one)
        )
        self._ask_for_tag("Add a move", "move", moves, own_tags(own))

    def _ask_for_mood(self) -> None:
        moods = [tag for tag in usable_tags() if tag.kind == "mood" and tag.name in ALL_MOODS]
        self._ask_for_tag("Add a mood", "mood", moods)

    def _ask_for_tag(
        self, title: str, action: Action, tags: list[Tag], own: list[Tag] | None = None
    ) -> None:
        if tag := pick_tag(self, title, tags, own or ()):
            self._add(Hotkey(action=action, value=tag.name))

    def _offer_characters(self) -> None:
        self._offer(self._add_character, {"character": self._known.characters})

    def _offer_presets(self) -> None:
        self._offer(self._add_preset, {"preset": self._known.presets})

    def _offer_others(self) -> None:
        others = {"camera": self._known.cameras, "ground": GROUNDS}
        self._offer(self._add_other, others, self._ask_for_mood)

    def _offer(
        self,
        place: QWidget,
        choices: Mapping[Action, Mapping[str, str]],
        ask_for_mood: Callable[[], None] | None = None,
    ) -> None:
        """A menu with everything of these kinds that is not on the page yet."""
        menu = Menu(self)
        if ask_for_mood:
            menu.add("Mood...", None, ask_for_mood)
        for action, values in choices.items():
            for hotkey in self._missing(action, values):
                menu.add(full_name(hotkey, self._known), None, _later(self._add, hotkey))
        open_below(menu, place)

    def _missing(self, action: Action, values: Mapping[str, str]) -> list[Hotkey]:
        there = {one.value for one in self._hotkeys.now.in_use if one.action == action}
        return [Hotkey(action=action, value=value) for value in values if value not in there]

    def _add(self, hotkey: Hotkey) -> None:
        """The new line asks for its keys at once."""
        if not self._save(lambda: self._hotkeys.add(hotkey)):
            return
        lines = [line for group in self._groups.values() for line in group.lines]
        for line in lines:
            if (line.hotkey.action, line.hotkey.value) == (hotkey.action, hotkey.value):
                scroll_into_view(line)
                QTimer.singleShot(0, line.field, line.field.listen)


def _adding(words: str, open_choice: Callable[[], object]) -> Button:
    return button(words, open_choice, Look.TEXT, Drawing.PLUS)


def _later(work: Callable[[Hotkey], object], hotkey: Hotkey) -> Callable[[], object]:
    return lambda: work(hotkey)
