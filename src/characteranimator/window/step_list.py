"""The steps of making a video, one below the other, joined by a line."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPaintEvent, QPen
from PySide6.QtWidgets import QVBoxLayout, QWidget

from characteranimator.app.stage_status import StageState, StageStatus
from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.card import words_label
from characteranimator.window.material.chips import TONES, StatusChip
from characteranimator.window.material.painting import smooth_painter
from characteranimator.window.material.pressable import draw_drawing
from characteranimator.window.material.progress import LinearProgress
from characteranimator.window.material.scheme import Type
from characteranimator.window.steps import DRAWINGS, STEPS
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import breakable, column, row

STATES = {
    StageState.DONE: ("Done", Tone.GOOD),
    StageState.WAITING: ("Waiting", Tone.QUIET),
    StageState.OUT_OF_DATE: ("Runs again", Tone.WARNING),
    StageState.NEEDS_APPROVAL: ("Needs approval", Tone.WARNING),
    StageState.FAILED: ("Failed", Tone.BAD),
}
DISC, DRAWING_SIZE = 40, 20
GAP = 6  # between a disc and the line that leads to it
HEIGHT = 76
STATUS_WIDTH = 140


class StepList(QWidget):
    def __init__(self):
        super().__init__()
        self._lines: dict[str, StepLine] = {}
        self._running = ""
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(0)

    @property
    def lines(self) -> dict[str, "StepLine"]:
        """By the name of the step."""
        return self._lines

    def show_steps(self, steps: list[StageStatus]) -> None:
        if [step.stage for step in steps] != list(self._lines):
            self._make_lines([step.stage for step in steps])
        for step in steps:
            if step.stage != self._running:
                self._lines[step.stage].show_status(step)

    def show_running(self, stage: str, fraction: float | None = None) -> None:
        """Without a `fraction` it is not known yet how far the step is."""
        if stage in self._lines:
            self._running = stage
            self._lines[stage].show_running(fraction)

    def end_running(self) -> None:
        """The next `show_steps` tells what became of the step."""
        self._running = ""

    def _make_lines(self, stages: list[str]) -> None:
        for line in self._lines.values():
            self._column.removeWidget(line)
            line.deleteLater()
        ends = (stages[0], stages[-1]) if stages else ("", "")
        self._lines = {
            stage: StepLine(stage, is_first=stage == ends[0], is_last=stage == ends[1])
            for stage in stages
        }
        for line in self._lines.values():
            self._column.addWidget(line)


class StepLine(QWidget):
    def __init__(self, stage: str, is_first: bool, is_last: bool):
        super().__init__()
        self._drawing = DRAWINGS[stage]
        self._is_first, self._is_last = is_first, is_last
        self._is_done = False
        self._tone = Tone.QUIET
        title, self._about = STEPS[stage]
        self._note = words_label(self._about, Type.BODY, scheme.ON_SURFACE_VARIANT, wrap=True)
        self.bar = LinearProgress()
        self.bar.setAccessibleName(title)
        self.bar.hide()
        self.chip = StatusChip("", Tone.QUIET)
        status = QWidget()
        status.setFixedWidth(STATUS_WIDTH)  # so that longer words never push the line
        status.setLayout(row(None, self.chip))
        words = column(None, words_label(title, Type.TITLE_MEDIUM), self._note, gap=2)
        words.addSpacing(4)
        words.addWidget(self.bar)
        words.addStretch(1)
        layout = row(gap=16)
        layout.setContentsMargins(DISC + 16, 8, 0, 8)
        layout.addLayout(words, 1)
        layout.addWidget(status)
        self.setLayout(layout)
        self.setMinimumHeight(HEIGHT)

    def show_status(self, step: StageStatus) -> None:
        words, self._tone = STATES[step.state]
        self._is_done = step.state is StageState.DONE
        self.chip.show_words(words, self._tone)
        reason = step.reason[:1].upper() + step.reason[1:]
        self._note.setText(breakable(reason) or self._about)
        self.bar.hide()
        self.update()

    def show_running(self, fraction: float | None) -> None:
        self._tone, self._is_done = Tone.ACTIVE, False
        if fraction is None:
            self.bar.set_busy(True)
            self.chip.show_words("Running", Tone.ACTIVE)
        else:
            self.bar.set_fraction(fraction)
            self.chip.show_words(f"Running, {fraction:.0%}", Tone.ACTIVE)
        self._note.setText(self._about)
        self.bar.show()
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        look = TONES[self._tone]
        disc = QRectF(0, (self.height() - DISC) / 2, DISC, DISC)
        middle = disc.center().x()
        with smooth_painter(self) as painter:
            painter.setPen(QPen(QColor(scheme.OUTLINE_VARIANT), 2))
            if not self._is_first:
                painter.drawLine(QPointF(middle, 0), QPointF(middle, disc.top() - GAP))
            if not self._is_last:
                painter.drawLine(
                    QPointF(middle, disc.bottom() + GAP), QPointF(middle, self.height())
                )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(look.ground))
            painter.drawEllipse(disc)
            place = QRectF(0, 0, DRAWING_SIZE, DRAWING_SIZE)
            place.moveCenter(disc.center())
            drawing = Drawing.TICK if self._is_done else self._drawing
            draw_drawing(painter, place, drawing, QColor(look.words))
