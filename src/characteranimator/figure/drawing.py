"""Draws a 3D character on the graphics card, lit and with soft shadows, wherever it is told to."""

import io

import moderngl
import numpy as np
from PIL import Image

from characteranimator.figure.character import Character
from characteranimator.figure.face_points import FacePoints
from characteranimator.figure.glb import Glb
from characteranimator.figure.gpu_things import Belongings, column_major, shader
from characteranimator.figure.maths import look_at, perspective, unit
from characteranimator.figure.meshes import Part
from characteranimator.figure.packed_parts import POINT_LAYOUT, POINT_VALUES, PackedParts
from characteranimator.figure.performance_file import FrameState

FINE_SHADOW = 4096  # points along each side of the shadow picture
KEY_DIRECTION = unit(np.array([-0.55, 0.75, 1.0]))
SHADOW_REACH = 1.15  # half the width of the area the shadow covers, metres
SHADOW_DEPTH = 2.6
BODY_MIDDLE = 0.92
BASE_UNIT, GLOW_UNIT, RELIEF_UNIT, SHADOW_UNIT = range(4)
BONES_UNIT, FACE_POSITION_UNIT, FACE_NORMAL_UNIT = range(4, 7)
# The block `Surface` of figure.frag. Any card accepts blocks that begin at multiples of 256 bytes.
SURFACE = np.dtype(
    {
        "names": [
            *("base_color", "gloss", "rim", "ambient"),
            *("has_base", "has_glow", "unlit", "cutout", "relief"),
        ],
        "formats": ["4f4", "f4", "f4", "f4", "i4", "i4", "i4", "i4", "f4"],
        "offsets": [0, 16, 20, 24, 28, 32, 36, 40, 44],
        "itemsize": 256,
    }
)


def camera_view(state: FrameState, aspect: float) -> np.ndarray:
    return perspective(state.lens, aspect, 0.1, 40) @ look_at(state.eye, state.target)


