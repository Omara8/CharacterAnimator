"""`puppet check`: is a puppet folder complete, consistent and sharp enough to use?"""

from pathlib import Path

import numpy as np
from PIL import Image
from pydantic import ValidationError

from characteranimator.config import OutputSettings
from characteranimator.core.finding import Finding
from characteranimator.puppet.geometry import figure_box, framing
from characteranimator.puppet.rig import Rig, load_rig
from characteranimator.puppet.skeleton import node_matrices

MIN_CANVAS = {"full": (896, 1200), "upper": (896, 896)}
COMFORTABLE_FACTOR = 2.0


def check_puppet(
    puppet_dir: Path, output: OutputSettings, *, allow_small: bool = False
) -> list[Finding]:
    """Every problem found, errors first. An empty list means the puppet is ready."""
    try:
        rig = load_rig(puppet_dir)
    except FileNotFoundError:
        return [Finding("error", "There is no rig.json in the puppet folder")]
    except ValidationError as error:
        return [
            Finding("error", f"rig.json: {'.'.join(str(p) for p in e['loc'])}: {e['msg']}")
            for e in error.errors()
        ]
    return check_rig(rig, puppet_dir, output, allow_small=allow_small)


def check_rig(
    rig: Rig, puppet_dir: Path, output: OutputSettings, *, allow_small: bool = False
) -> list[Finding]:
    """The same for a rig that is not saved yet; its pictures are in `puppet_dir`."""
    findings = _check_canvas(rig, allow_small)
    sizes, image_findings = _read_images(rig, puppet_dir)
    findings += image_findings
    if not image_findings or all(f.level == "warning" for f in image_findings):
        findings += _check_placement(rig, sizes)
        findings += _check_sharpness(rig, sizes, output)
        findings += _check_pose_overlaps(rig, sizes)
    findings += _check_joint_limits(rig)
    findings += _check_unused(rig)
    return sorted(findings, key=lambda f: f.level != "error")


def _check_canvas(rig: Rig, allow_small: bool) -> list[Finding]:
    width, height = rig.canvas.width, rig.canvas.height
    minimum = MIN_CANVAS[rig.body]
    if width >= minimum[0] and height >= minimum[1]:
        return []
    message = f"The canvas is {width} x {height}, below the minimum {minimum[0]} x {minimum[1]}"
    if allow_small:
        return [Finding("warning", message + " (allowed)")]
    return [Finding("error", message, "Use bigger source images, or check with --allow-small")]


def _read_images(rig: Rig, puppet_dir: Path) -> tuple[dict[str, tuple[int, int]], list[Finding]]:
    sizes: dict[str, tuple[int, int]] = {}
    findings: list[Finding] = []
    for name, sprite in rig.sprites.items():
        path = puppet_dir / sprite.image
        if not path.is_file():
            findings.append(
                Finding("error", f"Sprite '{name}': the picture {sprite.image} is missing")
            )
            continue
        with Image.open(path) as image:
            sizes[name] = image.size
            if "A" not in image.getbands() or np.asarray(image.getchannel("A")).min() == 255:
                findings.append(_opaque(name, sprite.image))
    return sizes, findings


def _opaque(name: str, image: str) -> Finding:
    return Finding(
        "error",
        f"Sprite '{name}': {image} has no transparency",
        "Remove its background first (characteranimator puppet key)",
    )


def _check_placement(rig: Rig, sizes: dict[str, tuple[int, int]]) -> list[Finding]:
    findings = []
    for name, (width, height) in sizes.items():
        sprite = rig.sprites[name]
        outside = (
            sprite.x < 0
            or sprite.y < 0
            or sprite.x + width > rig.canvas.width
            or sprite.y + height > rig.canvas.height
        )
        if outside:
            findings.append(Finding("warning", f"Sprite '{name}' reaches outside the canvas"))
    return findings


def _check_sharpness(
    rig: Rig, sizes: dict[str, tuple[int, int]], output: OutputSettings
) -> list[Finding]:
    """Compare the figure's height in the pictures (S) with how tall it is drawn (O)."""
    _, top, _, bottom = figure_box(rig, sizes)
    source = bottom - top
    drawn = framing(rig, output)[0] * output.height
    scale = drawn / source
    detail = (
        f"figure {source:.0f} px high in the pictures, drawn {drawn:.0f} px high (x{scale:.2f})"
    )
    if source < drawn:
        return [
            Finding(
                "warning",
                f"Not sharp enough for {output.width} x {output.height}: {detail}",
                "Use bigger pictures, or render at a smaller size",
            )
        ]
    if source < COMFORTABLE_FACTOR * drawn:
        return [Finding("warning", f"Sharp, but not generous for rotation and blending: {detail}")]
    return []


