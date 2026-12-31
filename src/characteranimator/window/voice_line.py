"""One voice in the list: hear it, see how long it is and whose it is, rename or remove it."""

from pathlib import Path

from PySide6.QtCore import QRectF, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPaintEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.characters import Character
from characteranimator.app.portraits import PORTRAIT_FILE
from characteranimator.app.sound_shape import SoundShape
from characteranimator.app.voice_library import NamedVoice
from characteranimator.voices.generator import LONGEST_SAMPLE_SECONDS
from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import IconButton, Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.painting import rounded, smooth_painter
from characteranimator.window.material.pressable import draw_drawing
from characteranimator.window.material.scheme import Type
from characteranimator.window.rounded_picture import paint_rounded
from characteranimator.window.short_text import ShortText
from characteranimator.window.sound_picture import SoundPicture
from characteranimator.window.video_line import length_words
from characteranimator.window.widgets import column, row

FACE = 32
DRAWING = 20


class VoiceLine(Card):
    play_wanted = Signal()
    rename_wanted = Signal()
    remove_wanted = Signal()

    def __init__(self, voice: NamedVoice):
        super().__init__()
        self.voice = voice
        self.picture = SoundPicture()
        self._play = _PlayButton()
        self._play.clicked.connect(self.play_wanted)
        self._name = ShortText("", Type.TITLE_MEDIUM)
        self._about = ShortText("", Type.BODY_SMALL, scheme.ON_SURFACE_VARIANT)
        self._face = _Face()
        self._whose = ShortText("", Type.BODY_SMALL)
        self._rename = IconButton(Drawing.PENCIL, "Rename")
        self._rename.clicked.connect(self.rename_wanted)
        self._remove = IconButton(Drawing.TRASH, "Remove")
        self._remove.clicked.connect(self.remove_wanted)
        whose = row(self._face, gap=8)
        whose.addWidget(self._whose, 1)
        layout = row(self._play, gap=16)
        layout.addLayout(column(None, self._name, self._about, None, gap=2), 3)
        layout.addWidget(self.picture, 6)
        layout.addLayout(whose, 3)
        layout.addLayout(row(self._rename, self._remove, gap=0))
        layout.setContentsMargins(16, 14, 16, 14)
        self.setLayout(layout)
        self.show_voice(voice, "")

    def show_voice(self, voice: NamedVoice, whose: str, owner: Character | None = None) -> None:
        """`whose` says where it is the default; `owner` is the character shown beside that."""
        self.voice = voice
        self._name.set_words(voice.name)
        self._whose.set_words(whose or "No default")
        self._face.show_file(owner.folder / PORTRAIT_FILE if owner else None)
        self._rename.setAccessibleName(f"Rename {voice.name}")
        self._remove.setAccessibleName(f"Remove {voice.name}")
        self.setAccessibleName(voice.name)
        self.show_playing(False)

    def show_shape(self, shape: SoundShape | None) -> None:
        """None when the file cannot be read as sound."""
        self._play.setEnabled(shape is not None)
        if shape is None:
            self._about.set_words(f"{self.voice.id} · cannot be played")
            return
        self.picture.show_loudness(shape.loudness)
        words = f"{self.voice.id} · {length_words(shape.seconds)}"
        if shape.seconds > LONGEST_SAMPLE_SECONDS:
            words = f"{words} · too long, use {LONGEST_SAMPLE_SECONDS} seconds at most"
        self._about.set_words(words)

    def show_playing(self, is_playing: bool) -> None:
        self._play.show_playing(is_playing, self.voice.name)


class _PlayButton(IconButton):
    def __init__(self):
        super().__init__(Drawing.PLAY, "Play")
        self._paints = Look.TONAL.value

    def show_playing(self, is_playing: bool, name: str) -> None:
        self._paints = (Look.FILLED if is_playing else Look.TONAL).value
        self._layer.set_colour(self._paints.content)
        self.set_drawing(Drawing.PAUSE if is_playing else Drawing.PLAY)
        self.setToolTip("Pause" if is_playing else "Play")
        self.setAccessibleName(f"Pause {name}" if is_playing else f"Play {name}")

    def _paint_content(self, painter: QPainter, area: QRectF) -> None:
        edge = (area.width() - DRAWING) / 2
        colour = self._content_colour(self._paints.content, self._paints.content)
        draw_drawing(painter, area.adjusted(edge, edge, -edge, -edge), self._drawing, colour)


class _Face(QWidget):
    """The portrait of a character in a circle. Not there until the portrait has been drawn."""

    def __init__(self):
        super().__init__()
        self._picture = QImage()
        self.setFixedSize(FACE, FACE)
        self.hide()

    def show_file(self, file: Path | None) -> None:
        self._picture = QImage(str(file)) if file else QImage()
        self.setVisible(not self._picture.isNull())
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        area = QRectF(self.rect())
        painter = smooth_painter(self)
        painter.fillPath(rounded(area, FACE / 2), QColor(scheme.SURFACE_CONTAINER_HIGHEST))
        paint_rounded(painter, area, self._picture, FACE / 2)
