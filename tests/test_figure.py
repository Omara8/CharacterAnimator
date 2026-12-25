"""Any rigged person loads the same way, whatever its size, units, names or pieces."""

import json
import struct

import numpy as np
import pytest

from characteranimator.figure.backdrop import Backdrop
from characteranimator.figure.bone_names import canonical_name
from characteranimator.figure.character import load_character
from characteranimator.figure.glb import ModelError
from characteranimator.figure.maths import follow
from characteranimator.figure.proportions import MODEL_HEIGHT, MODEL_LANDMARKS
from characteranimator.figure.renderer import FigureRenderer
from characteranimator.performance.camera import _reframed
from characteranimator.performance.character_check import check_character
from people import CAST, Person, write_person


@pytest.fixture(scope="module")
def cast(tmp_path_factory):
    folder = tmp_path_factory.mktemp("cast")
    return {name: write_person(folder / f"{name}.glb", who) for name, who in CAST.items()}


@pytest.mark.parametrize("name", CAST)
def test_everyone_stands_upright_facing_us_at_one_size(cast, name):
    character = load_character(cast[name])
    points = np.vstack([part.position for part in character.parts])
    at = character.skeleton.at
    assert points[:, 1].min() == pytest.approx(0, abs=1e-4)
    assert points[:, 1].max() == pytest.approx(MODEL_HEIGHT, abs=1e-3)
    assert at("Head")[1] > at("Hips")[1] > at("LeftFoot")[1]
    assert at("LeftUpperArm")[0] > 0 > at("RightUpperArm")[0]
    assert at("LeftToes")[2] > at("LeftFoot")[2]  # toes point at us


@pytest.mark.parametrize("name", CAST)
def test_heights_on_the_original_body_map_to_the_same_body_parts(cast, name):
    size = load_character(cast[name]).proportions
    assert np.allclose(size.height(np.array(MODEL_LANDMARKS)), size.landmarks)
    assert np.all(np.diff(size.height(np.linspace(-0.5, 2.5, 50))) > 0)


@pytest.mark.parametrize(
    ("theirs", "ours"),
    [
        ("mixamorig:LeftHandPinky2", "LeftLittle2"),
        ("mixamorigRightUpLeg", "RightUpperLeg"),
        ("upperarm_twist_01_r", "RightUpperArmTwist"),
        ("thigh_l", "LeftUpperLeg"),
        ("DEF-upper_arm.L.001", "LeftUpperArm"),
        ("DEF-f_index.02.R", "RightIndex2"),
        ("DEF-spine.006", "Head"),
        ("J_Bip_C_Hips", "Hips"),
        ("J_Bip_L_LowerArm", "LeftLowerArm"),
        ("J_Adj_R_FaceEye", "RightEye"),
        ("Bip01 L Calf", "LeftLowerLeg"),
        ("Bip001 R Finger11", "RightIndex2"),
        ("Bip01 L Finger0", "LeftThumb1"),
        ("CC_Base_R_Forearm", "RightLowerArm"),
        ("lShldrBend", "LeftUpperArm"),
        ("Head_end", None),
        ("J_Sec_Hair1_01", None),
        ("skirt_L_01", None),
        ("LeftHandIndex4", None),
    ],
)
def test_bones_are_recognised_by_other_tools_names(theirs, ours):
    assert canonical_name(theirs) == ours


def test_loose_parts_are_found_and_limbs_are_not(cast):
    skeleton = load_character(cast["wide"]).skeleton
    assert [[skeleton.names[bone] for bone in chain] for chain in skeleton.chains] == [
        ["tail_0", "tail_1", "tail_2", "tail_3"]
    ]
    assert load_character(cast["grown-up"]).skeleton.chains == []


def test_vrm_expressions_become_shapes(cast):
    assert {"aa", "blinkLeft", "blinkRight"} <= load_character(cast["cartoon"]).shape_names()


def _edit(path, change):
    """Rewrite the description inside a GLB."""
    data = path.read_bytes()
    size = struct.unpack("<I", data[12:16])[0]
    content = json.loads(data[20 : 20 + size])
    change(content)
    text = json.dumps(content).encode()
    text += b" " * (-len(text) % 4)
    rest = data[20 + size :]
    header = struct.pack("<4sII", b"glTF", 2, 20 + len(text) + len(rest))
    path.write_bytes(header + struct.pack("<I4s", len(text), b"JSON") + text + rest)


