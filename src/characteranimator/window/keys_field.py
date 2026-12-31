"""Shows the keys of one hotkey, and hears the ones that are pressed to change them."""

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QFocusEvent, QHideEvent, QKeyEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.key_names import pressed_keys
from characteranimator.window.icons import Drawing
from characteranimator.window.key_caps import KeyCaps
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import IconButton
from characteranimator.window.material.card import words_label
from characteranimator.window.material.scheme import Type
from characteranimator.window.widgets import error_words, row

PRESS = "Press the keys you want..."
NOTHING_HEARD = "Nothing arrives? Then another program uses these keys. Press other ones."
PATIENCE_MS = 6000
HELD = {
    Qt.KeyboardModifier.ControlModifier: "Ctrl",
    Qt.KeyboardModifier.AltModifier: "Alt",
    Qt.KeyboardModifier.ShiftModifier: "Shift",
}
HELD_KEYS = (
    Qt.Key.Key_Control,
    Qt.Key.Key_Alt,
    Qt.Key.Key_AltGr,
    Qt.Key.Key_Shift,
    Qt.Key.Key_Meta,
)
CLEARING_KEYS = (Qt.Key.Key_Delete, Qt.Key.Key_Backspace)


class KeysField(QWidget):
    """It goes on listening after `pressed` until `rest` is called, so that keys can be refused."""

    pressed = Signal(str)
    cleared = Signal()  # it shall have no keys, or go away
    listening = Signal(bool)
    advice = Signal(str)  # what is wrong with the keys, or empty

    def __init__(self, name: str, clear_words: str = "Take the keys away"):
        super().__init__()
        self._is_listening = False
        self._caps = KeyCaps()
        self._change = IconButton(Drawing.PENCIL, f"Change the keys: {name}")
        self._change.clicked.connect(lambda _checked: self.listen())
        self._question = words_label(PRESS, Type.LABEL, scheme.PRIMARY)
        self._clear = IconButton(Drawing.TRASH, clear_words)
        self._clear.clicked.connect(lambda _checked: self.cleared.emit())
        self._cancel = IconButton(Drawing.CROSS, "Leave it as it was")
        self._cancel.clicked.connect(lambda _checked: self.rest())
        for part in (self._clear, self._cancel):
            part.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # losing the focus ends the listening
        self._patience = QTimer(self, singleShot=True, interval=PATIENCE_MS)
        self._patience.timeout.connect(lambda: self.advice.emit(NOTHING_HEARD))
        self.setLayout(row(self._caps, self._change, self._question, self._clear, self._cancel))
        self._show_state()

    @property
    def is_listening(self) -> bool:
        return self._is_listening

    def show_keys(self, keys: str | None) -> None:
        self._caps.show_keys(keys)

    def listen(self) -> None:
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._is_listening = True
        self._show_state()
        self.setFocus()
        self._patience.start()
        self.listening.emit(True)

    def rest(self) -> None:
        if not self._is_listening:
            return
        self._is_listening = False
        self._patience.stop()
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._show_state()
        self.advice.emit("")
        self.listening.emit(False)

    def event(self, event: QEvent) -> bool:
        """Keys that are a shortcut of this window are heard here as well."""
        if self._is_listening and event.type() == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not self._is_listening:
            super().keyPressEvent(event)
        elif event.key() not in HELD_KEYS and not event.isAutoRepeat():
            self._patience.stop()
            self._hear(event)

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        self.rest()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self.rest()

    def _hear(self, event: QKeyEvent) -> None:
        """By the number Windows gives the key, which is the same in every language."""
        held = {name for key, name in HELD.items() if event.modifiers() & key}
        if not held and event.key() == Qt.Key.Key_Escape:
            self.rest()
        elif not held and event.key() in CLEARING_KEYS:
            self.cleared.emit()
        else:
            try:
                keys = pressed_keys(event.nativeVirtualKey(), held)
            except AppError as error:
                self.advice.emit(error_words(error))
                return
            self.advice.emit("")
            self.pressed.emit(str(keys))

    def _show_state(self) -> None:
        for part in (self._caps, self._change):
            part.setVisible(not self._is_listening)
        for part in (self._question, self._clear, self._cancel):
            part.setVisible(self._is_listening)
