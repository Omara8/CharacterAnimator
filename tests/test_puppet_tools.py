import json

import numpy as np
import pytest
from PIL import Image
from typer.testing import CliRunner

from characteranimator import cli
from characteranimator.config import OutputSettings
from characteranimator.puppet.check import check_puppet
from synthetic import make_synthetic_puppet

runner = CliRunner()
SMALL_OUTPUT = OutputSettings(width=400, height=300)


@pytest.fixture
def puppet(tmp_path):
    return make_synthetic_puppet(tmp_path / "puppet")


def messages(findings, level=None):
    return [f.message for f in findings if level is None or f.level == level]


def test_a_complete_puppet_has_no_errors_when_a_small_canvas_is_allowed(puppet):
    findings = check_puppet(puppet, SMALL_OUTPUT, allow_small=True)
    assert messages(findings, "error") == []
    assert any("(allowed)" in m for m in messages(findings, "warning"))


def test_a_canvas_below_the_minimum_is_an_error_unless_allowed(puppet):
    findings = check_puppet(puppet, SMALL_OUTPUT)
    assert any("below the minimum 896 x 1200" in m for m in messages(findings, "error"))
    assert "--allow-small" in findings[0].fix


def test_a_missing_picture_is_named(puppet):
    (puppet / "torso.png").unlink()
    findings = check_puppet(puppet, SMALL_OUTPUT, allow_small=True)
    assert "Sprite 'torso': the picture torso.png is missing" in messages(findings, "error")


def test_a_picture_without_transparency_is_an_error_with_the_fix(puppet):
    Image.new("RGB", (80, 190), (1, 2, 3)).save(puppet / "torso.png")
    findings = check_puppet(puppet, SMALL_OUTPUT, allow_small=True)
    found = [f for f in findings if "no transparency" in f.message]
    assert found and found[0].level == "error"
    assert "puppet key" in found[0].fix


def test_a_fully_opaque_rgba_picture_counts_as_no_transparency(puppet):
    Image.new("RGBA", (80, 190), (1, 2, 3, 255)).save(puppet / "torso.png")
    findings = check_puppet(puppet, SMALL_OUTPUT, allow_small=True)
    assert any("no transparency" in f.message for f in findings)


def test_a_broken_rig_lists_what_is_wrong(puppet):
    rig = json.loads((puppet / "rig.json").read_text(encoding="utf-8"))
    rig["poses"]["wave"]["expression"] = "ghost"
    (puppet / "rig.json").write_text(json.dumps(rig), encoding="utf-8")
    findings = check_puppet(puppet, SMALL_OUTPUT, allow_small=True)
    assert any("unknown expression 'ghost'" in m for m in messages(findings, "error"))


def test_a_folder_without_a_rig_is_reported(tmp_path):
    findings = check_puppet(tmp_path, SMALL_OUTPUT)
    assert messages(findings) == ["There is no rig.json in the puppet folder"]


def test_pictures_too_small_for_the_output_size_are_flagged_with_the_scale(puppet):
    big = OutputSettings(width=1920, height=1080)
    findings = check_puppet(puppet, big, allow_small=True)
    sharp = [m for m in messages(findings, "warning") if "Not sharp enough" in m]
    assert sharp and "x3.60" in sharp[0]


def test_a_sprite_that_nothing_uses_is_a_warning(puppet):
    rig = json.loads((puppet / "rig.json").read_text(encoding="utf-8"))
    rig["sprites"]["spare"] = {"image": "torso.png", "x": 0, "y": 0, "node": "torso", "z": 5}
    (puppet / "rig.json").write_text(json.dumps(rig), encoding="utf-8")
    findings = check_puppet(puppet, SMALL_OUTPUT, allow_small=True)
    assert "Sprite 'spare' is never used by any pose" in messages(findings, "warning")


def test_errors_are_listed_before_warnings(puppet):
    findings = check_puppet(puppet, SMALL_OUTPUT)
    levels = [f.level for f in findings]
    assert levels == sorted(levels, key=lambda level: level != "error")


def test_a_large_enough_puppet_passes_at_1080p(tmp_path):
    findings = check_puppet(make_synthetic_puppet(tmp_path / "large", scale=5), OutputSettings())
    assert messages(findings, "error") == []
    assert not any("Not sharp enough" in m for m in messages(findings))


# --- the keyer commands ------------------------------------------------------------------


def green_image(path, size=(120, 160), key=(30, 240, 20)):
    data = np.zeros((size[1], size[0], 3), dtype=np.uint8)
    data[:] = key
    data[40:120, 40:80] = (150, 60, 40)
    Image.fromarray(data, "RGB").save(path)


def test_puppet_key_turns_a_folder_of_green_pictures_into_transparent_pngs(tmp_path):
    source = tmp_path / "in"
    source.mkdir()
    green_image(source / "a.png")
    green_image(source / "b.png")
    result = runner.invoke(cli.app, ["puppet", "key", str(source), str(tmp_path / "out")])
    assert result.exit_code == 0, result.output
    out = np.asarray(Image.open(tmp_path / "out" / "a.png"))
    assert out.shape == (160, 120, 4)
    assert out[0, 0, 3] == 0
    assert out[80, 60, 3] == 255


