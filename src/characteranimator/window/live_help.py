"""How to bring the live character into a stream, and how to call it from elsewhere."""

import json
import sys
from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from characteranimator.programs.program import program_place
from characteranimator.service.client import HOST, PORT, VOICE_PAGE
from characteranimator.service.together import Together
from characteranimator.window.icons import Drawing
from characteranimator.window.live_stream_steps import (
    NOT_TWICE,
    PICTURE_NOTE,
    PICTURE_STEPS,
    SOUND_NOTE,
    SOUND_STEPS,
)
from characteranimator.window.live_together import TogetherSwitch
from characteranimator.window.material.buttons import IconButton, Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.material.snackbar import Snackbar
from characteranimator.window.settings_parts import card
from characteranimator.window.widgets import button, column, row, text

ADDRESS = f"http://{HOST}:{PORT}"
START, WAVE = "live", "live move wave"
WATCH = "live watch webcam"
PRESET, MUTE = "live preset robot", "live mute"


def wave_by_address(system: str = sys.platform) -> str:
    """A line to type. In the older PowerShell, plain `curl` is something else."""
    wish = json.dumps({"name": "wave"})
    if system == "win32":
        quoted = wish.replace('"', '\\"')
        return f'curl.exe {ADDRESS}/move -d "{quoted}"'
    return f"curl {ADDRESS}/move -d '{wish}'"


def stream_card(together: Together) -> Card:
    """How to add the character to a scene once, and the switch that starts it from then on."""
    return card(
        "Add it to Streamlabs or OBS",
        "Only once. The picture and the voice are two separate sources. No window opens.",
        text("The picture, 1920 by 1080 and see-through", "name", wrap=True),
        _steps(PICTURE_STEPS),
        text(PICTURE_NOTE, "muted", wrap=True),
        text("The voice", "name"),
        _steps(SOUND_STEPS),
        VoiceFile(),
        text(f"{SOUND_NOTE} {NOT_TWICE}", "muted", wrap=True),
        TogetherSwitch(together),
    )


class VoiceFile(QWidget):
    """Copies the place of the file that a browser source opens to get the voice."""

    def __init__(self):
        super().__init__()
        self._copy = button(
            "Copy the place of the file", self._copy_place, Look.TONAL, Drawing.COPY
        )
        self.setLayout(row(self._copy, None))

    def _copy_place(self) -> None:
        QGuiApplication.clipboard().setText(str(VOICE_PAGE))
        self._copy.setText("Copied")


class StreamHelp(ScrollArea):
    def __init__(self, together: Together):
        super().__init__(column(stream_card(together), None))


class OutsideHelp(ScrollArea):
    """Every line to type can be copied."""

    def __init__(self):
        super().__init__(
            column(
                card(
                    "Start and steer it from outside",
                    "For a Stream Deck, a script or other software on this PC. This window does "
                    "not have to be open, and this screen shows what they changed.",
                    self._command("Start it", START),
                    self._command("Let it wave", WAVE),
                    self._command("Let it copy you", WATCH),
                    self._command("Change your voice", PRESET),
                    self._command("Mute it", MUTE),
                    text("Copy gives the line with the full place of the program.", "muted"),
                ),
                self._address_card(),
                None,
                gap=12,
            )
        )
        self._snackbar = Snackbar(self)

    def _address_card(self) -> Card:
        return card(
            "Its address",
            "Programs on this PC can also ask it directly. Nothing outside this PC can reach it.",
            self._line("Address", ADDRESS, ADDRESS),
            self._line("Example: let it wave", wave_by_address(), wave_by_address()),
            text(
                f"{ADDRESS}/choices lists every move, mood, character and microphone. "
                f"{ADDRESS}/state tells what it does now.",
                "muted",
                wrap=True,
            ),
        )

    def _command(self, title: str, arguments: str) -> QWidget:
        program = program_place()
        return self._line(title, f"{program.name} {arguments}", f'"{program}" {arguments}')

    def _line(self, title: str, words: str, copied: str) -> QWidget:
        copy = IconButton(Drawing.COPY, f"Copy: {title}")
        copy.clicked.connect(lambda _checked: self._copy(copied))
        result = QWidget()
        what = QWidget()
        what.setLayout(column(text(title, "name"), text(words, "path", wrap=True), gap=4))
        result.setLayout(row(what, copy, gap=16))
        result.layout().setStretch(0, 1)
        return result

    def _copy(self, words: str) -> None:
        QGuiApplication.clipboard().setText(words)
        self._snackbar.say("Copied")


def _steps(steps: Sequence[str]) -> QVBoxLayout:
    result = column(gap=12)
    for number, words in enumerate(steps, start=1):
        result.addLayout(_beside(text(str(number), "name"), text(words, wrap=True)))
    return result


def _beside(number: QWidget, words: QWidget) -> QHBoxLayout:
    number.setFixedWidth(16)
    line = row(number, words, gap=8)
    line.setAlignment(number, Qt.AlignmentFlag.AlignTop)
    line.setStretch(1, 1)
    return line
