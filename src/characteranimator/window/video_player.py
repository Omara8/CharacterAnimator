"""Plays one video file inside the window, with the sound in it or from a file beside it."""

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, QSizeF, Qt, QTimer, QUrl
from PySide6.QtGui import QCloseEvent, QColor, QImage, QKeyEvent, QMouseEvent, QPaintEvent
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoFrame, QVideoSink
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import IconButton, Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.painting import smooth_painter
from characteranimator.window.material.scheme import Corner
from characteranimator.window.material.slider import Slider
from characteranimator.window.rounded_picture import paint_rounded
from characteranimator.window.widgets import button, row, text

SHORT_JUMP, LONG_JUMP = 1000, 5000  # milliseconds, for the arrow and the page keys
LARGEST_GAP_MS = 100  # between the picture and a separate voice, before the voice is moved
COMPARE_EVERY_MS = 500  # longer than a moved voice needs to go on


class VideoPlayer(Card):
    """Waits for Play, or for `play`."""

    def __init__(self):
        super().__init__()
        self._sound = QAudioOutput(self)
        self._media = QMediaPlayer(self)
        self._media.setAudioOutput(self._sound)
        self._voice = QMediaPlayer(self)
        self._compare = QTimer(self, interval=COMPARE_EVERY_MS)
        self._compare.timeout.connect(self._keep_together)
        self._screen = VideoScreen()
        self._media.setVideoSink(self._screen.sink)
        self._toggle = IconButton(Drawing.PLAY, "Play")
        self._toggle.clicked.connect(self._play_or_pause)
        self.setFocusProxy(self._toggle)
        self._position = Slider(0, 0)
        self._position.setAccessibleName("Position")
        self._position.setSingleStep(SHORT_JUMP)
        self._position.setPageStep(LONG_JUMP)
        self._position.set_value_words(_clock)
        self._position.sliderMoved.connect(self._go_to)
        self._time = text("", "muted")
        self._mute = button("Sound off", self._switch_sound, Look.TEXT, Drawing.SPEAKER)
        self._full = IconButton(Drawing.FULL_SCREEN, "Full screen")
        self._full.clicked.connect(self._switch_full_screen)
        controls = row(self._toggle, gap=8)
        controls.addWidget(self._position, 1)
        controls.addWidget(self._time)
        controls.addWidget(self._mute)
        controls.addWidget(self._full)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 8)
        layout.setSpacing(8)
        layout.addWidget(self._screen, 1)
        layout.addLayout(controls)
        self._media.positionChanged.connect(self._show_position)
        self._media.durationChanged.connect(self._show_length)
        self._media.playbackStateChanged.connect(self._show_state)

    def open(self, file: Path, voice: Path | None = None) -> None:
        """Shows the first picture. `voice` is played along with a video that has no sound."""
        source = QUrl.fromLocalFile(str(file))
        if self._media.source() != source:
            self._media.setAudioOutput(None if voice else self._sound)
            self._voice.setAudioOutput(self._sound if voice else None)
            self._voice.setSource(QUrl.fromLocalFile(str(voice)) if voice else QUrl())
            self._media.setSource(source)
            self._media.pause()

    def play(self) -> None:
        self._media.play()

    def pause(self) -> None:
        self._media.pause()

    def release(self) -> None:
        """Let go of the file, so that it can be replaced, renamed or deleted."""
        for each in (self._media, self._voice):
            each.stop()
            each.setSource(QUrl())
        self._screen.clear()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self.isWindow() and event.key() == Qt.Key.Key_Escape:
            self._switch_full_screen()
        else:
            super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, _event: QMouseEvent) -> None:
        self._switch_full_screen()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Closing the full screen leads back to the player's place in the app."""
        if self.isWindow():
            event.ignore()
            self._switch_full_screen()

    def paintEvent(self, event: QPaintEvent) -> None:
        if self.isWindow():
            smooth_painter(self).fillRect(self.rect(), QColor(scheme.SURFACE_CONTAINER_LOWEST))
        else:
            super().paintEvent(event)

    def _switch_full_screen(self) -> None:
        """The layout around the player skips it while it is a window, and keeps its place."""
        fill = not self.isWindow()
        place = self.mapToGlobal(self.rect().topLeft())
        self.setWindowFlag(Qt.WindowType.Window, fill)
        if fill:
            self.move(place)  # full screen is on the monitor where the player was
            self.showFullScreen()
        else:
            self.showNormal()
        self._full.set_drawing(Drawing.LEAVE_FULL_SCREEN if fill else Drawing.FULL_SCREEN)
        self._full.setToolTip("Leave full screen" if fill else "Full screen")
        self.setFocus()

    def _play_or_pause(self) -> None:
        if self._media.isPlaying():
            self._media.pause()
        else:
            self.play()

    def _go_to(self, position_ms: int) -> None:
        self._media.setPosition(position_ms)
        self._voice.setPosition(position_ms)
        if self._media.isPlaying():
            self._voice.play()  # it may have come to its end before

    def _keep_together(self) -> None:
        """Moves the voice only when it is audibly apart, because each move interrupts it."""
        position_ms = self._media.position()
        if self._voice.isPlaying() and abs(self._voice.position() - position_ms) > LARGEST_GAP_MS:
            self._voice.setPosition(position_ms)

    def _switch_sound(self) -> None:
        muted = not self._sound.isMuted()
        self._sound.setMuted(muted)
        self._mute.setText("Sound on" if muted else "Sound off")

    def _show_state(self, state: QMediaPlayer.PlaybackState) -> None:
        playing = state is QMediaPlayer.PlaybackState.PlayingState
        self._toggle.set_drawing(Drawing.PAUSE if playing else Drawing.PLAY)
        self._toggle.setToolTip("Pause" if playing else "Play")
        if playing:
            self._voice.setPosition(self._media.position())
            self._voice.play()
            self._compare.start()
        else:
            self._voice.pause()
            self._compare.stop()

    def _show_length(self, length_ms: int) -> None:
        self._position.setRange(0, length_ms)
        self._show_position(self._media.position())

    def _show_position(self, position_ms: int) -> None:
        if not self._position.isSliderDown():
            self._position.setValue(position_ms)
        self._time.setText(f"{_clock(position_ms)} / {_clock(self._media.duration())}")


class VideoScreen(QWidget):
    """Shows the pictures that arrive at its `sink`, as large as fits, with round corners."""

    def __init__(self):
        super().__init__()
        self.sink = QVideoSink(self)
        self._image = QImage()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.sink.videoFrameChanged.connect(self._show_frame)

    @property
    def is_empty(self) -> bool:
        return self._image.isNull()

    def minimumSizeHint(self) -> QSize:
        return QSize(160, 90)

    def clear(self) -> None:
        self._image = QImage()
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        if self.is_empty:
            return
        size = QSizeF(self._image.size()).scaled(
            QSizeF(self.size()), Qt.AspectRatioMode.KeepAspectRatio
        )
        area = QRectF(0, 0, size.width(), size.height())
        area.moveCenter(QRectF(self.rect()).center())
        with smooth_painter(self) as painter:
            paint_rounded(painter, area, self._image, Corner.MEDIUM)

    def _show_frame(self, frame: QVideoFrame) -> None:
        """The last picture stays when an empty one follows it, as at the end of a video."""
        if frame.isValid():
            self._image = frame.toImage()
            self.update()


def _clock(milliseconds: int) -> str:
    minutes, seconds = divmod(milliseconds // 1000, 60)
    return f"{minutes}:{seconds:02d}"
