"""Lets the live character copy the user's face, seen by a webcam or an Android phone."""

from collections.abc import Callable

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QHideEvent, QImage, QPaintEvent, QShowEvent, QTransform
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtWidgets import QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.downloads.items import ItemStatus
from characteranimator.service.client import LiveState
from characteranimator.window.background import Background
from characteranimator.window.folding import Notice
from characteranimator.window.get_here import GetHere
from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.material.dropdown import Dropdown
from characteranimator.window.material.painting import rounded, smooth_painter
from characteranimator.window.material.pressable import draw_drawing
from characteranimator.window.material.scheme import Corner
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.material.slider import Slider
from characteranimator.window.material.switch import Switch
from characteranimator.window.models_work import ModelWork
from characteranimator.window.phone_guide import PhoneGuide, PhonesFound
from characteranimator.window.rounded_picture import paint_rounded
from characteranimator.window.settings_parts import SettingsSaver, ValueList, setting_line
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, row, text

NOTHING, WEBCAM, PHONE = "nothing", "webcam", "phone"
FACE_ITEMS = {"mediapipe-face", "ffmpeg"}
PHONE_ITEMS = {"phone-camera"}
ADB_ITEM = "adb"

PICTURE_EVERY_MS = 250
PICTURE_SIZE, SIGN_SIZE = 144, 48
STEPS = 20  # of the slider, to the usual strength
WEAKEST, STRONGEST = 0.3, 2.0
SLIDER_WIDTH, STRENGTH_WIDTH = 200, 48

ABOUT = (
    "Face, body, arms, hands and legs: whatever the camera sees. The rest moves by itself. The "
    "picture stays on this PC, and nothing is recorded."
)
SOURCES = {WEBCAM: "Webcam", PHONE: "Android phone"}
SOURCE_WIDTH = 200
NO_WEBCAM = "No webcam found. Connect one, and it shows up here by itself."
START_FIRST = "It copies you as soon as you press Start at the top."
SHOW_FIRST = "The character is hidden. Press Show at the top, and it copies you."
CAMERA_OFF = "The camera is off."
SEEN = "The character copies you now. The camera can stand lower than you, or at your side."
MINE, CHOSEN = "mine", "chosen"
PLACES = {MINE: "Match my camera", CHOSEN: "Set by hand"}
PLACE_NOTES = {
    MINE: "You see the character from the same side as your camera sees you.",
    CHOSEN: "Set the angle and height below, under Body and camera.",
}
NOT_SEEN = "Look at the camera. More light helps. From far away only your body is copied."


class WebcamList(Dropdown):
    """Follows what is plugged in, and opens none."""

    chosen = Signal(str)
    changed = Signal()  # another webcam was connected or unplugged

    def __init__(self, name: str | None):
        """`name` is None for the first one."""
        super().__init__("Webcam")
        self._name = name
        self._devices: QMediaDevices | None = None
        self.activated.connect(self._choose)

    @property
    def name(self) -> str | None:
        return self._name

    @property
    def is_empty(self) -> bool:
        """Only known after `look`."""
        return self._devices is not None and not self.count()

    def look(self) -> None:
        """The first time it finds the webcams, from then on the list keeps itself up to date."""
        if self._devices is None:
            self._devices = QMediaDevices(self)
            self._devices.videoInputsChanged.connect(self._list_again)
            self._list()

    def show_name(self, name: str | None) -> None:
        """Show one as chosen, without telling anyone."""
        if name != self._name:
            self._name = name
            if self._devices:
                self._list()

    def _list_again(self) -> None:
        self._list()
        self.changed.emit()

    def _list(self) -> None:
        self.clear()
        names = [webcam.description() for webcam in QMediaDevices.videoInputs()]
        for name in names:
            self.addItem(name, name)
        if self._name and self._name not in names:
            self.addItem(f"{self._name} (not connected)", self._name)
        self.setCurrentIndex(self.findData(self._name) if self._name else 0)

    def _choose(self) -> None:
        self._name = self.currentData()
        self.chosen.emit(self._name)


