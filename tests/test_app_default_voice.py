"""Whose voice reads a script: the video's own, its character's, or the usual one."""

from types import SimpleNamespace

import numpy as np
import pytest
import soundfile

from characteranimator.app.character_choice import CharacterChoice
from characteranimator.app.characters import CharacterKind, CharacterLibrary
from characteranimator.app.default_voice import settings_of
from characteranimator.app.deleted_voices import DeletedVoices
from characteranimator.app.errors import AppError
from characteranimator.app.layers import Layers
from characteranimator.app.new_voice import add_voice
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.sound_shape import shape_of
from characteranimator.app.video_choices import VideoChoices
from characteranimator.app.video_context import VideoContexts
from characteranimator.app.video_file import VideoDetails, write_details
from characteranimator.app.videos import VideoLibrary
from characteranimator.app.voice_keeping import UsualVoice, VideoVoice
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.app.voice_use import VoiceUse
from characteranimator.sound.effects import READY_PRESETS, VoiceEffects

RATE = 8000


def sound_file(path, seconds=6.0):
    soundfile.write(path, 0.3 * np.sin(np.arange(round(seconds * RATE)) / 5), RATE)
    return path


@pytest.fixture
def world(tmp_path):
    """Robin has the default voice `deep.wav`; Alex has none."""
    settings = SettingsStore(tmp_path / "config.yaml")
    characters = CharacterLibrary(tmp_path / "puppets", {CharacterKind.MODEL: lambda _: []})
    glb = tmp_path / "someone.glb"
    glb.write_bytes(b"glTF")
    for name in ("Robin", "Alex"):
        characters.add_model(glb, name)
    voices = VoiceLibrary(tmp_path)
    deep = voices.add(sound_file(tmp_path / "deep.wav"), "Storyteller")
    characters.choose_voice("Robin", deep.id)
    videos = VideoLibrary(tmp_path / "videos", lambda _: [])
    busy = set()
    jobs = SimpleNamespace(is_busy_with=busy.__contains__)
    return SimpleNamespace(
        folder=tmp_path,
        settings=settings,
        characters=characters,
        voices=voices,
        deep=deep,
        videos=videos,
        busy=busy,
        choices=VideoChoices(videos, settings),
        contexts=VideoContexts(tmp_path, tmp_path / "puppets", settings),
        use=VoiceUse(voices, characters, videos, settings, jobs),
        choice=CharacterChoice(characters, settings, videos, jobs),
    )


def sample_of(world, video):
    """What the window shows and what the video is made with are always the same."""
    shown = world.choices.settings(video).voice.sample
    config = world.contexts.build(world.videos.folder(video)).config
    assert (config.get("voice") or {}).get("sample") == shown
    return shown


def layered_video(world, *characters, writing="together"):
    folder = world.videos.create("scene").folder
    write_details(folder, VideoDetails(kind="layered", writing=writing))
    layers = Layers(folder, lambda _: [])
    for character in characters:
        layers.create(character, character)
    return layers


def test_a_video_uses_the_default_voice_of_its_character(world):
    world.settings.change("voice", {"sample": "usual.wav", "speed": 1.2})
    world.videos.create("one", "Robin")
    world.videos.create("two", "Alex")
    assert sample_of(world, "one") == str(world.deep.file)
    assert world.choices.settings("one").voice.speed == 1.2
    assert sample_of(world, "two") == "usual.wav"


def test_a_voice_of_its_own_stays_whatever_the_character_brings(world):
    world.videos.create("one", "Robin")
    world.choices.change("one", "voice.sample", "mine.wav")
    assert sample_of(world, "one") == "mine.wav"


def test_how_a_voice_speaks_is_no_choice_of_a_voice(world):
    world.videos.create("one", "Robin")
    world.choices.change("one", "voice.speed", 1.5)
    assert sample_of(world, "one") == str(world.deep.file)


def test_a_video_without_a_character_goes_by_the_usual_one(world):
    world.settings.change("puppet", "Robin")
    world.videos.create("one")
    assert sample_of(world, "one") == str(world.deep.file)
    assert world.choice.videos_using("Robin") == ["one"]


def test_without_any_default_the_settings_are_not_touched(world):
    world.settings.change("voice", {"sample": "usual.wav"})
    world.videos.create("one", "Alex")
    config = dict(world.contexts.build(world.videos.folder("one")).config)
    assert VoiceEffects(**config.pop("voice_effects")).change_nothing
    assert config == world.settings.load()


def test_a_default_voice_leaves_a_recorded_video_as_it_is(world):
    world.videos.create("one", "Robin")
    world.videos.set_recording("one", world.deep.file)
    assert "voice" not in world.contexts.build(world.videos.folder("one")).config


@pytest.mark.parametrize(("writing", "is_filled_in"), [("together", True), ("apart", False)])
def test_the_made_recording_of_a_layer_still_needs_its_voice(world, writing, is_filled_in):
    layers = layered_video(world, "Robin", writing=writing)
    layers.set_recording("Robin", world.deep.file)
    assert ("voice" in world.contexts.build(layers.folder("Robin")).config) is is_filled_in


def test_a_default_voice_that_is_gone_gives_way_and_is_told(world):
    world.settings.change("voice", {"sample": "usual.wav"})
    world.videos.create("one", "Robin")
    world.voices.remove(world.deep.id)
    keeper = VideoVoice(world.choices, UsualVoice(world.settings))
    keeper.video = "one"
    assert sample_of(world, "one") == "usual.wav"
    assert keeper.missing_default().startswith("Robin's default voice is no longer there")
    keeper.write({"sample": "mine.wav"})
    assert keeper.missing_default() == ""


