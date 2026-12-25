"""The Live screen: starts, stops and steers the live service, which goes on without this window."""

from collections.abc import Callable

from PySide6.QtGui import QHideEvent, QShowEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.camera_library import CameraLibrary
from characteranimator.app.characters import Character, CharacterLibrary
from characteranimator.app.settings_store import SettingsStore
from characteranimator.character_kind import CharacterKind
from characteranimator.config import LiveViewSettings
from characteranimator.downloads.items import ItemStatus
from characteranimator.service.client import LiveClient, LiveState
from characteranimator.service.together import Together
from characteranimator.window.add_here import AddHere
from characteranimator.window.background import Background
from characteranimator.window.folding import Notice
from characteranimator.window.get_here import GetHere, needed_for_videos
from characteranimator.window.live_camera import LiveCamera
from characteranimator.window.live_help import OutsideHelp, StreamHelp, stream_card
from characteranimator.window.live_looks import LiveLooks
from characteranimator.window.live_moves import LiveMoves
from characteranimator.window.live_preview import LivePreview
from characteranimator.window.live_remote import LiveNews, LiveRemote
from characteranimator.window.live_state_card import LiveStateCard
from characteranimator.window.live_voice import LiveVoice
from characteranimator.window.live_wishes import LiveWishes
from characteranimator.window.material.card import Card
from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.material.tabs import Tabs
from characteranimator.window.models_work import ModelWork
from characteranimator.window.settings_parts import SettingsSaver, card
from characteranimator.window.theme import Tone
from characteranimator.window.view_choices import ViewChoices
from characteranimator.window.widgets import column, row

TABS = ["Control", "Streamlabs and OBS", "Start from outside"]


