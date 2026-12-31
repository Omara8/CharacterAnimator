"""A video with several characters: its layers, scripts, needs and how it is made."""

import os
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication, QScrollArea, QWidget

from characteranimator.ai_folder import AiFolder
from characteranimator.app.characters import CharacterKind, CharacterLibrary
from characteranimator.app.job_events import (
    Job,
    JobFailed,
    JobRequest,
    JobStarted,
    LayerFinished,
    LayerStarted,
    StageProgress,
)
from characteranimator.app.layered_videos import LayeredVideos
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.stage_status import StageState, StageStatus
from characteranimator.app.videos import VideoLibrary
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.window import videos_page
from characteranimator.window.job_bar import JobEvents
from characteranimator.window.layered_building import build_layered_page
from characteranimator.window.layered_page import LAYERS, MAKE, SCRIPT
from characteranimator.window.look_list import OWN_LOOK
from characteranimator.window.material import dialogs
from characteranimator.window.models_work import ModelWork
from characteranimator.window.new_video import SEVERAL, NewVideo, NewVideoDialog
from characteranimator.window.shared_script_tab import unknown_speaker
from characteranimator.window.step_frame import LOOK, PREVIEW
from characteranimator.window.videos_page import VideosPage
from fake_downloads import FakeDownloads
from reachable import settle

LONG_NAME = "Bartholomew Maximilian of the Seven Northern Mountains"


class Now:
    """Does background work at once."""

    def run(self, work, then, _failed):
        then(work())


class FakeJobs:
    current, waiting = None, ()

    def __init__(self):
        self.asked, self.busy = [], set()

    def submit(self, request):
        self.asked.append(request)
        job = Job(len(self.asked), request)
        self.waiting = (job,)
        return job

    def is_busy_with(self, video):
        return video in self.busy


class FakeSound(QObject):
    ended = Signal(str)

    def play(self, *_what):
        pass

    def stop(self):
        pass


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def world(tmp_path):
    settings = SettingsStore(tmp_path / "config.yaml")
    characters = CharacterLibrary(tmp_path / "puppets", {CharacterKind.MODEL: lambda _: []})
    glb = tmp_path / "any.glb"
    glb.write_bytes(b"glTF")
    ids = [characters.add_model(glb, name).id for name in ("Ada", "Ben", LONG_NAME)]

    def read_status(folder):
        return layered.stages(folder) if layered.is_layered(folder.name) else []

    videos = VideoLibrary(tmp_path / "videos", read_status)
    not_made = [StageStatus("voice", StageState.WAITING)]
    layered = LayeredVideos(videos, lambda _: not_made, lambda id: characters.get(id).name)
    layered.create("clip", ids[:2])
    jobs, events = FakeJobs(), JobEvents()
    page = build_layered_page(
        SimpleNamespace(videos=videos, characters=characters, jobs=jobs, layered=layered),
        settings,
        tmp_path,
        lambda: AiFolder(tmp_path / "ai"),
        events,
        ModelWork(FakeDownloads(is_complete=True), Now()),
        Now(),
        SimpleNamespace(show=lambda *_: None),
        FakeSound(),
    )
    page.open_video("clip")
    page.show_tab(page._named[LAYERS])
    return SimpleNamespace(
        page=page,
        who=page._named[LAYERS],
        script=page._named[SCRIPT],
        make=page._named[MAKE],
        videos=videos,
        layered=layered,
        ids=ids,
        jobs=jobs,
        events=events,
        voices=VoiceLibrary(tmp_path),
        folder=tmp_path,
    )


@pytest.fixture
def sound(tmp_path):
    file = tmp_path / "said.wav"
    soundfile.write(file, np.zeros(16000), 16000)
    return file


def write_for_all(world, words):
    world.page.show_tab(world.script)
    world.script._shared._editor.setPlainText(words)
    world.page._save()


# --- layers ---------------------------------------------------------------------------------


def test_a_new_layer_gets_somebody_who_is_not_in_the_video_yet(world):
    world.who.add.click()
    assert list(world.layered.speaker_names("clip").values()) == ["Ada", "Ben", LONG_NAME]
    assert len(world.who.cards) == 3


