"""A tiny made-up puppet of coloured rectangles."""

import json
from pathlib import Path

from PIL import Image

CANVAS = (200, 300)

COLORS = {
    "torso": (40, 80, 200, 255),
    "cape": (200, 40, 40, 255),
    "head_closed": (60, 180, 60, 255),
    "head_open": (60, 180, 60, 255),
    "alt_closed": (220, 200, 40, 255),
    "alt_open": (220, 200, 40, 255),
    "blink": (10, 10, 10, 255),
    "arm_upper_L": (230, 140, 30, 255),
    "forearm_L": (200, 110, 20, 255),
    "hand_open_L": (250, 220, 180, 255),
    "hand_fist_L": (160, 100, 80, 255),
}

# Each head picture has its own mouth: white lips when closed, a black opening when open.
MOUTH_BOX = (15, 40, 30, 15)  # x, y, w, h inside a head picture
MOUTHS = {
    "head_closed": (255, 255, 255, 255),
    "head_open": (0, 0, 0, 255),
    "alt_closed": (255, 255, 255, 255),
    "alt_open": (0, 0, 0, 255),
}

# name -> (x, y, w, h, node, z)
SPRITES = {
    "cape": (40, 90, 120, 180, "back", 10),
    "torso": (60, 100, 80, 190, "torso", 20),
    "forearm_L": (40, 160, 20, 60, "arm_lower_L", 30),
    "arm_upper_L": (40, 100, 20, 60, "arm_upper_L", 40),
    "hand_open_L": (38, 220, 24, 20, "hand_L", 45),
    "hand_fist_L": (38, 220, 24, 20, "hand_L", 45),
    "head_closed": (70, 20, 60, 70, "head", 50),
    "head_open": (70, 20, 60, 70, "head", 50),
    "alt_closed": (70, 20, 60, 70, "head", 50),
    "alt_open": (70, 20, 60, 70, "head", 50),
    "blink": (80, 40, 40, 8, "head", 52),
}


def make_synthetic_puppet(folder: Path, scale: int = 1) -> Path:
    """`scale` makes the canvas and everything on it that many times larger."""
    folder.mkdir(parents=True, exist_ok=True)
    sprites = {}
    for name, (x, y, w, h, node, z) in SPRITES.items():
        image = Image.new("RGBA", (w * scale, h * scale), COLORS[name])
        image.putpixel((0, 0), (0, 0, 0, 0))  # a real part is never fully opaque
        if name in MOUTHS:
            left, top, width, height = (side * scale for side in MOUTH_BOX)
            image.paste(MOUTHS[name], (left, top, left + width, top + height))
        image.save(folder / f"{name}.png")
        sprites[name] = {"image": f"{name}.png", "x": x * scale, "y": y * scale}
        sprites[name] |= {"node": node, "z": z}
    sprites["cape"]["mesh"] = [4, 8]
    rig = {
        "canvas": {"width": CANVAS[0] * scale, "height": CANVAS[1] * scale},
        "roles": {
            "head": "head",
            "torso": "torso",
            "back_layer": "back",
            "arm_upper_L": "arm_upper_L",
            "arm_lower_L": "arm_lower_L",
            "hand_L": "hand_L",
        },
        "nodes": {
            "back": {"parent": None, "pivot": [100, 100]},
            "torso": {"parent": None, "pivot": [100, 290]},
            "head": {"parent": "torso", "pivot": [100, 90]},
            "arm_upper_L": {"parent": "torso", "pivot": [50, 105]},
            "arm_lower_L": {"parent": "arm_upper_L", "pivot": [50, 160]},
            "hand_L": {"parent": "arm_lower_L", "pivot": [50, 220]},
        },
        "sprites": sprites,
        "fixed": ["cape", "torso", "forearm_L", "arm_upper_L"],
        "parameters": {
            "head_tilt": {"node": "head", "type": "rotate", "range": [-10, 10]},
            "head_y": {"node": "head", "type": "translate_y", "range": [-10, 10]},
            "breath": {"node": "torso", "type": "scale_y", "range": [0.98, 1.03], "default": 1.0},
            "arm_L_shoulder": {"node": "arm_upper_L", "type": "rotate", "range": [-90, 90]},
            "cape_sway": {"node": "back", "type": "sway", "range": [-30, 30]},
        },
        "expressions": {
            "base": {
                "heads": {"closed": "head_closed", "open": "head_open"},
            },
            "alt": {"heads": {"closed": "alt_closed", "open": "alt_open"}},
        },
        "hand_poses": {
            "open": {"L": "hand_open_L"},
            "fist": {"L": "hand_fist_L"},
        },
        "poses": {
            "base": {"expression": "base", "hand_L": "open"},
            "wave": {
                "expression": "alt",
                "hand_L": "fist",
                "params": {"arm_L_shoulder": 30, "head_tilt": 5},
            },
        },
        "blink_sprite": "blink",
    }
    for node in rig["nodes"].values():
        node["pivot"] = [place * scale for place in node["pivot"]]
    (folder / "rig.json").write_text(json.dumps(rig, indent=2), encoding="utf-8")
    return folder


ARM_PARTS = ("arm_upper_L", "arm_lower_L", "hand_L")


def make_synthetic_bust(folder: Path) -> Path:
    """The synthetic puppet cut off at the shoulders: no arms, no hands, no cape."""
    make_synthetic_puppet(folder)
    rig = json.loads((folder / "rig.json").read_text(encoding="utf-8"))
    rig["body"] = "upper"
    for part in ARM_PARTS:
        del rig["roles"][part]
        del rig["nodes"][part]
    del rig["roles"]["back_layer"]
    del rig["nodes"]["back"]
    gone = {"cape", "forearm_L", "arm_upper_L", "hand_open_L", "hand_fist_L"}
    rig["sprites"] = {name: s for name, s in rig["sprites"].items() if name not in gone}
    rig["fixed"] = ["torso"]
    rig["parameters"] = {
        name: p
        for name, p in rig["parameters"].items()
        if name in ("head_tilt", "head_y", "breath")
    }
    rig["hand_poses"] = {}
    rig["poses"] = {
        "base": {"expression": "base"},
        "wave": {"expression": "alt", "params": {"head_tilt": 5}},
    }
    (folder / "rig.json").write_text(json.dumps(rig, indent=2), encoding="utf-8")
    return folder


def minimal_rig_dict() -> dict:
    """The smallest valid puppet: a torso, one head with a closed and an open mouth state."""
    return {
        "canvas": {"width": 10, "height": 10},
        "roles": {"head": "head", "torso": "torso"},
        "nodes": {
            "torso": {"parent": None, "pivot": [5, 10]},
            "head": {"parent": "torso", "pivot": [5, 5]},
        },
        "sprites": {
            "torso": {"image": "t.png", "x": 0, "y": 5, "node": "torso", "z": 1},
            "head_closed": {"image": "c.png", "x": 0, "y": 0, "node": "head", "z": 2},
            "head_open": {"image": "o.png", "x": 0, "y": 0, "node": "head", "z": 2},
        },
        "fixed": ["torso"],
        "parameters": {},
        "expressions": {"base": {"heads": {"closed": "head_closed", "open": "head_open"}}},
        "poses": {"base": {"expression": "base"}},
    }
