import pytest

from characteranimator.app.errors import AppError
from characteranimator.app.settings_model import merged, problems_in
from characteranimator.app.settings_store import SettingsStore


@pytest.fixture
def store(tmp_path):
    return SettingsStore(tmp_path / "config.yaml")


def test_no_file_means_defaults(store):
    assert store.load() == {}
    assert store.value("output.fps") == 60
    assert store.effective().performance.roam == 1.0


def test_changed_value_is_saved_and_others_stay(store):
    store.path.write_text("my_note: hello\noutput:\n  width: 1280\n", encoding="utf-8")
    store.change("output.fps", 30)
    assert store.load() == {"my_note": "hello", "output": {"width": 1280, "fps": 30}}
    assert store.value("output.fps") == 30


def test_section_with_nothing_under_it_can_be_changed(store):
    store.path.write_text("output:\n", encoding="utf-8")
    assert store.problems() == []
    store.change("output.fps", 30)
    assert store.value("output.fps") == 30


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("output.fps", "fast", "The frame rate must be a whole number"),
        ("output.widht", 5, "'output.widht' is not a setting the app knows"),
        ("performance.roam", 9, "'performance.roam' must be less than or equal to 2"),
        ("export.mode", "disc", "'export.mode' must be 'video'"),
    ],
)
def test_wrong_value_is_refused_and_file_untouched(store, key, value, message):
    store.path.write_text("output:\n  width: 1280\n", encoding="utf-8")
    before = store.path.read_bytes()
    with pytest.raises(AppError, match=message):
        store.change(key, value)
    assert store.path.read_bytes() == before


def test_an_old_mistake_does_not_block_another_change(store):
    store.path.write_text("output:\n  fps: fast\n", encoding="utf-8")
    store.change("export.mode", "video")
    assert store.problems() == ["The frame rate must be a whole number"]
    store.change("output.fps", 24)
    assert store.problems() == []


def test_reset_goes_back_to_the_default(store):
    store.change("output.fps", 30)
    store.reset("output.fps")
    assert store.value("output.fps") == 60
    store.reset("performance.roam")
    assert store.value("performance.roam") == 1.0


def test_hand_written_file_is_kept_beside_the_saved_one(store):
    typed = "# my own notes\noutput: {fps: 30}\n"
    store.path.write_text(typed, encoding="utf-8")
    backup = store.path.with_name("config.yaml.bak")
    store.change("output.fps", 24)
    store.change("output.fps", 25)
    assert backup.read_text(encoding="utf-8") == typed


def test_unreadable_file_is_reported_and_never_overwritten(store):
    broken = "output:\n  fps: [30\nother: 1\n"
    store.path.write_text(broken, encoding="utf-8")
    with pytest.raises(AppError, match="near line"):
        store.change("output.fps", 30)
    assert store.path.read_text(encoding="utf-8") == broken
    aside = store.set_aside()
    assert aside.read_text(encoding="utf-8") == broken
    assert store.load() == {}


def test_a_list_is_not_settings(store):
    store.path.write_text("- one\n", encoding="utf-8")
    with pytest.raises(AppError, match="could not be read"):
        store.load()


def test_save_replaces_everything_and_leaves_no_temporary_files(store):
    store.save({"puppet": "ada", "export": {"mode": "video"}})
    assert store.load() == {"puppet": "ada", "export": {"mode": "video"}}
    assert [path.name for path in store.path.parent.iterdir()] == ["config.yaml"]


def test_merging_changes_neither_side():
    general = {"output": {"width": 1920, "fps": 60}}
    own = {"output": {"fps": 30}, "voice": {"speed": 1.2}}
    assert merged(general, own) == {"output": {"width": 1920, "fps": 30}, "voice": {"speed": 1.2}}
    assert general == {"output": {"width": 1920, "fps": 60}}


def test_section_that_is_not_pairs_is_described():
    assert problems_in({"output": "big"}) == ["'output' must be a list of name: value pairs"]
