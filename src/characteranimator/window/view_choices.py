"""Chooses how much of a character is shown, where the camera stands, and where it looks."""

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from characteranimator.app.camera_library import CameraLibrary
from characteranimator.config import (
    LEAST_BESIDE_SCREEN,
    WIDEST_ANGLE,
    LiveViewSettings,
    ViewSettings,
)
from characteranimator.window.camera_bar import CameraBar
from characteranimator.window.choice_cards import ChoiceCard, ChoiceCards
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.material.slider import Slider
from characteranimator.window.material.switch import Switch
from characteranimator.window.radio_lines import Choice, RadioLines
from characteranimator.window.view_pictures import BodyPicture, CameraPlan
from characteranimator.window.widgets import column, row, text

BODIES = {
    "full": Choice("Full body", "From head to feet."),
    "torso": Choice("Waist up", "It stays on its spot."),
}
LIVE_BODIES = {
    "shoulders": Choice(
        "Shoulders up", "Its face, large. Your camera leads its head and shoulders, not its hands."
    ),
    **{name: BODIES[name] for name in ("torso", "full")},
}
CARD_NARROWEST, CARD_WIDEST = 160, 260
STILL = Choice("Still", "The camera stays where you put it.")
GENTLE = Choice("Gentle", "It floats about a little, as if somebody holds it.")
MOVES = {
    "still": STILL,
    "gentle": GENTLE,
    "dynamic": Choice(
        "Dynamic", "Cuts to other angles as you talk, and comes near when it counts."
    ),
}
LIVE_MOVES = {
    "still": STILL,
    "gentle": GENTLE,
    "dynamic": Choice("Dynamic", "Glides to another angle now and then, without cuts."),
}
LOOKS = {"camera": "Front view", "screen": "Side view"}
LOOK_NOTES = {
    "camera": "The character looks straight out of the picture.",
    "screen": "The character looks past the edge of the picture, and out of it now and then.",
}
FROM_YOUR_CAMERA = (
    "The angle comes from your camera by itself. To choose one by hand, press “Set by hand” under "
    "“Your camera”."
)
BESIDE_SCREEN = 35  # degrees, for a camera that stood too near the screen
ZOOM_STEPS = 100  # of the slider, to the usual size
TELL_EVERY_MS = 100
SLIDER_NARROWEST, WORDS_WIDTH = 120, 104


