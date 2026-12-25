import json

import numpy as np
import pytest

from characteranimator.app.characters import CharacterKind, CharacterLibrary, CharacterRejected
from characteranimator.app.credits import Credits, credits_text
from characteranimator.app.errors import AppError
from characteranimator.core.finding import Finding
from people import Animation, Person, write_person


@pytest.fixture
def findings():
    return []


@pytest.fixture
def library(tmp_path, findings):
    def check(_source):
        return findings

    return CharacterLibrary(
        tmp_path / "puppets", {CharacterKind.MODEL: check, CharacterKind.PUPPET: check}
    )


@pytest.fixture
def glb(tmp_path):
    path = tmp_path / "Night Owl.glb"
    path.write_bytes(b"glTF")
    return path


def test_empty_library(library):
    assert library.all() == []


def test_a_model_is_copied_in_under_its_own_name(library, glb):
    added = library.add_model(glb)
    assert (added.id, added.name, added.kind) == (
        "Night Owl",
        "Night Owl",
        CharacterKind.MODEL,
    )
    assert (added.folder / "model.glb").read_bytes() == b"glTF"
    assert library.all() == [added]


def test_the_animations_in_a_file_are_listed(library, tmp_path):
    nod = Animation((0.0, 1.0), {"Head": np.array([[0, 0, 0, 1.0], [0.6, 0, 0, 0.8]])})
    file = write_person(tmp_path / "ada.glb", Person(), {"Big_Nod": nod, "Idle": nod})
    assert library.own_moves(library.add_model(file).id) == ("big nod",)


def test_a_damaged_or_missing_character_has_no_animations(library, glb):
    for who in (library.add_model(glb).id, "nobody", None):
        assert library.own_moves(who) == ()


def test_the_same_name_twice_gets_a_number(library, glb):
    library.add_model(glb)
    assert library.add_model(glb).id == "Night Owl 2"


@pytest.mark.parametrize(
    ("name", "folder"),
    [("../a:b?", "a b"), ("CON", "CON_"), ("..", None), ("صياد", "صياد")],
)
def test_folder_names_are_safe(library, glb, name, folder):
    if folder is None:
        with pytest.raises(AppError, match="needs a name"):
            library.add_model(glb, name)
    else:
        assert library.add_model(glb, name).id == folder


def test_an_unusable_model_is_refused_with_every_reason(library, glb, findings):
    findings += [Finding("warning", "small"), Finding("error", "no bones", "add a skeleton")]
    with pytest.raises(CharacterRejected, match="no bones") as caught:
        library.add_model(glb)
    assert caught.value.fix == "add a skeleton"
    assert caught.value.findings == findings
    assert library.all() == []


def test_warnings_do_not_stop_a_model(library, glb, findings):
    findings.append(Finding("warning", "small"))
    assert library.check(library.add_model(glb).id) == findings


def test_other_files_are_refused(library, tmp_path):
    with pytest.raises(AppError, match="not a 3D character"):
        library.add_model(tmp_path / "missing.glb")


def test_a_puppet_folder_keeps_its_credits(library, tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "rig.json").write_text("{}", encoding="utf-8")
    (source / "character.json").write_text('{"author": "Jo", "year": 2020}', encoding="utf-8")
    added = library.add_puppet(source, "Owl")
    assert added.kind is CharacterKind.PUPPET
    assert added.credits.author == "Jo"
    saved = json.loads((added.folder / "character.json").read_text(encoding="utf-8"))
    assert saved["name"] == "Owl"
    assert saved["year"] == 2020


def test_a_folder_without_a_rig_is_no_puppet(library, tmp_path):
    with pytest.raises(AppError, match="not a puppet folder"):
        library.add_puppet(tmp_path)


def test_renaming_keeps_the_folder_so_videos_still_find_it(library, glb):
    added = library.add_model(glb)
    library.rename(added.id, "Vex")
    assert library.get(added.id).name == "Vex"
    with pytest.raises(AppError, match="needs a name"):
        library.rename(added.id, "  ")


def test_removed_characters_go_to_the_trash(library, glb):
    places = [library.remove(library.add_model(glb).id) for _ in range(2)]
    assert library.all() == []
    assert places[0].parent.name == ".trash"
    kept = sorted(places[0].parent.glob("*/model.glb"))
    assert len(kept) == 2


@pytest.mark.parametrize("name", ["..", "", ".trash", "nobody"])
def test_only_listed_characters_can_be_removed(library, glb, name):
    library.remove(library.add_model(glb).id)
    with pytest.raises(AppError, match="no character called"):
        library.remove(name)


def test_damaged_credits_are_shown_and_not_overwritten(library, glb):
    added = library.add_model(glb)
    path = added.folder / "character.json"
    path.write_text("{oops", encoding="utf-8")
    assert "damaged" in library.get(added.id).problem
    with pytest.raises(AppError, match="damaged"):
        library.rename(added.id, "Vex")
    assert path.read_text(encoding="utf-8") == "{oops"


def test_folders_without_a_character_are_left_out(library, glb, tmp_path):
    library.add_model(glb)
    (tmp_path / "puppets" / "empty").mkdir()
    assert [character.id for character in library.all()] == ["Night Owl"]
    with pytest.raises(AppError, match="no character in it"):
        library.get("empty")


def test_full_credit_line():
    credits = Credits(name="Vex", author="Jo", licence="CC BY 4.0", source="https://a.example")
    assert credits_text(credits) == (
        'Character: "Vex" by Jo (https://a.example), licence: CC BY 4.0. '
        "Animated with CharacterAnimator."
    )


def test_credit_line_with_gaps():
    assert credits_text(Credits(name="Vex")) == ""
    assert credits_text(Credits(author="Jo")) == "Character by Jo. Animated with CharacterAnimator."
