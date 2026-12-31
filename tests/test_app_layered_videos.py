import pytest

from characteranimator.app.layer_files import LayerFiles
from characteranimator.app.layered_summary import expected_seconds, summarise_layers
from characteranimator.app.services import build_services
from characteranimator.app.stage_status import StageState
from characteranimator.app.video_summary import Progress
from several_characters import VIDEO, World, write_tone


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def names(world):
    return list(world.layered.speaker_names(VIDEO).values())


# --- layers and their names -------------------------------------------------------------------


def test_a_video_starts_with_a_layer_for_each_character(world):
    world.start("ada", "ben")
    assert world.layered.is_layered(VIDEO)
    assert world.layered.speaker_names(VIDEO) == {"ada": "Ada", "ben": "Ben"}
    look = world.layered.layers(VIDEO).details("ada").overrides["performance"]
    assert look["background"] == "transparent"


def test_the_same_character_twice_gets_a_number_and_keeps_it(world):
    world.start("ada", "ben", "ada")
    assert names(world) == ["Ada", "Ben", "Ada 2"]
    layers = world.layered.layers(VIDEO)
    layers.put_in_order(layers.names()[::-1])
    assert names(world) == ["Ada 2", "Ben", "Ada"]
    world.layered.remove_layer(VIDEO, "ada")
    assert names(world) == ["Ada 2", "Ben"]
    world.layered.add_layer(VIDEO, "ada")
    assert names(world) == ["Ada 2", "Ben", "Ada"]


def test_a_copy_comes_right_after_its_layer(world):
    world.start("ada", "ben")
    world.layered.layers(VIDEO).set_overrides("ada", {"sound": {"preset": "giant"}})
    copy = world.layered.copy_layer(VIDEO, "ada")
    assert names(world) == ["Ada", "Ada 2", "Ben"]
    assert copy.details.overrides == {"sound": {"preset": "giant"}}


def test_the_lines_of_a_removed_layer_are_reported(world):
    world.start("ada", "ben", script="Ada: Hi.\nBen: Hello.")
    world.layered.remove_layer(VIDEO, "ben")
    assert [bool(line.problem) for line in world.layered.lines(VIDEO)] == [False, True]


def test_another_character_takes_over_the_lines(world):
    world.start("ada", "ben", script="Ada: Hi.\nBen: [waits for Ada] Hello.")
    world.layered.choose_character(VIDEO, "ada", "ben")
    assert names(world) == ["Ben 2", "Ben"]
    assert world.videos.script(VIDEO) == "Ben 2: Hi.\nBen: [waits for Ben 2] Hello."


def test_a_copied_video_has_the_same_layers(world):
    world.start("ada", "ben", script="Ada: Hi.\nBen: Hello.")
    copy = world.layered.duplicate(VIDEO)
    assert world.layered.speaker_names(copy.name) == world.layered.speaker_names(VIDEO)
    assert world.videos.script(copy.name) == world.videos.script(VIDEO)


# --- sound inside -----------------------------------------------------------------------------


def test_sound_inside_for_all_layers_or_only_some(world):
    world.start("ada", "ben")
    assert world.layered.sound_inside(VIDEO) is False
    world.layered.set_sound_inside(VIDEO, True)
    world.layered.add_layer(VIDEO, "ada")
    assert world.layered.sound_inside(VIDEO) is True
    world.layered.layers(VIDEO).set_overrides("ben", {"sound": {"inside": False}})
    assert world.layered.sound_inside(VIDEO) is None


# --- two ways to write ------------------------------------------------------------------------