def test_puppet_key_skips_existing_results_unless_told_to_overwrite(tmp_path):
    source = tmp_path / "in"
    source.mkdir()
    green_image(source / "a.png")
    args = ["puppet", "key", str(source), str(tmp_path / "out")]
    runner.invoke(cli.app, args)
    assert "skip (exists)" in runner.invoke(cli.app, args).output
    assert "skip" not in runner.invoke(cli.app, [*args, "--overwrite"]).output


def test_puppet_key_warns_when_the_sizes_differ(tmp_path):
    source = tmp_path / "in"
    source.mkdir()
    green_image(source / "a.png", size=(120, 160))
    green_image(source / "b.png", size=(100, 140))
    result = runner.invoke(cli.app, ["puppet", "key", str(source), str(tmp_path / "out")])
    assert "different sizes" in result.output
    assert result.exit_code == 0


def test_puppet_key_reports_a_picture_without_a_flat_background(tmp_path):
    source = tmp_path / "in"
    source.mkdir()
    noise = np.random.default_rng(1).integers(0, 255, (160, 120, 3), dtype=np.uint8)
    Image.fromarray(noise, "RGB").save(source / "noise.png")
    result = runner.invoke(cli.app, ["puppet", "key", str(source), str(tmp_path / "out")])
    assert result.exit_code == 1
    assert "FAILED" in result.output


def test_puppet_key_rejects_a_wrong_key_name_and_a_missing_input(tmp_path):
    assert (
        runner.invoke(
            cli.app, ["puppet", "key", str(tmp_path), str(tmp_path), "--key", "red"]
        ).exit_code
        == 2
    )
    assert (
        runner.invoke(cli.app, ["puppet", "key", str(tmp_path / "x"), str(tmp_path)]).exit_code == 2
    )


def test_puppet_key_with_an_empty_folder_says_so(tmp_path):
    (tmp_path / "in").mkdir()
    result = runner.invoke(cli.app, ["puppet", "key", str(tmp_path / "in"), str(tmp_path / "out")])
    assert result.exit_code == 2
    assert "No images found" in result.output


def test_puppet_check_command_exit_codes(puppet):
    failing = runner.invoke(cli.app, ["puppet", "check", str(puppet)])
    assert failing.exit_code == 1
    assert "[ERROR]" in failing.output
    passing = runner.invoke(cli.app, ["puppet", "check", str(puppet), "--allow-small"])
    assert passing.exit_code == 0


# --- poses where the arms collide ---------------------------------------------------------


def two_handed_puppet(puppet, right_x):
    """The synthetic puppet with a right hand added at the given x, so poses can collide."""
    rig = json.loads((puppet / "rig.json").read_text(encoding="utf-8"))
    rig["nodes"]["hand_R"] = {"parent": "torso", "pivot": [right_x + 12, 220]}
    rig["roles"]["hand_R"] = "hand_R"
    rig["sprites"]["hand_open_R"] = {
        "image": "hand_open_L.png",
        "x": right_x,
        "y": 220,
        "node": "hand_R",
        "z": 45,
    }
    rig["hand_poses"]["open"]["R"] = "hand_open_R"
    rig["poses"]["base"]["hand_R"] = "open"
    (puppet / "rig.json").write_text(json.dumps(rig), encoding="utf-8")


def test_hands_that_land_on_each_other_in_a_pose_are_flagged(puppet):
    two_handed_puppet(puppet, right_x=45)
    findings = check_puppet(puppet, SMALL_OUTPUT, allow_small=True)
    assert "In pose 'base' the two hands overlap" in messages(findings, "warning")


def test_hands_far_apart_are_not_flagged(puppet):
    two_handed_puppet(puppet, right_x=150)
    findings = check_puppet(puppet, SMALL_OUTPUT, allow_small=True)
    assert not any("overlap" in m for m in messages(findings))


def test_overlap_test_on_plain_shapes():
    from characteranimator.puppet.check import _overlap

    square = np.array([[0, 0], [10, 0], [10, 10], [0, 10]], dtype=float)
    assert _overlap(square, square + 5)
    assert not _overlap(square, square + 20)
    turned = np.array([[15, 0], [20, 5], [15, 10], [10, 5]], dtype=float)
    assert not _overlap(square + [-1, 0], turned + [10, 0])


# --- joint limits -------------------------------------------------------------------------


def with_elbow_range(puppet, low, high):
    rig = json.loads((puppet / "rig.json").read_text(encoding="utf-8"))
    rig["parameters"]["elbow"] = {
        "node": "arm_lower_L",
        "type": "rotate",
        "range": [low, high],
        "default": 0,
    }
    (puppet / "rig.json").write_text(json.dumps(rig), encoding="utf-8")


def test_an_elbow_that_can_bend_backwards_is_flagged(puppet):
    with_elbow_range(puppet, -20, 120)
    findings = check_puppet(puppet, SMALL_OUTPUT, allow_small=True)
    assert any("bend backwards" in m for m in messages(findings, "warning"))


def test_an_elbow_that_bends_too_far_is_flagged(puppet):
    with_elbow_range(puppet, 0, 170)
    findings = check_puppet(puppet, SMALL_OUTPUT, allow_small=True)
    assert any("170" in m and "human elbow" in m for m in messages(findings, "warning"))


def test_a_human_elbow_range_is_accepted(puppet):
    with_elbow_range(puppet, 0, 130)
    findings = check_puppet(puppet, SMALL_OUTPUT, allow_small=True)
    assert not any("elbow" in m for m in messages(findings))