class ViewChoices(QWidget):
    changed = Signal(dict)  # the new value of each setting, by its own name

    def __init__(self, cameras: CameraLibrary, is_live: bool = False):
        """While a slider moves, `is_live` tells its value as well, not only when it is let go."""
        super().__init__()
        self._is_live = is_live
        self._view = ViewSettings()
        self._moving: str | None = None  # the setting whose slider has something to tell
        self._soon = QTimer(self, singleShot=True, interval=TELL_EVERY_MS)
        self._soon.timeout.connect(self._tell_moving)

        self._bodies = ChoiceCards(CARD_NARROWEST, CARD_WIDEST)
        self._bodies.offer(
            {
                name: ChoiceCard(BodyPicture(name), choice.words, choice.note)
                for name, choice in (LIVE_BODIES if is_live else BODIES).items()
            }
        )
        self._bodies.picked.connect(lambda name: self._change(body=name))
        self._cameras = CameraBar(cameras, has_script=not is_live)
        self._cameras.picked.connect(lambda place: self._change(**place.model_dump()))
        self._plan = CameraPlan()
        self._sliders: dict[str, Slider] = {}
        self._scales = {"camera_zoom": ZOOM_STEPS}
        self._words: dict[str, tuple[QLabel, Callable[[int], str]]] = {}
        self._moves = RadioLines(LIVE_MOVES if is_live else MOVES)
        self._moves.picked.connect(lambda name: self._change(camera_moves=name))
        self._looks = Segmented(LOOKS)
        self._looks.setAccessibleName("Character")
        self._looks.picked.connect(self._look_at)
        self._look_note = text("", "muted", wrap=True)
        self._microphone = Switch("Microphone on an arm")
        self._microphone.setAccessibleDescription("It stands in front of the character.")
        self._microphone.clicked.connect(lambda on: self._change(microphone=on))
        layout = column(self._bodies, gap=20)
        layout.addLayout(self._camera_controls())
        layout.addLayout(_titled("Camera movement", self._moves))
        if not is_live:
            looking = _titled("Character", self._look_note)
            looking.insertLayout(1, row(self._looks, None, gap=0))
            layout.addLayout(looking)
        layout.addWidget(self._microphone, 0, Qt.AlignmentFlag.AlignLeft)
        self.setLayout(layout)
        self.show_view(self._view)

    @property
    def is_moving(self) -> bool:
        """A slider is held, or its last value was not told yet."""
        return self._moving is not None or any(s.isSliderDown() for s in self._sliders.values())

    def show_view(self, view: ViewSettings) -> None:
        """Shows the choices without telling anyone."""
        self._view = view
        self._bodies.choose(view.body)
        self._moves.choose(view.camera_moves)
        self._looks.choose(view.looks_at)
        self._look_note.setText(LOOK_NOTES[view.looks_at])
        self._microphone.setChecked(view.microphone)
        for name, slider in self._sliders.items():
            slider.setValue(round(getattr(view, name) * self._scales.get(name, 1)))
        is_yours = isinstance(view, LiveViewSettings) and view.from_my_camera
        self._from_yours.setVisible(is_yours)
        for part in self._by_hand:
            part.setVisible(not is_yours)
        self._show_camera()

    def _camera_controls(self) -> QVBoxLayout:
        place = column(gap=0)
        place.addLayout(
            self._slider("camera_angle", "Side", -WIDEST_ANGLE, WIDEST_ANGLE, self._angle_words)
        )
        place.addLayout(self._slider("camera_height", "Height", -20, 30, height_words))
        by_hand = QWidget()
        by_hand.setLayout(place)
        sliders = column(by_hand, gap=0)
        sliders.addLayout(
            self._slider("camera_zoom", "Closeness", 60, 160, lambda steps: f"{steps} %")
        )
        beside = row(self._plan, gap=16)
        beside.addLayout(sliders, 1)
        beside.setAlignment(self._plan, Qt.AlignmentFlag.AlignTop)
        self._by_hand = (self._cameras, self._plan, by_hand)
        self._from_yours = text(FROM_YOUR_CAMERA, "muted", wrap=True)
        result = _titled("Where the camera stands", self._from_yours, self._cameras)
        result.addLayout(beside)
        return result

    def _slider(
        self, name: str, title: str, least: int, most: int, words_of: Callable[[int], str]
    ) -> QVBoxLayout:
        slider = Slider(least, most)
        slider.setSingleStep(5)
        slider.setMinimumWidth(SLIDER_NARROWEST)
        slider.setAccessibleName(f"Camera: {title.lower()}")
        slider.set_value_words(words_of)
        slider.valueChanged.connect(lambda _steps: self._slide(name))
        slider.sliderReleased.connect(lambda: self._let_go(name))
        self._sliders[name] = slider
        words = text("", "muted")
        words.setMinimumWidth(WORDS_WIDTH)
        words.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._words[name] = (words, words_of)
        result = column(gap=0)
        result.addLayout(row(text(title, "name"), None, words, gap=8))
        result.addWidget(slider)
        return result

    def _slide(self, name: str) -> None:
        self._show_camera()
        if self._is_live and self._sliders[name].isSliderDown():
            self._moving = name
            if not self._soon.isActive():
                self._soon.start()

    def _let_go(self, name: str) -> None:
        self._soon.stop()
        self._moving = None
        self._change(**{name: self._value(name)})

    def _tell_moving(self) -> None:
        name, self._moving = self._moving, None
        if name:
            self.changed.emit({name: self._value(name)})

    def _value(self, name: str) -> int | float:
        steps = self._sliders[name].value()
        return steps / self._scales[name] if name in self._scales else steps

    def _look_at(self, what: str) -> None:
        changes = {"looks_at": what}
        angle = self._view.camera_angle
        if what == "screen" and abs(angle) < LEAST_BESIDE_SCREEN:
            changes["camera_angle"] = -BESIDE_SCREEN if angle < 0 else BESIDE_SCREEN
        self._change(**changes)

    def _change(self, **changes: object) -> None:
        self.show_view(self._view.model_copy(update=changes))
        self.changed.emit(changes)

    def _seen_view(self) -> ViewSettings:
        """The choices with the places the sliders are at now."""
        return self._view.model_copy(update={name: self._value(name) for name in self._sliders})

    def _show_camera(self) -> None:
        view = self._seen_view()
        self._plan.show_view(view)
        self._cameras.show_place(view.place)
        for name, (label, words_of) in self._words.items():
            label.setText(words_of(self._sliders[name].value()))

    def _angle_words(self, angle: int) -> str:
        """Beside a screen the camera cannot stand straight ahead."""
        return side_words(self._view.model_copy(update={"camera_angle": angle}).bearing)


def side_words(angle: int) -> str:
    if angle == 0:
        return "Straight ahead"
    return f"{abs(angle)}° to its {'left' if angle > 0 else 'right'}"


def height_words(angle: int) -> str:
    if angle == 0:
        return "Level"
    return f"{abs(angle)}° from {'above' if angle > 0 else 'below'}"


def _titled(title: str, *parts: QWidget) -> QVBoxLayout:
    return column(text(title, "name"), *parts, gap=8)
