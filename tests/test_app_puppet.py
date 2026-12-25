"""Making a 2D puppet from pictures, and moving its joints."""

import json

import numpy as np
import pytest
from PIL import Image, ImageDraw

from characteranimator.app.characters import CharacterKind, CharacterLibrary
from characteranimator.app.errors import AppError
from characteranimator.app.puppet_joints import PuppetJoints
from characteranimator.app.puppet_maker import PuppetMaker
from characteranimator.app.puppet_parts import Part, PartKind, needs_of, part_from_name
from characteranimator.app.puppet_pictures import (
    Backdrop,
    obstacles,
    pictures_in,
    read_picture,
)
from characteranimator.config import OutputSettings
from characteranimator.puppet.check import check_puppet
from characteranimator.puppet.keyer import figure_area, key_image, key_pixels
from characteranimator.puppet.rig import load_rig
from synthetic import make_synthetic_puppet

SIZE = (900, 1200)
GREEN = (20, 235, 30)
BOXES = {
    "body": (300, 260, 600, 1150),
    "head_closed": (370, 40, 530, 280),
    "head_open": (370, 40, 530, 280),
    "upper_arm_L": (210, 280, 330, 520),
    "upper_arm_R": (570, 280, 690, 520),
    "forearm_L": (190, 480, 280, 700),
    "forearm_R": (620, 480, 710, 700),
    "hand_fist_L": (180, 680, 260, 780),
    "hand_relaxed_L": (180, 680, 260, 780),
}


def draw_parts(folder, names=tuple(BOXES), size=SIZE):
    """One rectangle per part, on green. Returns the pictures as the app reads them."""
    folder.mkdir(exist_ok=True)
    for name in names:
        image = Image.new("RGB", size, GREEN)
        ImageDraw.Draw(image).rectangle(BOXES[name], fill=(150, 70, 60))
        image.save(folder / f"{name}.png")
    return [read_picture(file) for file in pictures_in([folder])]


def chosen(pictures):
    return {picture: picture.suggested for picture in pictures}


@pytest.fixture
def library(tmp_path):
    return CharacterLibrary(
        tmp_path / "library",
        {CharacterKind.PUPPET: lambda folder: check_puppet(folder, OutputSettings())},
    )


@pytest.fixture
def puppet(tmp_path, library):
    pictures = draw_parts(tmp_path / "in")
    return PuppetMaker(library).make("Boxy", chosen(pictures), "full", lambda *_: None)


@pytest.mark.parametrize(
    ("name", "part"),
    [
        ("torso_legs", Part(PartKind.BODY)),
        ("02_back_layer", Part(PartKind.BACK)),
        ("Forearm-Left", Part(PartKind.FOREARM, "L")),
        ("hand_R", Part(PartKind.HAND, "R", "relaxed")),
        ("hand_thumbs_up_L", Part(PartKind.HAND, "L", "thumbs up")),
        ("head_open", Part(PartKind.HEAD, variant="base", mouth="wide")),
        ("14_head_smug_medium", Part(PartKind.HEAD, variant="smug", mouth="medium")),
        ("00_master", None),
        ("head_blink", None),
    ],
)
def test_a_file_name_tells_which_part_it_is(name, part):
    assert part_from_name(name) == part


def test_what_is_needed_and_what_is_there():
    needs = needs_of([part_from_name(name) for name in ("body", "head_closed", "forearm_L")])
    missing = [need.title for need in needs if need.required and not need.met]
    assert missing == ["Head, mouth open"]
    assert not next(need for need in needs if need.title == "Forearms").met  # only one side


def test_the_background_of_each_picture_is_recognised(tmp_path):
    draw_parts(tmp_path, ["body"])
    Image.new("RGBA", (50, 50), (1, 2, 3, 0)).save(tmp_path / "clear.png")
    noise = np.random.default_rng(1).integers(0, 255, (160, 120, 3), dtype=np.uint8)
    Image.fromarray(noise, "RGB").save(tmp_path / "photo.png")
    (tmp_path / "torn.png").write_bytes(b"not a picture")
    (tmp_path / "notes.txt").write_text("not even called one", encoding="utf-8")
    found = {p.file.stem: p.backdrop for p in map(read_picture, pictures_in([tmp_path]))}
    assert found == {
        "body": Backdrop.KEY,
        "clear": Backdrop.CLEAR,
        "photo": Backdrop.MIXED,
        "torn": Backdrop.BROKEN,
    }


