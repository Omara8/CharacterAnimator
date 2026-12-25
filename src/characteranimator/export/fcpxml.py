"""Writes `timeline.fcpxml`: the avatar video and the voice already placed on their tracks."""

import xml.etree.ElementTree as ET
from pathlib import Path

HEADER = '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'


def build_fcpxml(
    *,
    name: str,
    avatar: Path,
    voice: Path,
    fps: int,
    width: int,
    height: int,
    frames: int,
    audio_rate: int,
) -> str:
    """FCPXML 1.9 with this layout:

    - V1: an empty gap (for the user's own footage, which goes under the avatar)
    - V2: `avatar.mov`, transparent, so whatever is on V1 shows through behind it
    - A1: `voice.wav`

    Both clips start at 0 and last `frames` frames, so voice and avatar stay in sync.
    """
    duration = f"{frames}/{fps}s"
    root = ET.Element("fcpxml", version="1.9")
    resources = ET.SubElement(root, "resources")
    ET.SubElement(
        resources,
        "format",
        id="r1",
        name=f"CharacterAnimator {width}x{height} {fps}p",
        frameDuration=f"1/{fps}s",
        width=str(width),
        height=str(height),
        colorSpace="1-1-1 (Rec. 709)",
    )
    video = ET.SubElement(
        resources,
        "asset",
        id="r2",
        name="avatar",
        start="0s",
        duration=duration,
        hasVideo="1",
        format="r1",
        videoSources="1",
    )
    ET.SubElement(video, "media-rep", kind="original-media", src=avatar.resolve().as_uri())
    audio = ET.SubElement(
        resources,
        "asset",
        id="r3",
        name="voice",
        start="0s",
        duration=duration,
        hasAudio="1",
        audioSources="1",
        audioChannels="1",
        audioRate=str(audio_rate),
    )
    ET.SubElement(audio, "media-rep", kind="original-media", src=voice.resolve().as_uri())
    event = ET.SubElement(ET.SubElement(root, "library"), "event", name="CharacterAnimator")
    project = ET.SubElement(event, "project", name=name)
    sequence = ET.SubElement(
        project,
        "sequence",
        format="r1",
        duration=duration,
        tcStart="0s",
        tcFormat="NDF",
        audioLayout="stereo",
        audioRate="48k",
    )
    gap = ET.SubElement(
        ET.SubElement(sequence, "spine"),
        "gap",
        name="V1 (empty, for your footage)",
        offset="0s",
        start="0s",
        duration=duration,
    )
    clip = {"offset": "0s", "start": "0s", "duration": duration}
    ET.SubElement(gap, "asset-clip", name="avatar", ref="r2", lane="1", format="r1", **clip)
    ET.SubElement(
        gap, "asset-clip", name="voice", ref="r3", lane="-1", audioRole="dialogue", **clip
    )
    ET.indent(root, space="  ")
    return HEADER + ET.tostring(root, encoding="unicode") + "\n"