def _check_unused(rig: Rig) -> list[Finding]:
    used = set(rig.fixed)
    for expression in rig.expressions.values():
        used |= set(expression.heads.values())
    for hand in rig.hand_poses.values():
        used |= set(hand.values())
    if rig.blink_sprite:
        used.add(rig.blink_sprite)
    return [
        Finding("warning", f"Sprite '{name}' is never used by any pose")
        for name in rig.sprites
        if name not in used
    ]


HAND_INSET = 0.15
FOREARM_INSET = 0.3


def _corners(rig: Rig, sprite_name: str, size: tuple[int, int], matrix: np.ndarray, inset: float):
    """The four corners of a sprite after its node has moved, pulled in a little at every side."""
    sprite = rig.sprites[sprite_name]
    width, height = size
    box = np.array(
        [
            [sprite.x + inset * width, sprite.y + inset * height, 1],
            [sprite.x + (1 - inset) * width, sprite.y + inset * height, 1],
            [sprite.x + (1 - inset) * width, sprite.y + (1 - inset) * height, 1],
            [sprite.x + inset * width, sprite.y + (1 - inset) * height, 1],
        ]
    )
    return (box @ matrix.T)[:, :2]


def _overlap(a: np.ndarray, b: np.ndarray) -> bool:
    """Do two convex four-cornered shapes overlap? (Separating-axis test.)"""
    for shape in (a, b):
        for index in range(len(shape)):
            edge = shape[(index + 1) % len(shape)] - shape[index]
            axis = np.array([-edge[1], edge[0]])
            along_a, along_b = a @ axis, b @ axis
            if along_a.max() < along_b.min() or along_b.max() < along_a.min():
                return False
    return True


def _check_pose_overlaps(rig: Rig, sizes: dict[str, tuple[int, int]]) -> list[Finding]:
    """Warn when, in a pose, the two hands or the two forearms land on top of each other."""
    findings = []
    forearms = {
        side: [
            name
            for name in rig.fixed
            if rig.sprites[name].node == rig.roles.get(f"arm_lower_{side}")
        ]
        for side in ("L", "R")
    }
    for pose_name, pose in rig.poses.items():
        matrices = node_matrices(rig, pose.params)
        hands = {}
        for side, hand in (("L", pose.hand_L), ("R", pose.hand_R)):
            if hand is not None:
                sprite = rig.hand_poses[hand][side]
                hands[side] = _corners(
                    rig, sprite, sizes[sprite], matrices[rig.sprites[sprite].node], HAND_INSET
                )
        if len(hands) == 2 and _overlap(hands["L"], hands["R"]):
            findings.append(Finding("warning", f"In pose '{pose_name}' the two hands overlap"))
        if forearms["L"] and forearms["R"]:
            left, right = forearms["L"][0], forearms["R"][0]
            shapes = [
                _corners(rig, n, sizes[n], matrices[rig.sprites[n].node], FOREARM_INSET)
                for n in (left, right)
            ]
            if _overlap(*shapes):
                findings.append(
                    Finding("warning", f"In pose '{pose_name}' the two forearms overlap")
                )
    return findings


MAX_ELBOW_BEND = 150


def _check_joint_limits(rig: Rig) -> list[Finding]:
    """An elbow only bends one way, up to about 150 degrees. Warn when its range allows more."""
    findings = []
    for side in ("L", "R"):
        node = rig.roles.get(f"arm_lower_{side}")
        for name, parameter in rig.parameters.items():
            if parameter.node != node or parameter.type != "rotate":
                continue
            low, high = parameter.range
            if low < 0:
                findings.append(
                    Finding(
                        "warning",
                        f"Parameter '{name}' lets the elbow bend backwards (its range starts at "
                        f"{low:g}). A human elbow cannot",
                        "Start the range at 0",
                    )
                )
            if high > MAX_ELBOW_BEND:
                findings.append(
                    Finding(
                        "warning",
                        f"Parameter '{name}' lets the elbow bend to {high:g} degrees, more than "
                        f"the {MAX_ELBOW_BEND} a human elbow reaches",
                        f"End the range at {MAX_ELBOW_BEND} or less",
                    )
                )
    return findings