def test_everything_in_the_way_is_said_in_plain_words(tmp_path):
    pictures = chosen(draw_parts(tmp_path / "a", ["body", "head_closed", "upper_arm_L"]))
    odd = draw_parts(tmp_path / "b", ["body"], size=(900, 1100))[0]
    smug = draw_parts(tmp_path / "c", ["head_open"])[0]
    pictures[odd] = Part(PartKind.BODY)
    pictures[smug] = Part(PartKind.HEAD, variant="smug", mouth="wide")
    words = " ".join(obstacles(pictures, "full"))
    assert "Still needed: head, mouth open." in words
    assert "2 pictures are set to “Body”" in words
    assert "The mood “smug” needs a closed mouth" in words
    assert "Different: body.png." in words


def test_small_pictures_are_refused_with_the_size_they_need(tmp_path):
    pictures = chosen(draw_parts(tmp_path, ["body", "head_closed", "head_open"], (900, 1000)))
    assert obstacles(pictures, "full") == [
        "The pictures are 900 x 1000. They must be at least 896 x 1200."
    ]
    assert obstacles(pictures, "upper") == []


def test_keying_only_the_figure_gives_the_same_picture(tmp_path):
    file = draw_parts(tmp_path, ["forearm_L"])[0].file
    whole, _ = key_image(file)
    colours = np.asarray(Image.open(file), dtype=np.float32)
    rows, columns = figure_area(colours)
    part, _ = key_pixels(colours[rows, columns], file.name)
    assert part.size < whole.size / 5
    again = np.zeros_like(whole)
    again[rows, columns] = part
    assert np.array_equal(again, whole)


def test_a_made_puppet_passes_the_check_and_keeps_every_part_in_place(library, puppet):
    assert puppet.name == "Boxy"
    assert [f for f in library.check(puppet.id) if f.level == "error"] == []
    rig = load_rig(puppet.folder)
    body = rig.sprites["body"]
    assert (body.x, body.y) == pytest.approx((299, 259), abs=2)
    assert rig.nodes["hand_L"].parent == "arm_lower_L"
    assert rig.nodes["arm_lower_L"].parent == "arm_upper_L"
    assert rig.nodes["arm_upper_L"].pivot[0] < rig.nodes["arm_upper_R"].pivot[0]
    assert rig.parameters["arm_L_elbow"].flip and not rig.parameters["arm_R_elbow"].flip
    assert (rig.poses["base"].hand_L, rig.poses["base"].hand_R) == ("relaxed", None)
    with Image.open(puppet.folder / body.image) as picture:
        assert picture.getchannel("A").getextrema() == (0, 255)


def test_the_smallest_puppet_can_be_made(tmp_path, library):
    pictures = draw_parts(tmp_path / "in", ["body", "head_closed", "head_open"])
    made = PuppetMaker(library).make("Tiny", chosen(pictures), "upper", lambda *_: None)
    assert set(load_rig(made.folder).nodes) == {"torso", "head"}


def test_mouths_are_listed_from_closed_to_widest(tmp_path, library):
    pictures = draw_parts(tmp_path / "in", ["body", "head_open", "head_closed"])
    parts = chosen(pictures)
    for mouth in ("small", "medium"):
        name = tmp_path / "in" / f"head_{mouth}.png"
        name.write_bytes((tmp_path / "in" / "head_open.png").read_bytes())
        picture = read_picture(name)
        parts[picture] = picture.suggested
    made = PuppetMaker(library).make("Mouths", parts, "full", lambda *_: None)
    heads = load_rig(made.folder).expressions["base"].heads
    assert list(heads) == ["closed", "small", "medium", "wide"]