def test_a_mesh_without_a_skin_follows_the_bone_it_hangs_from(tmp_path):
    path = write_person(tmp_path / "a.glb", Person())

    def hang_head_mesh_on_head_bone(content):
        nodes = content["nodes"]
        mesh = next(i for i, n in enumerate(nodes) if n["name"] == "head")
        bone = next(i for i, n in enumerate(nodes) if n["name"] == "mixamorig:Head")
        del nodes[mesh]["skin"]
        nodes[bone].setdefault("children", []).append(mesh)
        content["scenes"][0]["nodes"].remove(mesh)

    _edit(path, hang_head_mesh_on_head_bone)
    character = load_character(path)
    head = next(part for part in character.parts if part.name == "head")
    assert set(head.main_bone()) == {character.skeleton.index["Head"]}


def test_a_copied_skeleton_moves_with_the_first(tmp_path):
    path = write_person(tmp_path / "a.glb", Person(pieces=2))

    def second_piece_gets_its_own_hips(content):
        content["nodes"].append(dict(content["nodes"][0], name="mixamorig:Hips.001", children=[]))
        content["skins"][1]["joints"][0] = len(content["nodes"]) - 1
        content["scenes"][0]["nodes"].append(len(content["nodes"]) - 1)

    _edit(path, second_piece_gets_its_own_hips)
    skeleton = load_character(path).skeleton
    assert "mixamorig:Hips.001" in skeleton.names
    assert skeleton.names.count("Hips") == 1


def test_a_file_without_bones_says_what_to_do(tmp_path):
    path = write_person(tmp_path / "a.glb", Person())
    _edit(path, lambda content: content.pop("skins"))
    with pytest.raises(ModelError, match="no skeleton") as caught:
        load_character(path)
    assert "rigged" in caught.value.fix


def test_something_else_named_glb_is_an_error_finding(tmp_path):
    path = tmp_path / "a.glb"
    path.write_bytes(b"not a model at all, just text")
    assert [finding.level for finding in check_character(path)] == ["error"]


def test_the_check_names_what_is_missing(cast):
    messages = " ".join(f.message for f in check_character(cast["plain"]))
    for missing in ("mouth", "blink", "finger", "eye bones"):
        assert missing in messages
    assert "only its jaw" in " ".join(f.message for f in check_character(cast["wide"]))
    talks = [f.message for f in check_character(cast["cartoon"])]
    assert not any("mouth shapes" in message for message in talks)


@pytest.mark.parametrize("name", ["grown-up", "cartoon"])
def test_a_close_shot_shows_the_same_body_parts_on_any_body(cast, name):
    size = load_character(cast[name]).proportions
    eye, target = np.array([[0.2, 1.56, 2.1]]), np.array([[0.0, 1.46, 0.0]])
    lens = np.array([26.0])
    new_eye, new_target = _reframed(eye, target, lens, size)

    def edges(e, t):
        half = np.linalg.norm(e - t, axis=1) * np.tan(np.radians(lens) / 2)
        return np.array([t[:, 1] - half, t[:, 1] + half])

    assert np.allclose(edges(new_eye, new_target), size.height(edges(eye, target)))


def test_the_rest_pose_is_drawn_inside_a_clear_picture(gpu, cast):
    from characteranimator.figure.performance_file import FrameState

    character = load_character(cast["wide"])
    renderer = FigureRenderer(gpu, character, 320, 240, backdrop=Backdrop.TRANSPARENT)
    still = np.tile(np.eye(3, 4), (len(character.skeleton), 1, 1))
    state = FrameState(
        bones=still,
        shapes={},
        eye=np.array([0, 0.9, 4.5]),
        target=np.array([0, 0.9, 0]),
        lens=30.0,
        root=np.zeros(3),
        feet=np.zeros((2, 3)),
    )
    picture = np.frombuffer(renderer.render(state), "u1").reshape(240, 320, 4)
    drawn = picture[..., 3] > 128
    assert not drawn[0].any() and not drawn[-1].any() and not drawn[:, 0].any()
    assert drawn[120, 160]  # the belly is in the middle
    assert drawn.any(axis=1).nonzero()[0].min() < 40  # and the head near the top


@pytest.mark.parametrize("fps", [12, 24, 30, 60, 120])
def test_smoothing_is_steady_at_any_frame_rate(fps):
    goal = np.where(np.arange(fps * 2) < fps, 0.0, 1.0)
    path = follow(goal, 0.022, fps)
    assert path.min() >= -1e-9 and path.max() <= 1 + 1e-9
    assert path[-1] == pytest.approx(1)
