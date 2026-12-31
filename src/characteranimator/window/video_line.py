"""One video in the list: a still, its name, how far it is, and what can be done with it."""

from pathlib import Path

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPaintEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.video_summary import Progress, VideoSummary
from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import IconButton
from characteranimator.window.material.card import ClickCard, words_label
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.material.menu import Menu
from characteranimator.window.material.painting import rounded, smooth_painter
from characteranimator.window.material.pressable import draw_drawing
from characteranimator.window.material.scheme import Corner, Type
from characteranimator.window.rounded_picture import paint_rounded
from characteranimator.window.short_text import ShortText
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import column, row

STILL_WIDTH, STILL_HEIGHT = 96, 54
STILL_DRAWING = 24
LENGTH_WIDTH, STATUS_WIDTH = 48, 136
TONES = {
    Progress.READY: Tone.GOOD,
    Progress.FAILED: Tone.BAD,
    Progress.NEEDS_APPROVAL: Tone.WARNING,
    Progress.OUT_OF_DATE: Tone.WARNING,
    Progress.WAITING: Tone.QUIET,
}
NOTES = {
    Progress.WAITING: "Not made yet",
    Progress.NEEDS_APPROVAL: "A step waits for approval",
}


class VideoLine(ClickCard):
    """`pressed` opens the video."""

    play_wanted = Signal()
    rename_wanted = Signal()
    copy_wanted = Signal()
    delete_wanted = Signal()

    def __init__(self, video: VideoSummary):
        super().__init__()
        self._making = ""
        self._still = Still()
        self._name = ShortText("", Type.TITLE_MEDIUM)
        self._note = ShortText("", Type.BODY, scheme.ON_SURFACE_VARIANT)
        self._length = words_label("", Type.BODY, scheme.ON_SURFACE_VARIANT)
        self._length.setFixedWidth(LENGTH_WIDTH)
        self._length.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._length.setToolTip("Length")
        self._status = StatusChip("", Tone.QUIET)
        self._status.setFixedWidth(STATUS_WIDTH)
        self._play = IconButton(Drawing.PLAY, "Play")
        self._play.clicked.connect(self.play_wanted)
        keeps_its_room = self._play.sizePolicy()
        keeps_its_room.setRetainSizeWhenHidden(True)
        self._play.setSizePolicy(keeps_its_room)
        self._more = IconButton(Drawing.MORE, "More")
        self._more.clicked.connect(self._open_menu)
        layout = row(self._still, gap=16)
        layout.addLayout(column(None, self._name, self._note, None, gap=2), 1)
        layout.addWidget(self._length)
        layout.addWidget(self._status)
        layout.addLayout(row(self._play, self._more, gap=4))
        self.setLayout(layout)
        layout.setContentsMargins(12, 12, 12, 12)
        self._menu = Menu(self)
        self._menu.add("Rename…", Drawing.PENCIL, self.rename_wanted.emit)
        self._menu.add("Make a copy", Drawing.COPY, self.copy_wanted.emit)
        self._menu.add("Delete…", Drawing.TRASH, self.delete_wanted.emit, danger=True)
        self.show_video(video)

    def show_video(self, video: VideoSummary) -> None:
        self.video = video
        note = video.note or NOTES.get(video.progress, "")
        length = length_words(video.seconds)
        self._name.set_words(video.name)
        self._note.set_words(note)
        self._length.setText(length)
        self._show_status()
        self._play.setVisible(video.finished_file is not None)
        if video.finished_file is None:
            self._still.clear()
        self.setAccessibleName(video.name)
        self.setAccessibleDescription(f"{video.progress.value}. {note}. Length {length}")

    def show_making(self, words: str) -> None:
        """Which part of it is being made now, instead of how far it is. Empty when none is."""
        if words != self._making:
            self._making = words
            self._show_status()

    def _show_status(self) -> None:
        if self._making:
            self._status.show_words(self._making, Tone.ACTIVE)
        else:
            self._status.show_words(self.video.progress.value, TONES[self.video.progress])

    def show_still(self, file: Path) -> None:
        self._still.show_file(file)

    def _open_menu(self) -> None:
        self._menu.popup(self._more.mapToGlobal(QPoint(0, self._more.height())))


class Still(QWidget):
    """A small picture of the video, or a drawing while there is none."""

    def __init__(self):
        super().__init__()
        self._image = QImage()
        self._version: int | None = None
        self.setFixedSize(STILL_WIDTH, STILL_HEIGHT)

    def show_file(self, file: Path) -> None:
        version = file.stat().st_mtime_ns
        if version != self._version:
            self._image, self._version = QImage(str(file)), version
            self.update()

    def clear(self) -> None:
        self._image, self._version = QImage(), None
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        area = QRectF(self.rect())
        with smooth_painter(self) as painter:
            painter.fillPath(rounded(area, Corner.SMALL), QColor(scheme.SURFACE_CONTAINER_HIGHEST))
            if not self._image.isNull():
                paint_rounded(painter, area, self._image, Corner.SMALL)
                return
            middle = QRectF(0, 0, STILL_DRAWING, STILL_DRAWING)
            middle.moveCenter(area.center())
            draw_drawing(painter, middle, Drawing.VIDEO, QColor(scheme.ON_SURFACE_VARIANT))


def length_words(seconds: float | None) -> str:
    if seconds is None:
        return "–"
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes}:{rest:02}"
