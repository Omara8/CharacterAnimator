"""Reads a GLB file: the meshes, face shapes, bones and pictures of a 3D character."""

import base64
import json
import struct
from pathlib import Path
from typing import BinaryIO

import numpy as np

GLB_MAGIC = b"glTF"
NUMBER_TYPES = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}
COMPONENTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
UNSUPPORTED = ("KHR_draco_mesh_compression", "EXT_meshopt_compression", "KHR_texture_basisu")


class ModelError(Exception):
    """The 3D model cannot be used. The message says why, the fix says what to change."""

    def __init__(self, message: str, fix: str = ""):
        super().__init__(message)
        self.fix = fix


def _description(file: BinaryIO, name: str) -> dict:
    """The first part of a file: what is in it. Leaves off where the numbers begin."""
    head = file.read(20)
    if len(head) < 20 or head[:4] != GLB_MAGIC:
        raise ModelError(f"{name} is not a GLB file", "Export the model as .glb")
    description = json.loads(file.read(struct.unpack("<I", head[12:16])[0]))
    file.read(8)
    return description


def read_description(path: Path) -> dict:
    """What is in a file, without reading its large parts."""
    with path.open("rb") as file:
        return _description(file, path.name)


class Glb:
    def __init__(self, path: Path):
        self.path = Path(path)
        with self.path.open("rb") as file:
            self.json = _description(file, self.path.name)
            self._binary = memoryview(file.read())
        packed = [e for e in self.json.get("extensionsRequired", []) if e in UNSUPPORTED]
        if packed:
            raise ModelError(
                f"{self.path.name} is compressed in a way that cannot be read: {', '.join(packed)}",
                "Export the model again without mesh or texture compression",
            )

    def view(self, index: int) -> tuple[memoryview, int | None]:
        view = self.json["bufferViews"][index]
        start = view.get("byteOffset", 0)
        return self._binary[start : start + view["byteLength"]], view.get("byteStride")

    def _numbers(self, view: int, offset: int, kind: int, width: int, count: int) -> np.ndarray:
        data, stride = self.view(view)
        dtype = np.dtype(NUMBER_TYPES[kind])
        row = dtype.itemsize * width
        if stride and stride != row:
            rows = np.ndarray((count, row), "u1", data, offset, (stride, 1))
            return np.frombuffer(rows.tobytes(), dtype).reshape(count, width)
        return np.frombuffer(data, dtype, count * width, offset).reshape(count, width)

    def accessor(self, index: int) -> np.ndarray:
        spec = self.json["accessors"][index]
        width, count, kind = COMPONENTS[spec["type"]], spec["count"], spec["componentType"]
        if "bufferView" in spec:
            offset = spec.get("byteOffset", 0)
            values = self._numbers(spec["bufferView"], offset, kind, width, count).copy()
        else:
            values = np.zeros((count, width), NUMBER_TYPES[kind])
        if "sparse" in spec:
            sparse = spec["sparse"]
            where, what = sparse["indices"], sparse["values"]
            rows = self._numbers(
                where["bufferView"],
                where.get("byteOffset", 0),
                where["componentType"],
                1,
                sparse["count"],
            )[:, 0]
            values[rows] = self._numbers(
                what["bufferView"], what.get("byteOffset", 0), kind, width, sparse["count"]
            )
        if spec.get("normalized"):
            return np.maximum(values / np.iinfo(values.dtype).max, -1.0)
        return values

    def image_bytes(self, texture: int) -> bytes:
        entry = self.json["textures"][texture]
        webp = entry.get("extensions", {}).get("EXT_texture_webp", {})
        image = self.json["images"][webp.get("source", entry.get("source"))]
        if "bufferView" in image:
            return bytes(self.view(image["bufferView"])[0])
        head, _, body = image.get("uri", "").partition(";base64,")
        if head.startswith("data:"):
            return base64.b64decode(body)
        raise ModelError(
            f"{self.path.name} keeps its pictures in separate files",
            "Export it as one .glb file with the textures inside",
        )
