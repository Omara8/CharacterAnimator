"""Write what the character says, and add moods and moves from a list."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.videos import VideoLibrary
from characteranimator.performance.tags import (
    Tag,
    UnknownTag,
    direction_tags,
    unknown_tags,
    usable_tags,
)
from characteranimator.script import spoken_words
from characteranimator.transcribing.heard_text import HeardText
from characteranimator.window.folding import Notice
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.fields import TextArea
from characteranimator.window.script_marks import TagColours, UnsureMarks
from characteranimator.window.tag_list import TagList
from characteranimator.window.tag_picker import pick_tag
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, error_words, row, text

SAVE_AFTER_MS = 700
MOST_NAMED = 8  # unsure words named above the text; every one is underlined in it
WIDEST = 840  # a longer line is hard to read
TAG_HELP = "Tags in [brackets] set a mood or a move and are never spoken."


class ScriptTab(QWidget):
    """Saves by itself, shortly after the typing stops."""

    changed = Signal()  # after each save

    def __init__(self, videos: VideoLibrary, extra_tags: Callable[[str], Sequence[Tag]]):
        """`extra_tags` gives a video its cameras, and the animations of its character."""
        super().__init__()
        self._videos, self._find_extra_tags = videos, extra_tags
        self._extra_tags: Sequence[Tag] = ()
        self._video = ""
        self._loaded = Words("", None, False)
        self._kept = ""  # what the editor held when it was last filled or saved
        self._source = text("", "muted", wrap=True)
        self._back = button(
            "Use the heard words again", self._use_heard_words, Look.TEXT, Drawing.UNDO
        )
        self._editor = TextArea()
        self._editor.setAccessibleName("Script")
        self._colours = self._new_colours()
        self._marks = UnsureMarks(self._editor)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(SAVE_AFTER_MS)
        self._timer.timeout.connect(self.save)
        self._editor.textChanged.connect(self._changed)
        self._note = Notice(Tone.WARNING, gap=12)
        self._check = Notice(Tone.WARNING, gap=12)
        self._count = text(self._count_words(""), "faint")
        top = row(gap=12)
        top.addWidget(self._source, 1)
        top.addWidget(self._back)
        layout = column(gap=0)
        layout.addLayout(top)
        layout.addWidget(self._check)
        layout.addSpacing(12)
        layout.addWidget(self._editor, 1)
        layout.addWidget(self._note)
        layout.addSpacing(8)
        layout.addWidget(self._count)
        writing = QWidget()
        writing.setMaximumWidth(WIDEST)
        writing.setLayout(layout)
        both = row(gap=16)
        both.addWidget(writing, 1)
        self._tags = TagList(self._insert)
        both.addWidget(self._beside(self._tags))
        both.addStretch(0)
        self.setLayout(both)

    def _new_colours(self) -> TagColours:
        return TagColours(self._editor.document())

    def _beside(self, tags: TagList) -> QWidget:
        """What stands at the right of the script."""
        return tags

    def show_tag_list(self, is_shown: bool) -> None:
        self._tags.setVisible(is_shown)

    def ask_tag(self) -> None:
        """Offers the same tags as the list, in front of the app."""
        usual = [*direction_tags(), *usable_tags()]
        if tag := pick_tag(self, "Moods and moves", usual, self._extra_tags):
            self._insert(tag.name)

    def take_from(self, videos: VideoLibrary) -> None:
        """Another place the scripts are in, such as the layers of a video."""
        self.save()
        self._videos, self._video = videos, ""

    def open_video(self, video: str) -> None:
        self._video = video
        self._offer_extra_tags()
        self._show(self._read())

    def showEvent(self, event: QShowEvent) -> None:
        """The recording, the character and the cameras can change while another tab is open."""
        super().showEvent(event)
        if self._video:
            self._offer_extra_tags()
        self.refresh()

    def _offer_extra_tags(self) -> None:
        tags = self._find_extra_tags(self._video)
        if tags != self._extra_tags:
            self._extra_tags = tags
            self._tags.offer_more(tags)
            self._colours.know_more(tags)
            self._show_unknown()

    def refresh(self) -> None:
        if not self._video or self._is_unsaved:
            return
        words = self._read()
        if words != self._loaded:
            self._show(words)

    def save(self) -> None:
        """Safe to call at any time: it writes only what was typed since the last time."""
        self._timer.stop()
        if not self._is_unsaved:
            return
        typed = self._editor.toPlainText()
        heard = self._loaded.heard
        is_as_heard = heard is not None and typed.strip() == heard.text.strip()
        try:
            self._videos.save_script(self._video, "" if is_as_heard else typed)
        except AppError as error:
            self._note.say(error_words(error), Tone.BAD)
            self._timer.start()  # try again until it works, so nothing typed is lost
            return
        self._loaded, self._kept = self._read(), typed
        self._show_source()
        self.changed.emit()

    @property
    def _is_unsaved(self) -> bool:
        return self._editor.toPlainText() != self._kept

    def _read(self) -> "Words":
        return Words(
            self._videos.script(self._video),
            self._videos.heard(self._video),
            self._videos.recording(self._video) is not None,
        )

    def _show(self, words: "Words") -> None:
        self._loaded = words
        shows_heard = words.heard is not None and not words.script
        self._editor.setPlainText(words.heard.text if shows_heard else words.script)
        self._kept = self._editor.toPlainText()
        self._marks.show_words(words.heard.unsure if shows_heard else [])
        self._timer.stop()
        self._show_source()
        self._show_unsure()

    def _show_source(self) -> None:
        words = self._loaded
        self._source.setText(words.source)
        self._back.setVisible(bool(words.script) and words.heard is not None)
        self._editor.setPlaceholderText(words.placeholder)

    def _show_unsure(self) -> None:
        unsure = self._marks.words
        if unsure:
            more = f" and {len(unsure) - MOST_NAMED} more" if len(unsure) > MOST_NAMED else ""
            named = ", ".join(unsure[:MOST_NAMED])
            self._check.say(f"Check these words: {named}{more}", Tone.WARNING)
        else:
            self._check.leave()

    def _changed(self) -> None:
        self._timer.start()
        self._marks.drop_corrected()
        self._show_unsure()
        self._count.setText(self._count_words(self._editor.toPlainText()))
        self._show_unknown()

    def _show_unknown(self) -> None:
        if problem := self._problem_in(self._editor.toPlainText()):
            self._note.say(problem, Tone.WARNING)
        else:
            self._note.leave()

    def _problem_in(self, script: str) -> str:
        """The first thing that does not work as it is written; empty when all is well."""
        unknown = self._unknown_tags(script)
        if not unknown:
            return ""
        first = unknown[0]
        return f"Line {first.line}: [{first.name}] is not in the list, so it does nothing."

    def _unknown_tags(self, script: str) -> list[UnknownTag]:
        return unknown_tags(script, more=self._extra_tags)

    def _use_heard_words(self) -> None:
        """The script is kept in the video's `.trash`."""
        self.save()
        try:
            self._videos.remove_script(self._video)
        except AppError as error:
            self._note.say(error_words(error), Tone.BAD)
            return
        self._show(self._read())

    def _insert(self, tag: str) -> None:
        self._insert_words(f"[{tag}] ")

    def _insert_words(self, words: str) -> None:
        self._editor.insertPlainText(words)
        self._editor.setFocus()

    def _count_words(self, script: str) -> str:
        """How many words are spoken: tags are not."""
        count = len(spoken_words(script))
        return "1 word" if count == 1 else f"{count} words"


@dataclass(frozen=True)
class Words:
    """What a video's words are, and where they come from."""

    script: str
    heard: HeardText | None
    has_recording: bool

    @property
    def source(self) -> str:
        if not self.has_recording:
            return f"This is your script. {TAG_HELP}"
        if self.script:
            return f"This is your script. Your recording is still the voice. {TAG_HELP}"
        if self.heard:
            return (
                "These words were heard in your recording. Correct any that are wrong: "
                "the recording itself never changes."
            )
        return "Your recording is the voice. Its words appear here after you make the video once."

    @property
    def placeholder(self) -> str:
        if self.has_recording:
            return "You can leave this empty, or write what is said in the recording…"
        return "Write what the character says…"
