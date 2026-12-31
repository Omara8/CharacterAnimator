"""How the video looks: the camera, the background, and how the character moves about."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from characteranimator.app.camera_library import CameraLibrary
from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.video_choices import VideoChoices
from characteranimator.window.folding import Fold
from characteranimator.window.icons import Drawing
from characteranimator.window.look_cards import LookCards
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.slider import Slider
from characteranimator.window.material.switch import Switch
from characteranimator.window.settings_parts import card, fill_page
from characteranimator.window.widgets import button, column, row, text

ROAM_STEPS = 10
SLIDER_WIDEST = 400


class StyleTab(QWidget):
    """Every choice is saved for this video as soon as it is made."""

    changed = Signal()

    def __init__(self, choices: VideoChoices, characters: CharacterLibrary, cameras: CameraLibrary):
        super().__init__()
        self._choices = choices
        self._characters = characters
        self._video = ""
        self._walk_in = Switch("Walks in at the start")
        self._walk_in.clicked.connect(lambda on: self._change({"performance.walk_in": on}))
        self._walk_in_fold = Fold(self._walk_in, gap=8)
        self._roam = Slider(0, 2 * ROAM_STEPS)
        self._roam.setAccessibleName("Walking")
        self._roam.setMaximumWidth(SLIDER_WIDEST)
        self._roam.set_value_words(_roam_words)
        self._roam.sliderReleased.connect(self._save_roam)
        self._take = text("", "muted", wrap=True)
        self._look = LookCards(
            cameras,
            {
                "walking": card("Walking", "", self._walking_controls()),
                "take": card("Movements", "", self._take_line()),
            },
            has_character=False,  # it has a step of its own
        )
        self._look.changed.connect(self._change)
        fill_page(self, self._look)

    def take_from(self, choices: VideoChoices) -> None:
        """Another place to keep the choices in, such as the layers of a video."""
        self._choices = choices

    def open_video(self, video: str) -> None:
        self._video = video
        self._refresh()

    def _walking_controls(self) -> QWidget:
        line = row(text("None", "muted"), gap=12)
        line.addWidget(self._roam, 1)
        line.addWidget(text("A lot", "muted"))
        line.addStretch(0)
        layout = column(gap=0)
        layout.addLayout(line)
        layout.addWidget(self._walk_in_fold)
        result = QWidget()
        result.setLayout(layout)
        return result

    def _take_line(self) -> QWidget:
        another = button("Another take", self._another_take, Look.TONAL, Drawing.AGAIN)
        line = row(another, gap=16)
        line.addWidget(self._take, 1)
        result = QWidget()
        result.setLayout(line)
        return result

    def _change(self, changes: dict[str, object]) -> None:
        for key, value in changes.items():
            self._choices.change(self._video, key, value)
        self._refresh()
        self.changed.emit()

    def _save_roam(self) -> None:
        self._change({"performance.roam": self._roam.value() / ROAM_STEPS})

    def _another_take(self) -> None:
        seed = self._choices.settings(self._video).performance.seed
        self._change({"performance.seed": seed + 1})

    def _refresh(self) -> None:
        settings = self._choices.settings(self._video)
        performance = settings.performance
        in_use = self._choices.character(self._video)
        self._look.show_look(self._characters.all(), in_use, settings)
        self._walk_in.setChecked(performance.walk_in)
        self._roam.setValue(round(performance.roam * ROAM_STEPS))
        self._take.setText(f"Same voice, other movements. This is number {performance.seed}.")
        is_puppet = self._look.is_puppet
        self._look.show_card("walking", not is_puppet and not performance.stands_still)
        self._look.show_card("take", not is_puppet)
        self._walk_in_fold.set_open(not performance.is_transparent)


def _roam_words(value: int) -> str:
    """Said as a share of the normal amount, which is in the middle."""
    return "None" if value == 0 else f"{value * 100 // ROAM_STEPS} %"