def test_swapped_sides_and_whole_figures_are_refused(tmp_path, library):
    pictures = chosen(draw_parts(tmp_path / "in"))
    named = {picture.file.stem: picture for picture in pictures}
    swapped = pictures | {
        named["forearm_L"]: Part(PartKind.FOREARM, "R"),
        named["forearm_R"]: Part(PartKind.FOREARM, "L"),
    }
    with pytest.raises(AppError, match="swapped for: forearm"):
        PuppetMaker(library).make("Bad", swapped, "full", lambda *_: None)
    figure = draw_parts(tmp_path / "figure", ["body"])[0]
    calm = Part(PartKind.HEAD, variant="base", mouth="closed")
    whole = {picture: part for picture, part in pictures.items() if part != calm} | {figure: calm}
    with pytest.raises(AppError, match=r"body\.png shows the whole figure"):
        PuppetMaker(library).make("Bad", whole, "full", lambda *_: None)
    assert library.all() == []


# --- the joints -----------------------------------------------------------------------------


@pytest.mark.parametrize("movements", [{}, {"arm_L_shoulder": 60, "head_y": 9, "breath": 1.02}])
@pytest.mark.parametrize("joint", ["arm_lower_L", "head", "torso"])
def test_a_joint_goes_exactly_where_it_is_put_in_any_pose(puppet, joint, movements):
    joints = PuppetJoints(puppet.folder, OutputSettings)
    joints.move(joint, (400, 500), movements)
    assert joints.places(movements)[joint] == pytest.approx((400, 500), abs=0.2)


def test_a_joint_cannot_leave_the_canvas(puppet):
    joints = PuppetJoints(puppet.folder, OutputSettings)
    joints.move("head", (-50, 5000), {})
    assert joints.rig.nodes["head"].pivot == (0, 1200)


def test_undo_and_reset(puppet):
    joints = PuppetJoints(puppet.folder, OutputSettings)
    first = joints.rig.nodes["head"].pivot
    for place in ((400, 200), (410, 210)):
        joints.remember()
        joints.move("head", place, {})
    joints.undo()
    assert joints.rig.nodes["head"].pivot == (400, 200)
    joints.reset()
    assert joints.rig.nodes["head"].pivot == first and not joints.is_changed
    joints.undo()
    assert joints.rig.nodes["head"].pivot == (400, 200)


def test_saving_changes_only_the_joints_and_keeps_each_earlier_rig(puppet):
    file = puppet.folder / "rig.json"
    before = json.loads(file.read_text(encoding="utf-8"))
    joints = PuppetJoints(puppet.folder, OutputSettings)
    for place in ((400, 200), (410, 210)):
        joints.move("head", place, {})
        joints.save()
    after = json.loads(file.read_text(encoding="utf-8"))
    assert after["nodes"]["head"]["pivot"] == [410, 210]
    after["nodes"]["head"] = before["nodes"]["head"]
    assert after == before
    backups = puppet.folder / "backups"
    assert json.loads((backups / "rig.json").read_text(encoding="utf-8")) == before
    assert (backups / "rig 2.json").is_file()


def test_a_puppet_that_would_not_work_is_not_saved(tmp_path):
    folder = make_synthetic_puppet(tmp_path / "small")  # its canvas is far too small
    before = (folder / "rig.json").read_bytes()
    joints = PuppetJoints(folder, OutputSettings)
    joints.move("head", (90, 80), {})
    with pytest.raises(AppError, match=r"not saved.*200 x 300, below the minimum"):
        joints.save()
    assert joints.is_changed
    assert (folder / "rig.json").read_bytes() == before
    assert not (folder / "backups").exists()


def test_a_damaged_rig_says_why_it_cannot_be_opened(tmp_path):
    folder = make_synthetic_puppet(tmp_path / "broken")
    rig = json.loads((folder / "rig.json").read_text(encoding="utf-8"))
    del rig["roles"]["head"]
    (folder / "rig.json").write_text(json.dumps(rig), encoding="utf-8")
    with pytest.raises(AppError, match=r"damaged: the roles list must name the 'head'"):
        PuppetJoints(folder, OutputSettings)