class FacePicture(QWidget):
    """What the camera sees now, or a drawing while there is no picture."""

    def __init__(self):
        super().__init__()
        self._image: QImage | None = None
        self.setFixedSize(PICTURE_SIZE, PICTURE_SIZE)
        self.setAccessibleName("What the camera sees")

    @property
    def has_image(self) -> bool:
        return self._image is not None

    def show_image(self, image: QImage | None) -> None:
        self._image = image
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        area = QRectF(self.rect())
        if self._image:
            shape = QRectF(self._image.rect())
            shape.setSize(shape.size().scaled(area.size(), Qt.AspectRatioMode.KeepAspectRatio))
            shape.moveCenter(area.center())
            paint_rounded(painter, shape, self._image, Corner.MEDIUM)
            return
        painter.fillPath(rounded(area, Corner.MEDIUM), QColor(scheme.SURFACE_CONTAINER_HIGHEST))
        place = QRectF(0, 0, SIGN_SIZE, SIGN_SIZE)
        place.moveCenter(area.center())
        draw_drawing(painter, place, Drawing.PERSON, QColor(scheme.ON_SURFACE_VARIANT))


class LiveCamera(QWidget):
    """The settings keep every choice. The signals are for a live service that already runs."""

    watch_wanted = Signal(str, object)  # what to watch through, and which one
    follow_wanted = Signal(bool, float)  # like a mirror or not, and how strongly
    straight_wanted = Signal()
    place_wanted = Signal(bool)  # the character is to be filmed from where this camera stands

    def __init__(
        self,
        settings: SettingsStore,
        background: Background,
        work: ModelWork,
        take_picture: Callable[[], bytes | None],
        look_for_phones: Callable[[], PhonesFound],
    ):
        """`take_picture` and `look_for_phones` are slow and only called in the background."""
        super().__init__()
        self._background, self._take_picture = background, take_picture
        now = settings.effective()
        self._kind: str = now.live_camera
        self._source = WEBCAM if self._kind == NOTHING else self._kind  # kept while it is off
        self._state: LiveState | None = None
        self._waits = False  # the service gets the choice as soon as everything for it is here
        self._is_fetching = False
        self._timer = QTimer(self, interval=PICTURE_EVERY_MS)
        self._timer.timeout.connect(self._fetch_picture)
        self._problem = Notice(Tone.BAD, gap=0)
        self._saver = SettingsSaver(settings)
        self._saver.refused.connect(self._show_refusal)

        self._webcams = WebcamList(now.live_webcam)
        self._webcams.chosen.connect(self._use_webcam)
        self._no_webcam = text(NO_WEBCAM, "muted", wrap=True)
        self._guide = PhoneGuide(background, look_for_phones)
        self._side_choice = now.live_phone_side
        self._side = self._make_side()
        self._try = self._make_try()
        self._follow = self._make_follow(now.live_mirror, now.live_face_strength)
        self._get = GetHere(
            work, self._needed, "To see you", "Downloaded once. It then runs on this PC."
        )
        parts = (
            self._make_choice(),
            self._no_webcam,
            self._guide,
            self._side,
            self._try,
            self._follow,
            self._problem,
        )
        self.setLayout(column(Card(column(*parts, gap=16)), self._get, gap=12))
        work.changed.connect(self._refresh)
        self._webcams.changed.connect(self._refresh)
        self._guide.changed.connect(self._look_at_needs)
        self._show()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._show()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._timer.stop()

    def show_state(self, state: LiveState | None) -> None:
        """A camera that is on was chosen last, here or by another program."""
        self._state = state
        watching = state.watching if state and state.shown else None
        if watching and watching.to != NOTHING:
            self._waits = self._waits and watching.to == self._kind
            if watching.to != self._kind:
                self._kind = self._source = watching.to
                self._get.refresh()
            if watching.to == WEBCAM and watching.name:
                self._webcams.show_name(watching.name)
            elif watching.to == PHONE and watching.name:
                self._side_choice = watching.name
        self._refresh()

    def show_place(self, is_from_here: bool) -> None:
        place = MINE if is_from_here else CHOSEN
        self._place.choose(place)
        self._place_note.setText(PLACE_NOTES[place])

    @property
    def _which(self) -> str | None:
        return {WEBCAM: self._webcams.name, PHONE: self._side_choice}.get(self._kind)

    @property
    def _has_camera(self) -> bool:
        if self._kind == WEBCAM:
            return not self._webcams.is_empty
        return self._kind == PHONE and self._guide.is_ready

    @property
    def _can_watch(self) -> bool:
        return self._kind == NOTHING or (self._has_camera and not self._get.is_needed)

    @property
    def _is_watching(self) -> bool:
        """The service has this camera open, or tries to open it."""
        state = self._state
        is_on = state is not None and state.shown and self._kind != NOTHING
        return is_on and state.watching.to == self._kind

    def _make_choice(self) -> QWidget:
        self._sources = ValueList(SOURCES, "Camera")
        self._sources.setFixedWidth(SOURCE_WIDTH)
        self._sources.picked.connect(self._use_source)
        self._start = button("Start copying me", self._begin, Look.FILLED, Drawing.PLAY)
        self._stop = button("Stop copying me", lambda: self._use(NOTHING), Look.TONAL, Drawing.STOP)
        words = column(text("Your camera", "heading"), text(ABOUT, "faint", wrap=True), gap=4)
        line = row(gap=12)
        line.addLayout(words, 1)
        for press in (self._start, self._stop):
            line.addWidget(press, 0, Qt.AlignmentFlag.AlignTop)
        which = row(self._sources, gap=12)
        which.addWidget(self._webcams, 1)
        which.addStretch(0)
        lines = column(gap=16)
        lines.addLayout(line)
        lines.addLayout(which)
        result = QWidget()
        result.setLayout(lines)
        return result

    def _make_side(self) -> QWidget:
        self._sides = Segmented({"front": "Front", "back": "Back"})
        self._sides.picked.connect(self._use_side)
        return setting_line("Camera of the phone", "", self._sides)

    def _make_try(self) -> QWidget:
        self._picture = FacePicture()
        self._sees = StatusChip("", Tone.QUIET)
        self._words = text("", "muted", wrap=True)
        beside = column(self._sees, self._words)
        beside.addStretch(1)
        line = row(self._picture, gap=16)
        line.setAlignment(self._picture, Qt.AlignmentFlag.AlignTop)
        line.addLayout(beside, 1)
        result = QWidget()
        result.setLayout(line)
        return result

    def _make_follow(self, mirror: bool, strength: float) -> QWidget:
        self._straight = button("Fix", self.straight_wanted.emit, Look.TONAL)
        straight = setting_line(
            "Character looks the wrong way?",
            "Look at your screen as usual, then press Fix.",
            self._straight,
        )
        self._mirror = Switch()
        self._mirror.setChecked(mirror)
        self._mirror.clicked.connect(self._save_mirror)
        self._place = Segmented(PLACES)
        self._place.picked.connect(lambda place: self.place_wanted.emit(place == MINE))
        self._place_note = text("", "muted", wrap=True)
        self.show_place(True)
        self._strength = Slider(round(WEAKEST * STEPS), round(STRONGEST * STEPS))
        self._strength.setFixedWidth(SLIDER_WIDTH)
        self._strength.set_value_words(_strength_words)
        self._strength.setValue(round(strength * STEPS))
        self._strength_words = text(_strength_words(self._strength.value()), "name")
        self._strength_words.setFixedWidth(STRENGTH_WIDTH)
        self._strength_words.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self._strength.valueChanged.connect(self._save_strength)
        self._strength.sliderReleased.connect(lambda: self._save_strength(self._strength.value()))
        lines = (
            straight,
            setting_line(
                "Mirror",
                "You raise your right hand, and the hand on the right of the screen goes up.",
                self._mirror,
            ),
            _explained("Viewing angle", self._place_note, self._place),
            setting_line(
                "Expression strength",
                "Higher exaggerates your smiles, brows and mouth.",
                self._strength_words,
                self._strength,
            ),
        )
        result = QWidget()
        result.setLayout(column(*lines, gap=16))
        return result

    def _needed(self, _statuses: list[ItemStatus]) -> set[str]:
        if self._kind == NOTHING:
            return set()
        if self._kind == WEBCAM:
            return FACE_ITEMS
        return FACE_ITEMS | PHONE_ITEMS | ({ADB_ITEM} if self._guide.lacks_adb else set())

    def _use_source(self, source: str) -> None:
        """While copying is off, it only counts from when it is turned on."""
        self._source = source
        if self._kind != NOTHING:
            self._use(source)

    def _begin(self) -> None:
        """Also when another program switched the camera off since."""
        if self._kind == NOTHING:
            self._use(self._source)
        else:
            self._go()

    def _use(self, kind: str) -> None:
        if kind == self._kind:
            return
        self._kind = kind
        self._saver.change("live_camera", kind)
        if kind == WEBCAM:
            self._webcams.look()
        self._get.refresh()
        self._go()
        self._show()

    def _use_webcam(self, name: str) -> None:
        self._saver.change("live_webcam", name)
        self._go()
        self._show()

    def _use_side(self, side: str) -> None:
        self._side_choice = side
        self._saver.change("live_phone_side", side)
        self._go()
        self._show()

    def _go(self) -> None:
        """Whatever was watched before ends, also when the new choice is not ready yet."""
        self._waits = not self._can_watch
        if self._waits:
            self.watch_wanted.emit(NOTHING, None)
        else:
            self.watch_wanted.emit(self._kind, self._which)

    def _save_mirror(self, mirror: bool) -> None:
        self._saver.change("live_mirror", mirror)
        self._tell_follow()

    def _save_strength(self, steps: int) -> None:
        """Saved when the slider is let go, and shown while it moves."""
        self._strength_words.setText(_strength_words(steps))
        if not self._strength.isSliderDown():
            self._saver.change("live_face_strength", steps / STEPS)
            self._tell_follow()

    def _tell_follow(self) -> None:
        self.follow_wanted.emit(self._mirror.isChecked(), self._strength.value() / STEPS)

    def _show_refusal(self, words: str) -> None:
        if words:
            self._problem.say(words, Tone.BAD)
        else:
            self._problem.leave()

    def _look_at_needs(self) -> None:
        self._get.refresh()
        self._refresh()

    def _refresh(self) -> None:
        self._waits = self._state is not None and (self._waits or self._get.is_needed)
        if self._waits and self._can_watch:
            self._go()
        self._show()

    def _show(self) -> None:
        kind = self._kind
        if kind == WEBCAM and self.isVisible():
            self._webcams.look()
        is_usable = self._is_watching or self._can_watch
        self._sources.setCurrentIndex(self._sources.findData(self._source))
        self._webcams.setVisible(kind == WEBCAM and not self._webcams.is_empty)
        self._no_webcam.setVisible(kind == WEBCAM and self._webcams.is_empty)
        self._guide.setVisible(kind == PHONE)
        self._sides.choose(self._side_choice)
        self._side.setVisible(kind == PHONE and is_usable)
        for part in (self._try, self._follow):
            part.setVisible(kind != NOTHING and is_usable)
        self._show_try()

    def _show_try(self) -> None:
        state, watching = self._state, self._is_watching
        sees_face = watching and state.sees_face
        is_left_off = state is not None and state.shown and self._can_watch and not watching
        copies = self._kind != NOTHING and not is_left_off
        self._start.setVisible(not copies)
        self._stop.setVisible(copies)
        for part in (self._picture, self._sees):
            part.setVisible(watching)
        self._straight.setEnabled(sees_face)
        if sees_face:
            self._sees.show_words("I see your face", Tone.GOOD)
        else:
            self._sees.show_words("I do not see a face", Tone.WARNING)
        self._words.setText(self._try_words())
        if not (watching and self.isVisible()):
            self._timer.stop()
            self._picture.show_image(None)
        elif not self._timer.isActive():
            self._timer.start()

    def _try_words(self) -> str:
        if self._state is None:
            return START_FIRST
        if not self._state.shown:
            return SHOW_FIRST
        if not self._is_watching:
            return CAMERA_OFF
        return SEEN if self._state.sees_face else NOT_SEEN

    def _fetch_picture(self) -> None:
        if self._is_fetching:
            return
        self._is_fetching = True
        is_mirrored = self._mirror.isChecked()
        self._background.run(
            lambda: _as_image(self._take_picture, is_mirrored),
            self._show_picture,
            lambda _error: self._show_picture(None),
        )

    def _show_picture(self, image: QImage | None) -> None:
        self._is_fetching = False
        if self._timer.isActive():
            self._picture.show_image(image)


def _as_image(take_picture: Callable[[], bytes | None], is_mirrored: bool) -> QImage | None:
    """None while the camera has no picture or the service does not answer."""
    try:
        jpeg = take_picture()
    except AppError:
        return None
    image = QImage.fromData(jpeg) if jpeg else QImage()
    if image.isNull():
        return None
    return image.transformed(QTransform.fromScale(-1, 1)) if is_mirrored else image


def _explained(title: str, note: QWidget, choice: QWidget) -> QWidget:
    """A choice with a note below it that says what the chosen one does."""
    result = QWidget()
    result.setLayout(column(setting_line(title, "", choice), note, gap=4))
    return result


def _strength_words(steps: int) -> str:
    return f"{100 * steps // STEPS} %"