class LivePage(QWidget):
    def __init__(
        self,
        settings: SettingsStore,
        characters: CharacterLibrary,
        remote: LiveRemote,
        background: Background,
        work: ModelWork,
        together: Together,
        camera: LiveCamera,
        preview: LivePreview,
    ):
        super().__init__()
        self._add = AddHere(characters, background, puppets=False)
        self._add.added.connect(self._use_new)
        self._hearing = GetHere(
            work,
            needed_for_speech,
            "Let it act out your words",
            "With this it waves when you say hello, for example. Without it, it still talks along.",
        )
        self._stream = stream_card(together)
        self._settings, self._characters, self._remote = settings, characters, remote
        self._top = LiveStateCard()
        self._looks = LiveLooks()
        self._voice = LiveVoice(settings)
        self._camera, self._preview = camera, preview
        self._view = ViewChoices(CameraLibrary(settings), is_live=True)
        self._view_problem = Notice(Tone.BAD)
        self._saver = SettingsSaver(settings)
        self._saver.refused.connect(self._show_refusal)
        self._shows_service: bool | None = None  # whose choices are shown; None: nobody's yet
        self._keeps_angle = False  # the next news has an angle that was asked for here
        self._wishes = LiveWishes()
        self._moves = LiveMoves()
        self._pages = PageStack()
        for page in (self._control(), StreamHelp(together), OutsideHelp()):
            self._pages.addWidget(page)
        tabs = Tabs(TABS)
        tabs.picked.connect(lambda index: self._pages.show_page(self._pages.widget(index)))
        layout = column(self._top, tabs, self._pages, gap=12)
        layout.setStretch(2, 1)
        layout.setContentsMargins(24, 8, 24, 16)
        self.setLayout(layout)
        self._is_running = False
        self._news = LiveNews(None)
        self._on_stage: str | None = None
        self._let_steer(False)
        self._connect()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not event.spontaneous():
            self._offer_characters()
        self._remote.watch()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._remote.rest()

    def _control(self) -> QWidget:
        """Setting it up while it is off, and steering it while it runs."""
        self._who = Card(column(self._looks))
        self._nobody = card("Who goes live?", "", self._add)
        self._steering = Card(column(self._wishes))
        cards = column(
            self._nobody,
            self._who,
            card("Body and camera", "", self._view, self._view_problem),
            Card(column(self._voice)),
            self._hearing,
            self._steering,
            self._camera,
            self._stream,
            None,
            gap=12,
        )
        result = QWidget()
        beside = column(self._preview, self._moves, gap=8)
        beside.setStretch(1, 1)
        layout = row(ScrollArea(cards), gap=8)
        layout.addLayout(beside)
        layout.setStretch(0, 1)
        result.setLayout(layout)
        return result

    def _connect(self) -> None:
        ask = self._remote.ask
        self._remote.changed.connect(self._show_news)
        self._top.start_wanted.connect(self._start)
        self._top.stop_wanted.connect(lambda: ask(lambda live: live.quit()))
        self._top.show_wanted.connect(lambda: ask(lambda live: live.show(True)))
        self._looks.character_wanted.connect(
            lambda who: self._ask_if_running(lambda live: live.use_character(who))
        )
        self._looks.ground_wanted.connect(
            lambda name: self._ask_if_running(lambda live: live.set_ground(name))
        )
        self._view.changed.connect(self._change_view)
        self._camera.match_wanted.connect(self._match_camera)
        self._voice.wanted.connect(lambda to, name: ask(lambda live: live.listen(to, name)))
        self._camera.watch_wanted.connect(
            lambda to, name: self._ask_if_running(lambda live: live.watch(to, name))
        )
        self._camera.follow_wanted.connect(
            lambda mirror, strength: self._ask_if_running(
                lambda live: live.follow_face(mirror, strength)
            )
        )
        self._camera.straight_wanted.connect(lambda: ask(lambda live: live.look_straight()))
        self._wishes.mood_wanted.connect(lambda mood: ask(lambda live: live.set_mood(mood)))
        for part in (self._wishes, self._moves):
            part.move_wanted.connect(lambda move: ask(lambda live: live.play(move)))

    def _offer_characters(self) -> None:
        people = [one for one in self._characters.all() if one.kind is CharacterKind.MODEL]
        self._looks.offer(people, self._settings.effective().puppet)
        self._nobody.setVisible(not people)
        self._who.setVisible(bool(people))

    def _use_new(self, character: Character) -> None:
        """The first one also becomes the character of new videos."""
        if not self._settings.effective().puppet:
            self._settings.change("puppet", character.id)
        self._offer_characters()
        self._top.show_news(self._news, self._looks.character is not None)

    def _start(self) -> None:
        who, ground = self._looks.character, self._looks.ground
        self._looks.setEnabled(False)
        self._remote.ask(lambda live: _start_as(live, who, ground))

    def _change_view(self, changes: dict[str, object]) -> None:
        """Shown at once, and saved when nothing moves any more."""
        if not self._view.is_moving:
            for name, value in changes.items():
                self._saver.change(f"live_view.{name}", value)
        self._ask_if_running(lambda live: live.change_view(**changes))

    def _match_camera(self) -> None:
        self._keeps_angle = True
        self._remote.ask(lambda live: live.match_camera())

    def _show_view(self, state: LiveState | None) -> None:
        """What the service uses, or while it does not run what it will start with."""
        if self._view.is_moving:
            return
        if state is None or not state.view:
            if self._shows_service is not False:
                self._view.show_view(self._settings.effective().live_view)
                self._shows_service = False
            return
        self._shows_service = True
        view = LiveViewSettings.model_validate(state.view)
        if self._keeps_angle:
            self._keeps_angle = False
            self._saver.change("live_view.camera_angle", view.camera_angle)
        self._view.show_view(view)

    def _show_refusal(self, words: str) -> None:
        if words:
            self._view_problem.say(words, Tone.BAD)
        else:
            self._view_problem.leave()

    def _ask_if_running(self, wish: Callable[[LiveClient], object]) -> None:
        """While nothing runs, a choice only counts from the next start."""
        if self._is_running:
            self._remote.ask(wish)

    def _show_news(self, news: LiveNews) -> None:
        self._news, state = news, news.state
        self._is_running = state is not None
        for part in (self._steering, self._preview, self._moves):
            part.setVisible(self._is_running)
        self._stream.setVisible(not self._is_running)
        self._offer_own_moves(state.character if state else None)
        self._looks.setEnabled(True)
        if state:
            self._looks.show_state(state)
            self._wishes.show_mood(state.mood)
        self._top.show_news(news, self._looks.character is not None)
        self._voice.show_state(state)
        self._camera.show_state(state)
        self._show_view(state)
        self._preview.show_state(state)
        self._let_steer(state is not None and state.shown)

    def _offer_own_moves(self, character: str | None) -> None:
        if character != self._on_stage:
            self._on_stage = character
            self._moves.offer_own(self._characters.own_moves(character))

    def _let_steer(self, can_steer: bool) -> None:
        for part in (self._wishes, self._moves):
            part.setEnabled(can_steer)


def needed_for_speech(statuses: list[ItemStatus]) -> set[str]:
    return {name for name in needed_for_videos(statuses) if name.startswith("faster-whisper")}


def _start_as(live: LiveClient, who: str, ground: str) -> None:
    live.start(who)
    live.set_ground(ground)  # answered once the character is loaded, so state() knows it
    if live.state().character != who:
        live.use_character(who)
