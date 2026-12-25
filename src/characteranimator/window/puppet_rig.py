"""Put the joints of a 2D puppet in the right place, and see at once how it moves."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.puppet_drawing import PuppetDrawing
from characteranimator.app.puppet_joints import PuppetJoints
from characteranimator.app.puppet_parts import CALM
from characteranimator.config import OutputSettings
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.chips import Banner
from characteranimator.window.material.dropdown import Dropdown
from characteranimator.window.material.scheme import Type
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.material.slider import Slider
from characteranimator.window.material.snackbar import Snackbar
from characteranimator.window.puppet_canvas import Joint, PuppetCanvas
from characteranimator.window.short_text import ShortText
from characteranimator.window.theme import Tone
from characteranimator.window.unsaved_joints import Leaving, ask_before_leaving
from characteranimator.window.widgets import button, column, error_words, row, text

HELP = (
    "Drag a point to where that part of the body turns. The arrow keys move the chosen point "
    "a little, with Shift a little more."
)
TRYING = "Choose a pose, or bend the part, to see whether it looks right."
PANEL_WIDTH = 300


class PuppetRig(QWidget):
    left = Signal(bool)  # whether something was saved

    def __init__(self, output: Callable[[], OutputSettings]):
        super().__init__()
        self._output = output
        self._joints: PuppetJoints | None = None
        self._drawing: PuppetDrawing | None = None
        self._chosen = ""
        self._bend: dict[str, float] = {}  # movements tried out by hand, on top of the pose
        self._was_saved = False
        self._title = ShortText("", Type.TITLE_LARGE)
        self._error = Banner("", Tone.BAD)
        self._canvas = PuppetCanvas()
        self._canvas.picked.connect(self._pick)
        self._canvas.grabbed.connect(self._begin_drag)
        self._canvas.dragged.connect(self._drag)
        self._point = Dropdown("Chosen point")
        self._point.currentIndexChanged.connect(lambda _place: self._pick_named())
        self._pose = Dropdown("Pose")
        self._pose.currentIndexChanged.connect(lambda _place: self._change_pose())
        self._slider = Slider(0, 0)
        self._slider.setAccessibleName("Bend this part")
        self._slider.set_value_words(lambda degrees: f"{degrees}°")
        self._slider.valueChanged.connect(self._try_bend)
        self._undo = button("Undo", self._undo_last, Look.TEXT, Drawing.UNDO)
        self._reset = button("Reset", self._reset_all, Look.TEXT)
        done = button("Done", self.leave, Look.TONAL)
        done.setToolTip("Back to the characters")
        self._save = button("Save", self.save, Look.FILLED)
        QShortcut(QKeySequence.StandardKey.Undo, self, self._undo_last)
        top = row(gap=8)
        top.addWidget(self._title, 1)
        for each in (self._undo, self._reset, done, self._save):
            top.addWidget(each)
        middle = row(gap=16)
        middle.addWidget(self._canvas, 1)
        middle.addWidget(self._panel())
        layout = column(gap=16)
        layout.addLayout(top)
        layout.addLayout(middle, 1)
        self.setLayout(layout)
        self._snackbar = Snackbar(self._canvas)

    def open_puppet(self, folder: Path, title: str) -> None:
        """Raises AppError when the puppet cannot be shown."""
        joints = PuppetJoints(folder, self._output)
        try:
            drawing = PuppetDrawing(folder, joints.rig)
        except Exception as error:  # a missing picture, a damaged one, or no graphics card
            raise AppError(
                f"The puppet could not be drawn: {error}", "Check its pictures and the Health Check"
            ) from error
        self.close_puppet()
        self._joints, self._drawing = joints, drawing
        self._was_saved = False
        self._title.set_words(f"Joints of {title}")
        self._error.hide()
        with QSignalBlocker(self._point):
            self._point.clear()
            for joint, name in joints.names.items():
                self._point.addItem(name, joint)
        with QSignalBlocker(self._pose):
            self._pose.clear()
            for pose in joints.rig.poses:
                self._pose.addItem("Calm" if pose == CALM else pose.capitalize(), pose)
            self._pose.setCurrentIndex(self._pose.findData(CALM))
        self._bend = {}
        self._pick(joints.rig.roles["head"])

    def close_puppet(self) -> None:
        """Give the graphics memory back."""
        if self._drawing:
            self._drawing.release()
            self._drawing = None

    def save(self) -> bool:
        try:
            self._joints.save()
        except AppError as error:
            self._error.show_words(error_words(error), Tone.BAD)
            self._error.show()
            return False
        self._was_saved = True
        self._error.hide()
        self._snackbar.say("Saved. The joints as they were before are kept in “backups”.")
        self._refresh()
        return True

    def leave(self) -> None:
        if self._joints.is_changed:
            answer = ask_before_leaving(self)
            if answer is Leaving.STAY or (answer is Leaving.SAVE and not self.save()):
                return
        self.close_puppet()
        self.left.emit(self._was_saved)

    def _movements(self) -> dict[str, float]:
        pose = self._joints.rig.poses[self._pose.currentData()]
        return {**pose.params, **self._bend}

    def _refresh(self) -> None:
        joints, drawing = self._joints, self._drawing
        movements = self._movements()
        names = joints.names
        shown = {
            name: Joint(names[name], drawing.to_picture(place), joints.rig.nodes[name].parent)
            for name, place in joints.places(movements).items()
        }
        picture = drawing.draw(joints.rig, self._pose.currentData(), movements)
        self._canvas.show_puppet(picture, shown, self._chosen)
        self._undo.setEnabled(joints.can_undo)
        self._save.setEnabled(joints.is_changed)

    def _pick(self, joint: str) -> None:
        self._chosen = joint
        with QSignalBlocker(self._point):
            self._point.setCurrentIndex(self._point.findData(joint))
        self._show_bend()
        self._refresh()

    def _pick_named(self) -> None:
        self._pick(self._point.currentData())

    def _turning(self) -> str:
        """The movement that turns the chosen joint, or nothing."""
        movements = self._joints.rig.parameters.items()
        return next(
            (name for name, m in movements if (m.node, m.type) == (self._chosen, "rotate")), ""
        )

    def _show_bend(self) -> None:
        name = self._turning()
        with QSignalBlocker(self._slider):
            self._slider.setEnabled(bool(name))
            if name:
                movement = self._joints.rig.parameters[name]
                self._slider.setRange(*(round(end) for end in movement.range))
                self._slider.setValue(round(self._movements().get(name, movement.default)))

    def _try_bend(self, degrees: int) -> None:
        self._bend[self._turning()] = degrees
        self._refresh()

    def _change_pose(self) -> None:
        self._bend = {}
        self._show_bend()
        self._refresh()

    def _begin_drag(self) -> None:
        self._joints.remember()

    def _drag(self, joint: str, x: float, y: float) -> None:
        self._error.hide()
        self._joints.move(joint, self._drawing.to_canvas((x, y)), self._movements())
        self._refresh()

    def _undo_last(self) -> None:
        self._joints.undo()
        self._refresh()

    def _reset_all(self) -> None:
        self._joints.reset()
        self._refresh()

    def _panel(self) -> Card:
        parts = column(
            self._error,
            text(HELP, "muted", wrap=True),
            self._point,
            text(TRYING, "muted", wrap=True),
            self._pose,
            text("Bend this part", "section"),
            self._slider,
            text("Bending is only for looking. It is not saved.", "faint", wrap=True),
            None,
            gap=12,
        )
        panel = Card(column(ScrollArea(parts)))
        panel.setFixedWidth(PANEL_WIDTH)
        return panel