def test_what_the_user_gave_a_layer_comes_back(world, tmp_path):
    world.start("ada", "ben", script="Ada: Shared.\nBen: Hello.")
    world.layered.set_writing(VIDEO, "apart")
    layers = world.layered.layers(VIDEO)
    layers.save_script("ada", "My own words.")
    write_tone(tmp_path / "me.wav", 1.0)
    layers.set_recording("ben", tmp_path / "me.wav")
    recorded = layers.recording("ben").read_bytes()

    world.layered.set_writing(VIDEO, "together")
    assert layers.script("ada") == ""
    assert layers.recording("ben") is None
    assert world.layered.waiting_recordings(VIDEO) == ["Ben"]
    world.make()
    assert layers.script("ada") == "Shared."

    world.layered.set_writing(VIDEO, "apart")
    assert layers.script("ada") == "My own words."
    assert layers.script("ben") == ""
    assert layers.recording("ben").read_bytes() == recorded
    assert world.layered.waiting_recordings(VIDEO) == []
    assert world.videos.script(VIDEO).startswith("Ada: Shared.")


def test_a_script_put_there_by_hand_is_never_overwritten(tmp_path):
    files = LayerFiles(tmp_path)
    (tmp_path / "script.txt").write_text("Mine.", encoding="utf-8")
    files.give("Shared.", None, "one")
    assert (tmp_path / "script.txt").read_text(encoding="utf-8") == "Shared."
    files.bring_back()
    assert (tmp_path / "script.txt").read_text(encoding="utf-8") == "Mine."


def test_a_made_sound_is_not_the_users_recording(tmp_path):
    layer = tmp_path / "layer"
    layer.mkdir()
    write_tone(tmp_path / "made.wav", 0.5)
    files = LayerFiles(layer)
    files.give("Hello.", tmp_path / "made.wav", "one")
    assert (layer / "recording.wav").is_file()
    assert files.own_recording() is None
    files.give("Hello.", None, "two")
    assert not (layer / "recording.wav").exists()
    write_tone(layer / "recording.wav", 1.0)
    assert files.own_recording() == layer / "recording.wav"


# --- how far it is ----------------------------------------------------------------------------


def test_a_changed_script_makes_only_its_layer_out_of_date(world):
    world.start("ada", "ben", script="Ada: Hi.\nBen: Hello.")
    assert summary(world).progress is Progress.WAITING
    world.make()
    assert summary(world).progress is Progress.READY
    assert summary(world).seconds > 0
    world.videos.save_script(VIDEO, "Ada: Hi.\nBen: Good day.")
    states = {status.stage: status.state for status in world.videos.get(VIDEO).stages}
    assert states == {"Ada": StageState.DONE, "Ben": StageState.OUT_OF_DATE}
    assert summary(world).note == "1 of 2 layers are ready"


def test_with_cues_the_words_of_one_matter_for_all_but_the_tags_do_not(world):
    world.start("ada", "ben", script="Ada: Hi.\nBen: [wait 1 s] Hello.")
    world.make()
    world.videos.save_script(VIDEO, "Ada: [happy] Hi.\nBen: [wait 1 s] Hello.")
    states = [status.state for status in world.videos.get(VIDEO).stages]
    assert states == [StageState.OUT_OF_DATE, StageState.DONE]
    world.videos.save_script(VIDEO, "Ada: Hi there.\nBen: [wait 1 s] Hello.")
    states = [status.state for status in world.videos.get(VIDEO).stages]
    assert states == [StageState.OUT_OF_DATE, StageState.OUT_OF_DATE]


def summary(world):
    video = world.videos.get(VIDEO)
    return summarise_layers(video, world.layered.layers(VIDEO).all())


def test_how_long_a_script_takes():
    assert expected_seconds("[happy] one two three four five") == 2


def test_the_real_parts_know_videos_with_several_characters(tmp_path):
    services = build_services(tmp_path, lambda _path: [], lambda _event: None)
    glb = tmp_path / "vex.glb"
    glb.write_bytes(b"glTF")
    character = services.characters.add_model(glb, "Vex [old]")
    video = services.layered.create("Two", [character.id, character.id])
    assert list(services.layered.speaker_names("Two").values()) == ["Vex (old)", "Vex (old) 2"]
    assert video.problem == ""
    assert [status.state for status in video.stages] == [StageState.WAITING] * 2
    assert services.jobs.close(5)