def test_the_words_of_a_default_voice_keep_it_for_the_video(world):
    world.settings.change("voice", {"sample": "usual.wav"})
    world.videos.create("one", "Robin")
    keeper = VideoVoice(world.choices, UsualVoice(world.settings))
    keeper.video = "one"
    keeper.write({"sample_text": "Once upon a time."})
    world.characters.choose_voice("Robin", None)
    voice = keeper.read()
    assert (voice.sample, voice.sample_text) == (str(world.deep.file), "Once upon a time.")


def test_picking_the_default_voice_follows_it(world):
    world.settings.change("voice", {"sample": "usual.wav"})
    world.videos.create("one", "Robin")
    keeper = VideoVoice(world.choices, UsualVoice(world.settings))
    keeper.video = "one"
    keeper.write({"voice": None, "sample": "mine.wav", "sample_text": None})
    keeper.write(settings_of(world.deep))
    assert sample_of(world, "one") == str(world.deep.file)
    world.characters.choose_voice("Robin", None)
    assert sample_of(world, "one") == "usual.wav"


def test_the_speed_of_one_video_never_becomes_the_usual_one(world):
    world.videos.create("one", "Robin")
    keeper = VideoVoice(world.choices, UsualVoice(world.settings))
    keeper.video = "one"
    keeper.write({"speed": 2.0})
    assert keeper.read().speed == 2.0
    assert world.settings.effective().voice.speed == 1.0


def test_the_effects_of_the_preset_reach_the_steps(world):
    world.videos.create("one", "Robin")
    world.choices.change("one", "sound.preset", "giant")
    config = world.contexts.build(world.videos.folder("one")).config
    assert VoiceEffects(**config["voice_effects"]) == READY_PRESETS["giant"].effects
    world.choices.change("one", "sound.preset", "own 9")
    with pytest.raises(AppError, match="no longer there"):
        world.contexts.build(world.videos.folder("one"))


def test_layers_count_for_their_video(world):
    layered_video(world, "Robin", "Alex")
    world.videos.create("one", "Robin")
    assert world.choice.videos_by_character() == {"Robin": ["one", "scene"], "Alex": ["scene"]}
    world.busy.add("scene")
    with pytest.raises(AppError, match="'scene' is being made"):
        world.choice.remove("Alex")


def test_every_place_a_voice_is_used_is_found(world):
    world.settings.change("voice", {"sample": str(world.deep.file)})
    world.videos.create("by default", "Robin")
    world.videos.create("by settings", "Alex")
    world.videos.create("other voice", "Robin")
    world.choices.change("other voice", "voice.sample", "mine.wav")
    world.videos.create("recorded", "Robin")
    world.videos.set_recording("recorded", world.deep.file)
    places = world.use.places(world.deep.id)
    assert places.characters == ("Robin",)
    assert places.videos == ("by default", "by settings")
    assert places.is_usual


def test_a_voice_is_not_removed_while_its_video_is_made(world):
    world.videos.create("one", "Robin")
    world.busy.add("one")
    with pytest.raises(AppError, match="is being made with this voice"):
        world.use.remove(world.deep.id)
    assert world.voices.get(world.deep.id)


def test_a_voice_that_is_put_back_is_used_again(world):
    world.videos.create("one", "Robin")
    deleted = DeletedVoices(world.folder)
    removed = world.use.remove(world.deep.id)
    assert [each.name for each in deleted.all()] == ["Storyteller"]
    assert deleted.restore(removed.name) == "Storyteller"
    assert deleted.all() == []
    assert sample_of(world, "one") == str(world.deep.file)


def test_a_deleted_voice_does_not_take_the_name_of_a_newer_one(world):
    world.voices.remove(world.deep.id)
    world.voices.add(world.folder / "deep.wav", "News reader")
    deleted = DeletedVoices(world.folder)
    assert deleted.restore(world.deep.id) == "deep"
    assert sorted(voice.name for voice in world.voices.all()) == ["News reader", "deep"]


def test_a_voice_that_is_put_back_beside_its_namesake_gets_a_number(world):
    removed = world.use.remove(world.deep.id)
    world.voices.add(sound_file(world.folder / "other.wav"), "Storyteller")
    assert DeletedVoices(world.folder).restore(removed.name) == "Storyteller 2"


def test_only_a_file_a_voice_can_be_copied_from_is_added(world):
    long = sound_file(world.folder / "long.wav", 30)
    broken = world.folder / "broken.wav"
    broken.write_bytes(b"no sound")
    for file, problem in ((long, "30 seconds long"), (broken, "cannot be read as sound")):
        with pytest.raises(AppError, match=problem):
            add_voice(world.voices, file)
    assert [voice.id for voice in world.voices.all()] == [world.deep.id]


def test_the_shape_of_a_sound_shows_where_it_is_quiet(tmp_path):
    loud = 0.5 * np.sin(np.arange(4 * RATE) / 5)
    file = tmp_path / "half.wav"
    soundfile.write(file, np.concatenate([loud, np.zeros(4 * RATE)]), RATE)
    shape = shape_of(file)
    assert shape.seconds == 8
    assert min(shape.loudness[:90]) > 0.9 and max(shape.loudness[110:]) == 0
    assert shape_of(tmp_path / "gone.wav") is None