def test_another_character_takes_over_the_lines(world):
    write_for_all(world, "Ada: Hello.\nBen: Hi.")
    world.page.show_tab(world.who)
    world.who.cards["Ada"].character_picked.emit(world.ids[2])
    assert world.videos.script("clip") == f"{LONG_NAME}: Hello.\nBen: Hi."


def test_a_removed_layer_leaves_its_lines_and_can_come_back(world, monkeypatch):
    write_for_all(world, "Ada: Hello.\nBen: Hi.")
    world.page.show_tab(world.who)
    asked = []
    monkeypatch.setattr(dialogs, "ask", lambda *words, **_: asked.append(words) or True)
    world.who.cards["Ada"].remove_wanted.emit()
    assert asked and list(world.who.cards) == ["Ben"]
    assert world.videos.script("clip") == "Ada: Hello.\nBen: Hi."
    assert "no layer called 'Ada'" in world.page._needs.of_video()[0].words
    world.who._snackbar._button.click()
    assert world.layered.layers("clip").names() == ["Ada", "Ben"]


def test_a_finished_recording_can_be_chosen_and_a_voice_takes_its_place(world, sound):
    world.who.cards["Ada"].voice.recording_picked.emit(sound)
    assert world.layered.own_recording("clip", "Ada")
    assert world.layered.own_recording("clip", "Ben") is None
    voice = world.voices.add(sound, "Deep")
    world.who.cards["Ada"].voice.picked.emit(voice.id)
    assert world.layered.own_recording("clip", "Ada") is None
    assert world.page._layers.choices.settings("Ada").voice.sample == str(voice.file)


def test_a_look_from_the_list_is_kept_for_that_layer_only(world):
    card = world.who.cards["Ada"]
    card._looks.picked.emit("full left")
    choices = world.page._layers.choices
    assert choices.settings("Ada").performance.camera_angle == 35
    assert choices.settings("Ben").performance.camera_angle == 0
    choices.change("Ada", "performance.camera_angle", 12)
    world.who.open_video("clip")
    assert world.who.cards["Ada"]._looks.currentText() == OWN_LOOK


def test_layers_stay_as_they_are_while_the_video_is_made(world):
    job = Job(1, JobRequest("clip"))
    world.jobs.busy.add("clip")
    world.events.happened.emit(JobStarted(job))
    assert not world.who.add.isEnabled()
    world.jobs.busy.clear()
    world.events.happened.emit(JobFailed(job, "It broke"))
    assert world.who.add.isEnabled()


def test_without_layers_every_step_says_so(world):
    world.layered.create("empty")
    world.page.open_video("empty")
    assert world.page._step == LAYERS
    for name in (SCRIPT, LOOK, PREVIEW, MAKE):
        world.page.show_tab(world.page._named[name])
    assert not world.make._make.isEnabled()


# --- scripts --------------------------------------------------------------------------------


def test_cues_are_no_unknown_tags_and_a_missing_name_can_be_replaced(world):
    write_for_all(world, "Ada: Hello.\nBen: [waits for Ada] [happy] Hi.")
    shared = world.script._shared
    assert not shared._note._is_open
    assert world.page._hint.text().startswith("2 lines")
    shared._editor.setPlainText("Casey: Hello.\nBen: [waits for Casey] Hi.")
    assert "Casey" in shared._names_card._problem.words
    shared._names_card.lines_moved.emit("Casey", "Ada")
    assert shared._editor.toPlainText() == "Ada: Hello.\nBen: [waits for Ada] Hi."


def test_the_unknown_name_is_found_after_tags():
    line = SimpleNamespace(layer="", number=1)
    assert unknown_speaker("[happy] Casey: Hello.", [line]) == "Casey"
    assert unknown_speaker("Hello.", [line]) == ""


def test_each_way_of_writing_keeps_its_words(world):
    write_for_all(world, "Ada: Hello.")
    world.script._ways.picked.emit("apart")
    apart = world.script._apart
    apart.choose("Ben")
    apart._script._editor.setPlainText("Only mine.")
    apart.choose("Ada")
    assert world.layered.layers("clip").script("Ben") == "Only mine."
    assert apart._script._editor.toPlainText() == ""
    assert apart._list.lines["Ada"].note == "Nothing written yet"
    world.script._ways.picked.emit("together")
    assert world.script._shared._editor.toPlainText() == "Ada: Hello."
    world.script._ways.picked.emit("apart")
    assert world.layered.layers("clip").script("Ben") == "Only mine."


