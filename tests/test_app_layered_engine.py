import pytest
import soundfile

from characteranimator.app import engine as engine_module
from characteranimator.app.errors import AppError
from characteranimator.app.job_events import LayerFinished, LayerStarted, StageFinished
from characteranimator.app.job_hooks import StopRequested
from characteranimator.app.layered_engine import ALL_LAYERS
from characteranimator.app.line_voices import LINES_FOLDER, SPEAKING_STEP
from characteranimator.app.stage_status import StageState
from characteranimator.core.runner import FAILED, RAN, UP_TO_DATE, RunReport, StageOutcome
from several_characters import VIDEO, World, write_tone

CUED = "Ada: Hello there.\nBen: I had to walk\nAda: [cuts Ben off] Wait."


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def outcomes(report):
    return [(outcome.stage, outcome.action) for outcome in report.outcomes]


def frames(world, layer):
    return soundfile.info(world.layer(layer) / "voice.wav").frames


# --- layer by layer ---------------------------------------------------------------------------


def test_layers_are_made_one_after_the_other(world):
    world.start("ada", "ben", script="Ada: [happy] Hi.\nBen: Hello.\nAda: Bye.")
    assert outcomes(world.make()) == [("ada", RAN), ("ben", RAN)]
    assert world.filmed == ["ada", "ben"]
    assert world.spoken == ["[happy] Hi.\n\nBye.", "Hello."]
    told = [event for event in world.events if isinstance(event, LayerStarted | LayerFinished)]
    assert [(type(event), event.layer) for event in told] == [
        (LayerStarted, "ada"),
        (LayerFinished, "ada"),
        (LayerStarted, "ben"),
        (LayerFinished, "ben"),
    ]
    assert (told[2].number, told[2].count) == (2, 2)


def test_what_is_up_to_date_is_not_made_again(world):
    world.start("ada", "ben", script="Ada: Hi.\nBen: Hello.")
    world.make()
    world.videos.save_script(VIDEO, "Ada: Hi.\nBen: Good day.")
    assert outcomes(world.make()) == [("ada", UP_TO_DATE), ("ben", RAN)]


def test_one_layer_that_fails_does_not_stop_the_others(world):
    world.start("ada", "ben", script="Ada: Hi.\nBen: Hello.")
    world.fails = {"ada"}
    report = world.make()
    assert outcomes(report) == [("ada", FAILED), ("ben", RAN), (ALL_LAYERS, FAILED)]
    assert report.outcomes[-1].message == "1 of 2 layers could not be made: Ada. no light"
    assert report.outcomes[-1].fix == "Turn it on"
    finished = next(event for event in world.events if isinstance(event, LayerFinished))
    assert (finished.problem, finished.fix) == ("no light", "Turn it on")
    world.fails = set()
    assert outcomes(world.make()) == [("ada", RAN), ("ben", UP_TO_DATE)]


def test_only_the_wanted_layer_is_made(world):
    world.start("ada", "ben", script="Ada: Hi.\nBen: Hello.")
    assert outcomes(world.make(layer="ben")) == [("ben", RAN)]
    assert world.filmed == ["ben"]


def test_a_preview_of_one_layer(world, monkeypatch):
    drawn = []

    def draw(_steps, context, _hooks):
        drawn.append(context.video_dir.name)
        return RunReport([StageOutcome("preview", RAN)])

    monkeypatch.setattr(engine_module, "steps_before_filming", lambda steps: steps)
    monkeypatch.setattr(engine_module, "draw_preview", draw)
    world.start("ada", "ben", script=CUED)
    world.make(layer="ben", preview=True)
    assert drawn == ["ben"]


def test_a_layer_without_a_line_fails_alone(world):
    world.start("ada", "ben", script="Ada: Hi.")
    report = world.make()
    assert outcomes(report)[:2] == [("ada", RAN), ("ben", FAILED)]
    assert "Ben says nothing" in report.outcomes[1].message


def test_a_video_without_layers_is_refused(world):
    world.start()
    with pytest.raises(AppError, match="no layers"):
        world.make()


def test_a_script_with_a_problem_is_refused_before_anything_is_made(world):
    world.start("ada", script="Ada: Hi.\nRobin: Hello.")
    with pytest.raises(AppError, match="Line 2"):
        world.make()
    assert not world.spoken