class FigureDrawing:
    """`prepare` once for each frame, then `draw` into the framebuffer in use."""

    def __init__(self, gpu: moderngl.Context, character: Character, shadow_size: int = FINE_SHADOW):
        self._gpu, self._own = gpu, Belongings()
        keep = self._own.keep
        packed = PackedParts(character.parts)
        self._parts, self._cut_out_casters = packed.parts, packed.cut_out_casters
        self._solid_corners = packed.solid_corners
        self._face_points = keep(FacePoints(gpu, packed.shaped))
        self._figure = keep(gpu.program(shader("figure.vert"), shader("figure.frag")))
        self._shadow = keep(gpu.program(shader("figure.vert"), shader("shadow.frag")))
        points = keep(gpu.buffer(packed.points))
        triangles = keep(gpu.buffer(packed.triangles))
        content = [(points, POINT_LAYOUT, *POINT_VALUES)]
        self._figure_points, self._shadow_points = (
            keep(gpu.vertex_array(program, content, triangles, skip_errors=True))
            for program in (self._figure, self._shadow)
        )
        self._surfaces = keep(gpu.buffer(_surfaces(character.parts)))
        self._textures = self._load_textures(character.glb)
        self._bones = keep(gpu.texture((3, len(character.skeleton)), 4, dtype="f4"))
        self._bones.filter = (moderngl.NEAREST, moderngl.NEAREST)
        self._shadow_map = keep(gpu.depth_texture((shadow_size, shadow_size)))
        self._shadow_map.compare_func = "<="
        self._shadow_map.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self._shadow_target = keep(gpu.framebuffer(depth_attachment=self._shadow_map))
        self._light = np.eye(4)
        self._set_up_programs(packed.shaped_points)

    def _set_up_programs(self, face_points: int) -> None:
        for program in (self._figure, self._shadow):
            program["base_map"].value = BASE_UNIT
            program["bones"].value = BONES_UNIT
            program["face_position"].value = FACE_POSITION_UNIT
            program["face_points"].value = face_points
        self._figure["glow_map"].value = GLOW_UNIT
        self._figure["relief_map"].value = RELIEF_UNIT
        self._figure["face_normal"].value = FACE_NORMAL_UNIT

    def _load_textures(self, glb: Glb) -> dict[int, moderngl.Texture]:
        paints = [part.paint for part in self._parts]
        used = {
            n
            for paint in paints
            for n in (paint.base_texture, paint.glow_texture, paint.relief_texture)
        }
        return {n: self._own.keep(_texture(self._gpu, glb.image_bytes(n))) for n in used - {None}}

    def prepare(self, state: FrameState) -> None:
        """Works out the face, the pose and the shadow."""
        self._face_points.update(state.shapes)
        self._bones.write(state.bones.astype("f4"))
        self._light = _light(state.root)
        self._bones.use(BONES_UNIT)
        self._face_points.use(FACE_POSITION_UNIT, FACE_NORMAL_UNIT)
        self._draw_shadow()

    def _draw_shadow(self) -> None:
        self._shadow_target.use()
        self._shadow_target.clear()
        self._gpu.enable_only(moderngl.DEPTH_TEST)
        self._shadow["view_projection"].write(column_major(self._light))
        if self._solid_corners:
            self._shadow["cutout"].value = False
            self._shadow_points.render(vertices=self._solid_corners)
        self._shadow["cutout"].value = True
        for part in self._cut_out_casters:
            self._textures[part.paint.base_texture].use(BASE_UNIT)
            self._shadow_points.render(vertices=part.corners, first=part.first)

    def light_up(self, program: moderngl.Program) -> None:
        """Lets a program see where the light falls: its `light` and `shadow_map`."""
        self._shadow_map.use(SHADOW_UNIT)
        program["light"].write(column_major(self._light))
        program["shadow_map"].value = SHADOW_UNIT

    def draw(self, state: FrameState, view: np.ndarray, front_face: str) -> None:
        """`front_face` is "ccw", or "cw" for a view that is upside down."""
        gpu = self._gpu
        self._figure["view_projection"].write(column_major(view))
        self._figure["eye"].value = tuple(map(float, state.eye))
        self.light_up(self._figure)
        gpu.front_face = front_face
        for number, part in enumerate(self._parts):
            paint = part.paint
            if paint.base_texture is not None:
                self._textures[paint.base_texture].use(BASE_UNIT)
            if paint.glow_texture is not None:
                self._textures[paint.glow_texture].use(GLOW_UNIT)
            if paint.relief_texture is not None:
                self._textures[paint.relief_texture].use(RELIEF_UNIT)
            self._surfaces.bind_to_uniform_block(0, number * SURFACE.itemsize, SURFACE.itemsize)
            hidden_backs = moderngl.NOTHING if paint.double_sided else moderngl.CULL_FACE
            gpu.enable_only(moderngl.DEPTH_TEST | hidden_backs)
            self._figure_points.render(vertices=part.corners, first=part.first)

    def release(self) -> None:
        self._own.release()


def _light(root: np.ndarray) -> np.ndarray:
    middle = np.array([root[0], BODY_MIDDLE, root[2]])
    view = look_at(middle + KEY_DIRECTION * 3, middle)
    box = np.diag([1 / SHADOW_REACH, 1 / SHADOW_REACH, -1 / SHADOW_DEPTH, 1.0])
    box[2, 3] = -3 / SHADOW_DEPTH
    return box @ view


def _surfaces(parts: list[Part]) -> np.ndarray:
    surfaces = np.zeros(len(parts), SURFACE)
    for surface, part in zip(surfaces, parts, strict=True):
        paint, finish = part.paint, part.finish
        surface["base_color"] = paint.base_color
        for name in ("gloss", "rim", "ambient"):
            surface[name] = getattr(finish, name)
        surface["has_base"] = paint.base_texture is not None
        surface["has_glow"] = paint.glow_texture is not None
        surface["unlit"], surface["cutout"] = paint.unlit, paint.cutout
        surface["relief"] = 0.0 if paint.relief_texture is None else paint.relief_depth
    return surfaces


def _texture(gpu: moderngl.Context, image: bytes) -> moderngl.Texture:
    picture = Image.open(io.BytesIO(image)).convert("RGBA")
    texture = gpu.texture(picture.size, 4, picture.tobytes())
    texture.build_mipmaps()
    texture.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
    texture.anisotropy = 8.0
    return texture
