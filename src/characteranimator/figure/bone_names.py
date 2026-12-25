"""Recognises a person's bones by name, whatever the tool that made the rig called them."""

import re

FINGERS = ("Index", "Middle", "Ring", "Little")
MIDDLE_BONES = ("Hips", "Spine", "Chest", "UpperChest", "Neck", "Head", "Jaw")
SIDE_BONES = (
    *("Shoulder", "UpperArm", "UpperArmTwist", "LowerArm", "LowerArmTwist", "Hand"),
    *("UpperLeg", "LowerLeg", "Foot", "Toes", "Eye"),
    *(f"{finger}{i}" for finger in (*FINGERS, "Thumb") for i in (1, 2, 3)),
)
# Other tools' names, lower case with no separators and the side removed.
OTHER_NAMES = {
    "Hips": ("hip", "pelvis"),
    "Chest": ("spine1",),
    "UpperChest": ("spine2",),
    "Neck": ("neck1", "neck01", "necktwist01", "necklower"),
    "Jaw": ("jawroot", "lowerjaw", "jawbone"),
    "Shoulder": ("clavicle", "collarbone", "collar"),
    "UpperArm": ("arm", "shldrbend", "shldr"),
    "UpperArmTwist": ("upperarmtwist01", "upperarmtwist1", "shldrtwist", "armtwist"),
    "LowerArm": ("forearm", "forearmbend", "elbow"),
    "LowerArmTwist": ("lowerarmtwist01", "lowerarmtwist1", "forearmtwist", "forearmtwist01"),
    "Hand": ("wrist",),
    "UpperLeg": ("upleg", "thigh", "thighbend", "hip"),
    "LowerLeg": ("leg", "shin", "calf", "knee"),
    "Foot": ("ankle",),
    "Toes": ("toebase", "toe", "ball"),
    "Eye": ("faceeye", "eyeball"),
}
# 3ds Max counts fingers: Finger0, Finger01, Finger02 is the thumb, Finger1, Finger11 ... the index.
COUNTED_FINGERS = {
    f"finger{number}{joint}": f"{finger}{place}"
    for number, finger in enumerate(("Thumb", *FINGERS))
    for place, joint in enumerate(("", "1", "2"), start=1)
}
RIGIFY_SPINE = {"spine": "Hips", "spine.001": "Spine", "spine.004": "Neck", "spine.006": "Head"}
PREFIXES = re.compile(
    r"(?i)^(?:.*[:|]|mixamorig\d*_?|J_(?:Bip|Adj)_(?:C_)?|(?:ValveBiped\.)?Bip\d+[ _]|CC_Base_)"
)
VRM_JOINTS = {"Metacarpal": "1", "Proximal": "1", "Intermediate": "2", "Distal": "3"}
VRM_1_THUMB = {"ThumbMetacarpal": "Thumb1", "ThumbProximal": "Thumb2", "ThumbDistal": "Thumb3"}


def _table(bones: tuple[str, ...]) -> dict[str, str]:
    return {key: bone for bone in bones for key in (bone.lower(), *OTHER_NAMES.get(bone, ()))}


MIDDLE_TABLE = _table(MIDDLE_BONES)
SIDE_TABLE = _table(SIDE_BONES) | COUNTED_FINGERS


def _split_side(text: str) -> tuple[str, str]:
    """("Left", "UpperArm") from LeftUpperArm, upper_arm.L, L_UpperArm or lUpperArm."""
    found = re.search(r"(?i)left|right", text)
    if found:
        return found.group().capitalize(), text[: found.start()] + text[found.end() :]
    found = re.search(r"(?i)(?:^|[._ -])([lr])(?:[._ -]|$)", text) or re.match(
        r"([lr])(?=[A-Z])", text
    )
    if found:
        side = {"l": "Left", "r": "Right"}[found.group(1).lower()]
        return side, f"{text[: found.start()]}.{text[found.end() :]}"
    return "", text


def _key(text: str) -> str:
    key = re.sub(r"[^a-z0-9]", "", text.lower())
    key = re.sub(r"^(?:hand|f)(?=thumb|index|middle|ring|pinky|little)", "", key)
    key = key.replace("pinky", "little")
    return re.sub(r"^(thumb|index|middle|ring|little)0([123])$", r"\1\2", key)


def canonical_name(name: str) -> str | None:
    """Our name for a bone, or None when it is not part of a person's skeleton."""
    if name.startswith("DEF-spine"):
        return RIGIFY_SPINE.get(name.removeprefix("DEF-"))
    text = PREFIXES.sub("", name).removeprefix("DEF-")
    side, rest = _split_side(text)
    table = SIDE_TABLE if side else MIDDLE_TABLE
    copy_number = re.compile(r"[._]\d{3}$")  # Blender adds .001 to copies
    bone = table.get(_key(rest)) or table.get(_key(copy_number.sub("", rest)))
    return side + bone if bone else None


def _vrm_title(name: str) -> str:
    title = name[0].upper() + name[1:]
    for joint, number in VRM_JOINTS.items():
        title = title.replace(joint, number)
    return title


def vrm_bones(gltf: dict) -> dict[int, str]:
    """VRM files list which node is which bone: node -> our name."""
    extensions = gltf.get("extensions", {})
    if "VRMC_vrm" in extensions:
        listed = extensions["VRMC_vrm"]["humanoid"]["humanBones"]
        names = {bone["node"]: _vrm_title(name) for name, bone in listed.items()}
        for side in ("left", "right"):
            for theirs, ours in VRM_1_THUMB.items():
                if side + theirs in listed:
                    names[listed[side + theirs]["node"]] = side.capitalize() + ours
        return names
    if "VRM" in extensions:
        bones = extensions["VRM"]["humanoid"]["humanBones"]
        return {b["node"]: _vrm_title(b["bone"]) for b in bones}
    return {}
