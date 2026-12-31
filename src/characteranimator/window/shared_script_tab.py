"""One script for all layers of a video, with a name before each line."""

from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QStackedWidget, QWidget

from characteranimator.app.layered_summary import expected_seconds
from characteranimator.app.shared_script import (
    LEADING_TAGS,
    Line,
    is_cue,
    read_lines,
    rename_speaker,
)
from characteranimator.app.videos import VideoLibrary
from characteranimator.performance.tags import UnknownTag
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.names_card import NamesCard
from characteranimator.window.open_layers import OpenLayers
from characteranimator.window.script_marks import ConversationColours
from characteranimator.window.script_tab import ScriptTab
from characteranimator.window.tag_list import WIDTH, TagList
from characteranimator.window.widgets import column

ABOUT = "Write a name before each line, like “Name: Hello!”. Everybody gets their own layer."
NAMES, TAGS = "names", "tags"
COLONS = ":："


class SharedScriptTab(ScriptTab):
    def __init__(self, videos: VideoLibrary, layers: OpenLayers):
        self._layers = layers
        self._names: dict[str, str] = {}  # of the speakers, by their layer
        super().__init__(videos, lambda _video: layers.all_extra_tags())
        self._count.hide()  # the line below all steps says how long the script is

    def _new_colours(self) -> ConversationColours:
        return ConversationColours(self._editor.document())

    def _beside(self, tags: TagList) -> QWidget:
        self._names_card = NamesCard()
        self._names_card.line_wanted.connect(self._start_line)
        self._names_card.cue_wanted.connect(lambda cue: self._insert_words(f"{cue} "))
        self._names_card.lines_moved.connect(self._move_lines)
        pages = {NAMES: ScrollArea(self._names_card), TAGS: tags}
        shown = QStackedWidget()
        for page in pages.values():
            shown.addWidget(page)
        parts = Segmented({NAMES: "Timing", TAGS: "Moods and moves"})
        parts.choose(NAMES)
        parts.picked.connect(parts.choose)
        parts.picked.connect(lambda part: shown.setCurrentWidget(pages[part]))
        both = column(parts, gap=12)
        both.addWidget(shown, 1)
        result = QWidget()
        result.setFixedWidth(WIDTH)
        result.setLayout(both)
        return result

    def _offer_extra_tags(self) -> None:
        """The layers can change just like their characters."""
        self._names = self._layers.videos.speaker_names(self._layers.video)
        names = list(self._names.values())
        self._names_card.offer(names)
        self._colours.know_speakers(names)
        super()._offer_extra_tags()
        self._show_unknown()

    def _show_source(self) -> None:
        self._source.setText(ABOUT)
        self._back.hide()
        names = [*self._names.values(), "Ada", "Ben"][:2]
        example = f"{names[0]}: You made it!\n{names[1]}: The bus broke down…"
        self._editor.setPlaceholderText(example)

    def _problem_in(self, script: str) -> str:
        lines = read_lines(script, self._names)
        self._names_card.show_nobody(unknown_speaker(script, lines))
        wrong = next((line for line in lines if line.problem), None)
        if wrong:
            return f"Line {wrong.number}: {wrong.problem}"
        return super()._problem_in(script)

    def _unknown_tags(self, script: str) -> list[UnknownTag]:
        return [tag for tag in super()._unknown_tags(script) if not is_cue(tag.name)]

    def _start_line(self, name: str) -> None:
        """Below the line the cursor is in, or in it while it is empty."""
        cursor = self._editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        self._editor.setTextCursor(cursor)
        above = "\n" if cursor.block().text().strip() else ""
        self._insert_words(f"{above}{name}: ")

    def _move_lines(self, name: str, new_name: str) -> None:
        """One step for the undo of the editor."""
        script = rename_speaker(self._editor.toPlainText(), name, new_name)
        cursor = QTextCursor(self._editor.document())
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(script)


def spoken_length(lines: list[Line]) -> str:
    """How many lines a script has, and about how long they take."""
    count = len({line.number for line in lines})
    if not count:
        return "No lines yet"
    seconds = max(1, round(expected_seconds("\n".join(line.text for line in lines))))
    return f"{'1 line' if count == 1 else f'{count} lines'}, about {seconds} seconds"


def unknown_speaker(script: str, lines: list[Line]) -> str:
    """The first name before a line that no layer has. Empty when there is none."""
    written = script.splitlines()
    for line in lines:
        if line.layer or line.number > len(written):
            continue
        words = LEADING_TAGS.sub("", written[line.number - 1], count=1)
        colon = min((words.find(each) for each in COLONS if each in words), default=0)
        if name := words[:colon].strip():
            return name
    return ""
