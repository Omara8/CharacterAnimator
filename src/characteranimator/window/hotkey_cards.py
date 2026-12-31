"""The two cards on top of the Hotkeys page: on or off with the set in use, and the reminder."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QBoxLayout, QWidget

from characteranimator.app.hotkey_settings import HotkeySettings, ReminderSettings
from characteranimator.app.hotkeys import REMINDER
from characteranimator.window.hotkey_lines import FaultChip, KeyFaults
from characteranimator.window.icons import Drawing
from characteranimator.window.keys_field import KeysField
from characteranimator.window.material.buttons import IconButton, Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.menu import Menu
from characteranimator.window.material.switch import Switch
from characteranimator.window.settings_parts import ValueList
from characteranimator.window.widgets import button, column, row, text

ON = ("Hotkeys are on", "They work in every program, also when this window is closed.")
OFF = ("Hotkeys are off", "Turn them on to steer your live character from every program.")
STARTING = ("One moment...", "The hotkeys are being switched.")
REMINDER_NOTE = (
    "A slim, see-through list of your hotkeys at the side of the screen. The same keys close it."
)
SIDES = {"right": "Right", "left": "Left"}
SEE_THROUGH = {"little": "A little", "medium": "Medium", "very": "Very"}
TRY, CLOSE = "Try it", "Close it"


class SwitchCard(Card):
    switched = Signal(bool)
    set_picked = Signal(str)
    new_set_wanted = Signal()
    renaming_wanted = Signal()
    removing_wanted = Signal()

    def __init__(self):
        line = row(gap=12)
        super().__init__(line)
        self._can_remove = False
        self._switch = Switch()
        self._switch.setAccessibleName("Hotkeys")
        self._switch.clicked.connect(self._change)
        self._title, self._note = text("", "heading"), text("", "faint", wrap=True)
        self._sets = ValueList({}, "Set of keys")
        self._sets.picked.connect(self.set_picked.emit)
        self._more = IconButton(Drawing.MORE, "Change the sets of keys")
        self._more.clicked.connect(lambda _checked: self._open_menu())
        words = column(None, self._title, self._note, None, gap=2)
        line.addWidget(self._switch)
        line.addLayout(words, 1)
        line.addWidget(self._sets)
        line.addWidget(self._more)

    def show_settings(self, now: HotkeySettings) -> None:
        self._switch.setEnabled(True)
        self._switch.setChecked(now.on)
        self._say(ON if now.on else OFF)
        self._sets.offer({name: name for name in now.sets})
        self._sets.choose(now.current, now.current)
        self._can_remove = len(now.sets) > 1

    def _change(self, on: bool) -> None:
        self._switch.setEnabled(False)
        self._say(STARTING)
        self.switched.emit(on)

    def _say(self, words: tuple[str, str]) -> None:
        self._title.setText(words[0])
        self._note.setText(words[1])

    def _open_menu(self) -> None:
        menu = Menu(self)
        menu.add("New set, like this one...", Drawing.PLUS, self.new_set_wanted.emit)
        menu.add("Rename this set...", Drawing.PENCIL, self.renaming_wanted.emit)
        remove = menu.add("Remove this set", Drawing.TRASH, self.removing_wanted.emit, danger=True)
        remove.setEnabled(self._can_remove)
        open_below(menu, self._more)


class ReminderCard(Card):
    keys_wanted = Signal(str)
    clearing_wanted = Signal()
    side_picked = Signal(str)
    see_through_picked = Signal(str)
    try_wanted = Signal()

    def __init__(self):
        self._line = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._line.setSpacing(16)
        super().__init__(self._line)
        self._chip = FaultChip()
        self.field = KeysField(REMINDER)
        self.field.pressed.connect(self.keys_wanted)
        self.field.cleared.connect(self.clearing_wanted)
        self.field.advice.connect(self.advise)
        self._side = ValueList(SIDES, "Side")
        self._side.picked.connect(self.side_picked.emit)
        self._see_through = ValueList(SEE_THROUGH, "See-through")
        self._see_through.picked.connect(self.see_through_picked.emit)
        self._try = button(TRY, self.try_wanted.emit, Look.TEXT)
        self._advice = text("", "faint", wrap=True)
        self._advice.hide()
        words = column(
            None,
            text(REMINDER, "heading"),
            text(REMINDER_NOTE, "faint", wrap=True),
            self._chip,
            self._advice,
            None,
            gap=2,
        )
        controls = row(self._side, self._see_through, self.field, self._try, None)
        self._line.addLayout(words, 1)
        self._line.addLayout(controls)

    def set_narrow(self, narrow: bool) -> None:
        """The controls below the words instead of beside them."""
        directions = QBoxLayout.Direction
        self._line.setDirection(directions.TopToBottom if narrow else directions.LeftToRight)

    def show_settings(self, now: ReminderSettings) -> None:
        self.field.show_keys(now.keys)
        self._side.choose(now.side, now.side)
        self._see_through.choose(now.see_through, now.see_through)

    def show_faults(self, faults: KeyFaults, keys: str | None) -> None:
        self._chip.tell(faults.of(keys))

    def show_trying(self, is_shown: bool) -> None:
        self._try.setText(CLOSE if is_shown else TRY)

    def advise(self, words: str) -> None:
        self._advice.setText(words)
        self._advice.setVisible(bool(words))


def open_below(menu: Menu, place: QWidget) -> None:
    menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    menu.popup(place.mapToGlobal(place.rect().bottomLeft()))