def test_a_script_for_each_layer_or_a_recording(world, tmp_path):
    world.start("ada", "ben")
    world.layered.set_writing(VIDEO, "apart")
    layers = world.layered.layers(VIDEO)
    layers.save_script("ada", "Hi.")
    write_tone(tmp_path / "me.wav", 1.0)
    layers.set_recording("ben", tmp_path / "me.wav")
    assert outcomes(world.make()) == [("ada", RAN), ("ben", RAN)]
    assert world.spoken == ["Hi."]


# --- cues -------------------------------------------------------------------------------------


def test_with_cues_all_layers_are_equally_long(world):
    world.start("ada", "ben", script=CUED)
    world.make()
    assert sorted(world.spoken) == ["Hello there.", "I had to walk", "Wait."]
    assert frames(world, "ada") == frames(world, "ben")
    layers = world.layered.layers(VIDEO)
    assert layers.script("ada") == "Hello there.\n\nWait."
    assert layers.script("ben") == "I had to"
    step = next(event for event in world.events if isinstance(event, StageFinished))
    assert step.outcome.stage == SPEAKING_STEP


def test_everybody_is_silent_while_the_other_talks(world):
    world.start("ada", "ben", script="Ada: Hello there.\nBen: [wait 1 s] Good day.")
    world.make()
    ada, rate = soundfile.read(world.layer("ada") / "voice.wav")
    ben, _ = soundfile.read(world.layer("ben") / "voice.wav")
    assert abs(ada[:rate]).max() > 0.1
    assert abs(ben[:rate]).max() == 0
    assert not ((abs(ada) > 0) & (abs(ben) > 0)).any()


def test_an_unchanged_line_is_not_spoken_again(world):
    world.start("ada", "ben", script=CUED)
    world.make()
    world.spoken.clear()
    world.videos.save_script(VIDEO, CUED.replace("Hello there.", "[happy] Hello you."))
    world.make()
    assert world.spoken == ["Hello you."]
    assert len(list((world.videos.folder(VIDEO) / LINES_FOLDER).iterdir())) == 3


def test_nothing_changed_means_nothing_is_made(world):
    world.start("ada", "ben", script=CUED)
    world.make()
    assert outcomes(world.make()) == [("ada", UP_TO_DATE), ("ben", UP_TO_DATE)]
    assert world.awake_times == 1


def test_another_voice_speaks_only_its_own_lines_again(world):
    world.start("ada", "ben", script=CUED)
    world.make()
    world.spoken.clear()
    world.layered.layers(VIDEO).set_overrides("ben", {"voice": {"model": "other"}})
    world.make()
    assert world.spoken == ["I had to walk"]


def test_a_stopped_run_goes_on_where_it_was(world):
    world.start("ada", "ben", script=CUED)
    world.stop_after = 2
    with pytest.raises(StopRequested):
        world.make()
    assert not world.filmed
    world.make()
    assert len(world.spoken) == 3
    assert world.filmed == ["ada", "ben"]


def test_making_one_layer_shows_that_the_others_no_longer_fit(world):
    world.start("ada", "ben", script=CUED)
    world.make()
    world.videos.save_script(VIDEO, CUED.replace("Hello", "Good morning"))
    world.make(layer="ada")
    states = [status.state for status in world.videos.get(VIDEO).stages]
    assert states == [StageState.DONE, StageState.OUT_OF_DATE]


def test_removing_the_cues_goes_back_to_layers_of_their_own_length(world):
    world.start("ada", "ben", script=CUED)
    world.make()
    world.videos.save_script(VIDEO, "Ada: Hello there.\nBen: I had to walk")
    world.make()
    assert not (world.layer("ben") / "recording.wav").exists()
    assert frames(world, "ada") != frames(world, "ben")


def test_a_recording_cannot_be_moved_by_cues(world, tmp_path):
    world.start("ada", "ben", script=CUED)
    write_tone(tmp_path / "me.wav", 1.0)
    world.layered.layers(VIDEO).set_recording("ben", tmp_path / "me.wav")
    with pytest.raises(AppError, match="Ben uses a finished recording"):
        world.make()
    assert world.layered.own_recording(VIDEO, "ben")
