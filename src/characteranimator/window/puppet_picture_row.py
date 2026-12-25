"""One picture of a new puppet: what it looks like, which part it is, and whether it can be used."""

from collections.abc import Sequence

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QLabel

from characteranimator.app.puppet_parts import Part
from characteranimator.app.puppet_pictures import Backdrop, PuppetPicture
from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import IconButton
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.material.dropdown import Dropdown
from characteranimator.window.material.scheme import Type
from characteranimator.window.pictures import image_of
from characteranimator.window.short_text import ShortText
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import column, row

THUMBNAIL = 56
TONES = {Backdrop.CLEAR: Tone.GOOD, Backdrop.KEY: Tone.GOOD}
CHOICE_WIDTH = (190, 232)  # the narrowest and the widest
NOT_USED = "Not used"


class PictureRow(QFrame):
    changed = Signal()
    removed = Signal()

    def __init__(self, picture: PuppetPicture, parts: Sequence[Part]):
        super().__init__()
        self.picture = picture
        self._parts: list[Part | None] = []
        name = ShortText(picture.file.name, Type.LABEL)
        size = f"{picture.size[0]} x {picture.size[1]}" if picture.thumbnail else ""
        self._choice = Dropdown()
        self._choice.setAccessibleName(f"Part shown in {picture.file.name}")
        self._choice.setMinimumWidth(CHOICE_WIDTH[0])
        self._choice.setMaximumWidth(CHOICE_WIDTH[1])
        self._choice.setEnabled(picture.backdrop.usable)
        self._choice.currentIndexChanged.connect(lambda _place: self.changed.emit())
        remove = IconButton(Drawing.CROSS, "Remove")
        remove.setAccessibleName(f"Remove {picture.file.name}")
        remove.clicked.connect(self.removed.emit)
        state = row(StatusChip(picture.backdrop.value, TONES.get(picture.backdrop, Tone.BAD)))
        state.addWidget(ShortText(size, Type.BODY_SMALL, scheme.ON_SURFACE_VARIANT), 1)
        words = column(name, gap=4)
        words.addLayout(state)
        layout = row(_thumbnail(picture), gap=12)
        layout.setContentsMargins(16, 8, 8, 8)
        layout.addLayout(words, 1)
        layout.addWidget(self._choice, 1)
        layout.addWidget(remove)
        self.setLayout(layout)
        self.offer(parts)
        self.choose(picture.suggested)

    @property
    def part(self) -> Part | None:
        return self._parts[self._choice.currentIndex()]

    def choose(self, part: Part | None) -> None:
        self._choice.setCurrentIndex(self._parts.index(part))

    def offer(self, parts: Sequence[Part]) -> None:
        """Let people choose from these parts. The chosen one must be among them."""
        offered = [None, *parts]
        if offered == self._parts:
            return
        chosen = self.part if self._parts else None
        with QSignalBlocker(self._choice):
            self._parts = offered
            self._choice.clear()
            self._choice.addItems([part.title if part else NOT_USED for part in offered])
            self.choose(chosen)


def _thumbnail(picture: PuppetPicture) -> QLabel:
    label = QLabel()
    label.setFixedSize(THUMBNAIL, THUMBNAIL)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    if picture.thumbnail:
        ratio = label.devicePixelRatioF()
        image = image_of(picture.thumbnail).scaled(
            label.size() * ratio,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        image.setDevicePixelRatio(ratio)
        label.setPixmap(QPixmap.fromImage(image))
    return label