def test_a_recording_that_is_put_away_is_told_until_it_is_back(world, sound):
    write_for_all(world, "Ada: Hello.")
    world.script._ways.picked.emit("apart")
    world.layered.layers("clip").set_recording("Ben", sound)
    world.script._ways.picked.emit("together")
    assert "the recording of Ben" in world.script._waiting.words
    world.page.show_tab(world.who)
    assert not world.who._waiting.isHidden()
    world.page.show_tab(world.script)
    world.script._ways.picked.emit("apart")
    assert world.script._waiting.isHidden()
    world.page.show_tab(world.who)
    assert world.who._waiting.isHidden()


# --- making ---------------------------------------------------------------------------------


def test_one_failed_layer_does_not_hide_the_finished_ones(world):
    make = world.make
    world.page.show_tab(make)
    make._make_all()
    job = Job(1, JobRequest("clip"))
    for event in (
        JobStarted(job),
        LayerStarted(job, "Ada", 1, 2),
        LayerFinished(job, "Ada", "It broke", "Try again"),
        LayerStarted(job, "Ben", 2, 2),
        StageProgress(job, "overlay", 0.5),
    ):
        world.events.happened.emit(event)
    assert make._title.text() == "Making layer 2 of 2"
    assert make.cards["Ada"].chip.words == "Failed"
    assert make.cards["Ada"].words == "It broke. Try again."
    assert make.cards["Ben"].chip.words.endswith("%")
    world.events.happened.emit(LayerFinished(job, "Ben"))
    world.jobs.waiting = ()
    world.events.happened.emit(JobFailed(job, "1 of 2 layers could not be made: Ada"))
    assert make.cards["Ada"].chip.words == "Failed"
    assert make.cards["Ben"].chip.words != "Failed"


def test_waiting_layers_say_who_comes_first(world):
    make = world.make
    world.page.show_tab(make)
    make._make_all()
    assert make.cards["Ben"].words == "Starts when Ada is finished"


def test_the_sound_can_be_put_inside_all_files(world):
    make = world.make
    world.page.show_tab(make)
    make._sound.click()
    assert world.layered.sound_inside("clip") is True
    world.page._layers.choices.change("Ada", "sound.inside", False)
    make.open_video("clip")
    assert "some layers" in make._sound_note.text()


# --- the list of videos ---------------------------------------------------------------------


def test_a_new_video_can_have_several_characters(world, monkeypatch):
    stills = SimpleNamespace(of=lambda _video: None)
    page = VideosPage(world.videos, world.layered, world.jobs, Now(), stills)
    opened = []
    page.opened.connect(opened.append)
    answers = [NewVideo("one", has_layers=False), NewVideo("many", has_layers=True)]
    monkeypatch.setattr(videos_page, "ask_new_video", lambda _parent: answers.pop())
    page._create()
    page._create()
    assert opened == ["many", "one"]
    assert [world.layered.is_layered(name) for name in opened] == [True, False]
    page.refresh()
    assert page._list.lines["clip"]._note.words == "0 of 2 layers are ready"
    page.job_happened(LayerStarted(Job(1, JobRequest("clip")), "Ben", 2, 2))
    assert page._list.lines["clip"]._status.words == "Making 2 of 2"


def test_the_question_for_a_new_video():
    dialog = NewVideoDialog(None)
    assert not dialog._create.isEnabled()
    dialog._field.set_text(" clip ")
    assert dialog.wanted == NewVideo("clip", has_layers=False)
    dialog._kinds.picked.emit(SEVERAL)
    assert dialog.wanted.has_layers


def test_the_question_about_a_new_video_does_not_scroll_without_need():
    QApplication.instance() or QApplication([])
    behind = QWidget()
    behind.resize(1440, 900)
    behind.show()
    dialog = NewVideoDialog(behind)
    dialog.open()
    settle()
    room = dialog.findChild(QScrollArea)
    assert room.verticalScrollBar().maximum() == 0
    dialog.reject()
    behind.close()
