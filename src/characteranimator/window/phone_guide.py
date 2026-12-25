"""Leads the user to a connected Android phone, and moves on by itself as the phone comes closer."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QHideEvent, QShowEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.errors import AppError
from characteranimator.camera.adb import Adb, Phone, PhoneState, find_adb
from characteranimator.camera.phone import FIRST_ANDROID
from characteranimator.window.background import Background
from characteranimator.window.folding import Notice
from characteranimator.window.icons import Drawing, picture
from characteranimator.window.material import scheme
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import column, error_words, row, text

LOOK_AGAIN_MS = 2000
READY_LOOK_AGAIN_MS = 10_000  # a phone that is ready is only watched for being unplugged
PATIENCE_LOOKS = 8  # without any phone, until more help is offered
MARK = 20

PLUG_IN = "Connect the phone to this PC with its USB cable"
PLUG_IN_HOW = "Unlock the phone, too."
ALLOW = "Allow USB debugging on the phone, only once"
ALLOW_HOW = (
    "•  Open Settings, About phone, Software information. On some phones the next line is directly "
    "in About phone.\n"
    "•  Tap “Build number” seven times.\n"
    "•  Go back to Settings, open Developer options and switch on USB debugging.\n"
    "•  The phone asks about this PC. Tick “Always allow” and tap Allow."
)
ACCEPT = "Say yes on the phone"
ACCEPT_HOW = (
    "Unlock the phone. It asks whether to allow USB debugging. Tick “Always allow from this "
    "computer” and tap Allow. If there is no question, unplug the phone and connect it again."
)
LAST = "The phone shows up here by itself"
LOOKING = "Looking for your phone…"
NO_ADB = "This PC needs one small program to talk to a phone. Download it here."
NOT_FOUND = (
    "No phone found yet. Try another cable, because some can only charge. In the USB message on "
    "the phone choose “File transfer”. Some phones also need the USB driver of their maker."
)
NO_ANSWER = "The phone does not answer. Unplug it, unlock it, then connect it again."


@dataclass(frozen=True)
class PhonesFound:
    has_adb: bool
    phones: tuple[Phone, ...] = ()
    problem: str = ""  # in plain words, when the phones could not be asked for


class PhoneSearch:
    """Asks which phones are connected. Slow, so only for the background."""

    def __init__(self, find_ai_folder: Callable[[], Path]):
        self._find_ai_folder = find_ai_folder
        self._program: Path | None = None
        self._adb: Adb | None = None  # kept, because it remembers the names of the phones

    def look(self) -> PhonesFound:
        try:
            program = find_adb(self._find_ai_folder())
            if program is None:
                return PhonesFound(has_adb=False)
            if program != self._program:
                self._program, self._adb = program, Adb(program)
            return PhonesFound(True, tuple(self._adb.phones()))
        except AppError as error:
            return PhonesFound(True, problem=error_words(error))


class PhoneGuide(QWidget):
    """Looks for phones only while it can be seen."""

    changed = Signal()

    def __init__(self, background: Background, look: Callable[[], PhonesFound]):
        super().__init__()
        self._background, self._look = background, look
        self._found: PhonesFound | None = None
        self._is_looking = False
        self._empty_looks = 0
        self._timer = QTimer(self, interval=LOOK_AGAIN_MS)
        self._timer.timeout.connect(self._look_again)
        self._now = text(LOOKING, "muted", wrap=True)
        self._ready = QWidget()
        self._name = text("", "name", wrap=True)
        ready = row(StatusChip("Ready", Tone.GOOD), self._name, gap=12)
        ready.setStretch(1, 1)
        self._ready.setLayout(ready)
        self._plug, self._allow, last = _Step(1), _Step(2), _Step(3)
        self._plug.show_words(PLUG_IN, PLUG_IN_HOW)
        self._allow.show_words(ALLOW, ALLOW_HOW)
        last.show_words(LAST, "")
        self._steps = QWidget()
        self._steps.setLayout(column(self._plug, self._allow, last, gap=12))
        self._trouble = Notice(Tone.WARNING, gap=12)
        self.setLayout(column(self._now, self._ready, self._steps, self._trouble, gap=0))
        self._show()

    @property
    def lacks_adb(self) -> bool:
        return self._found is not None and not self._found.has_adb

    @property
    def is_ready(self) -> bool:
        return self._phone is not None

    @property
    def _phone(self) -> Phone | None:
        """The first one whose camera can be used."""
        ready = (phone for phone in self._phones(PhoneState.READY) if _is_new_enough(phone))
        return next(ready, None)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._timer.start()
        self._look_again()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._timer.stop()
        self._empty_looks = 0

    def _look_again(self) -> None:
        if not self._is_looking:
            self._is_looking = True
            self._background.run(
                self._look,
                self._take,
                lambda error: self._take(PhonesFound(True, problem=error_words(error))),
            )

    def _take(self, found: PhonesFound) -> None:
        self._is_looking = False
        is_empty = found.has_adb and not found.phones and not found.problem
        self._empty_looks = self._empty_looks + 1 if is_empty else 0
        is_new, self._found = found != self._found, found
        self._timer.setInterval(READY_LOOK_AGAIN_MS if self.is_ready else LOOK_AGAIN_MS)
        self._show()
        if is_new:
            self.changed.emit()

    def _phones(self, state: PhoneState) -> list[Phone]:
        return (
            [phone for phone in self._found.phones if phone.state is state] if self._found else []
        )

    def _show(self) -> None:
        phone, asks = self._phone, bool(self._phones(PhoneState.NOT_ALLOWED))
        trouble = "" if phone or asks else self._trouble_words()
        self._now.setText(NO_ADB if self.lacks_adb else LOOKING)
        self._now.setVisible(self._found is None or self.lacks_adb)
        self._ready.setVisible(phone is not None)
        if phone:
            self._name.setText(phone.name)
        is_empty = self._found is not None and self._found.has_adb and not self._found.phones
        self._steps.setVisible(phone is None and (asks or (is_empty and not self._found.problem)))
        self._plug.set_done(asks)
        self._allow.show_words(*((ACCEPT, ACCEPT_HOW) if asks else (ALLOW, ALLOW_HOW)))
        if trouble:
            self._trouble.say(trouble, Tone.WARNING)
        else:
            self._trouble.leave()

    def _trouble_words(self) -> str:
        """Why none of the phones can be used, and what helps."""
        if self._found is None or self.lacks_adb:
            return ""
        if self._found.problem:
            return self._found.problem
        old = [phone for phone in self._phones(PhoneState.READY) if phone.android is not None]
        if old:
            return (
                f"{old[0].name} has Android {old[0].android}. Its camera can be used from Android "
                f"{FIRST_ANDROID} on. An older phone can still help: a webcam app from its app "
                "store makes it a webcam for this PC. Then choose Webcam above."
            )
        if self._found.phones:
            return NO_ANSWER
        return NOT_FOUND if self._empty_looks >= PATIENCE_LOOKS else ""


class _Step(QWidget):
    """A number, or a tick once it is done, with a title and how to do it."""

    def __init__(self, number: int):
        super().__init__()
        self._number = str(number)
        self._mark = text(self._number, "name")
        self._mark.setFixedWidth(MARK)
        self._title, self._how = text("", "name", wrap=True), text("", "muted", wrap=True)
        line = row(self._mark, gap=8)
        line.setAlignment(self._mark, Qt.AlignmentFlag.AlignTop)
        line.addLayout(column(self._title, self._how, gap=4), 1)
        self.setLayout(line)

    def show_words(self, title: str, how: str) -> None:
        self._title.setText(title)
        self._how.setText(how)
        self._how.setVisible(bool(how))

    def set_done(self, is_done: bool) -> None:
        """The words on how to do it are not needed any more then."""
        if is_done:
            self._mark.setPixmap(picture(Drawing.TICK, scheme.PRIMARY, MARK - 2))
        else:
            self._mark.setText(self._number)
        self._how.setVisible(not is_done and bool(self._how.text()))


def _is_new_enough(phone: Phone) -> bool:
    return phone.android is not None and phone.android >= FIRST_ANDROID
