"""Draws the puppet on the GPU: one frame in, straight-alpha RGBA bytes out."""

from dataclasses import dataclass
from pathlib import Path

import moderngl
import numpy as np
from PIL import Image

from characteranimator.config import OutputSettings
from characteranimator.core.graphics import samples
from characteranimator.puppet.curves import FrameState
from characteranimator.puppet.geometry import figure_box, framing
from characteranimator.puppet.rig import Expression, Rig, expression_levels, nearest_state
from characteranimator.puppet.skeleton import node_matrices, sway_amounts

SAMPLES = 4
ANISOTROPY = 8.0

SPRITE_VERTEX = """
#version 330
in vec2 in_pos;
in vec2 in_uv;
uniform mat3 u_matrix;
uniform float u_sway;
uniform vec2 u_sway_box;
out vec2 v_uv;
void main() {
    vec2 p = in_pos;
    float t = clamp((p.y - u_sway_box.x) / u_sway_box.y, 0.0, 1.0);
    p.x += u_sway * t * t;
    vec3 q = u_matrix * vec3(p, 1.0);
    gl_Position = vec4(q.xy, 0.0, 1.0);
    v_uv = in_uv;
}
"""

SPRITE_FRAGMENT = """
#version 330
uniform sampler2D u_a;
uniform sampler2D u_b;
uniform float u_mix;
uniform float u_opacity;
uniform float u_tint;
in vec2 v_uv;
out vec4 f_color;
void main() {
    vec4 c = mix(texture(u_a, v_uv), texture(u_b, v_uv), u_mix);
    c.rgb *= u_tint;
    f_color = c * u_opacity;
}
"""

FINAL_VERTEX = """
#version 330
in vec2 in_pos;
out vec2 v_uv;
void main() {
    gl_Position = vec4(in_pos, 0.0, 1.0);
    v_uv = vec2(in_pos.x * 0.5 + 0.5, 1.0 - (in_pos.y * 0.5 + 0.5));
}
"""

FINAL_FRAGMENT = """
#version 330
uniform sampler2D u_image;
in vec2 v_uv;
out vec4 f_color;
void main() {
    vec4 c = texture(u_image, v_uv);
    f_color = vec4(c.a > 0.0 ? c.rgb / c.a : vec3(0.0), c.a);
}
"""


@dataclass(frozen=True)
class DrawCall:
    first: str
    second: str
    mix: float
    opacity: float


class PuppetRenderer:
    """Loads a puppet's pictures onto the GPU once, then draws frames from `FrameState`s."""

    def __init__(
        self,
        context: moderngl.Context,
        puppet_dir: Path,
        rig: Rig,
        settings: OutputSettings,
    ):
        self.context = context
        self.rig = rig
        self.width, self.height = settings.width, settings.height
        self._textures: dict[str, moderngl.Texture] = {}
        self._sizes: dict[str, tuple[int, int]] = {}
        for name, sprite in rig.sprites.items():
            self._load_sprite(name, puppet_dir / sprite.image)
        self._sprite_program = context.program(
            vertex_shader=SPRITE_VERTEX, fragment_shader=SPRITE_FRAGMENT
        )
        self._buffers: list[moderngl.Buffer] = []
        self._arrays = {name: self._build_array(name) for name in rig.sprites}
        self._final_program = context.program(
            vertex_shader=FINAL_VERTEX, fragment_shader=FINAL_FRAGMENT
        )
        corners = np.array([-1, -1, 1, -1, -1, 1, 1, 1], dtype="f4")
        corner_buffer = context.buffer(corners)
        self._buffers.append(corner_buffer)
        self._final_array = context.vertex_array(
            self._final_program, [(corner_buffer, "2f", "in_pos")]
        )
        self._msaa_buffer = context.renderbuffer(
            (self.width, self.height), samples=samples(context, SAMPLES)
        )
        self._msaa = context.framebuffer(color_attachments=[self._msaa_buffer])
        self._resolved_texture = context.texture((self.width, self.height), 4)
        self._resolved = context.framebuffer(color_attachments=[self._resolved_texture])
        self._output_texture = context.texture((self.width, self.height), 4)
        self._output = context.framebuffer(color_attachments=[self._output_texture])
        self._scale, self._offset = self._placement(settings)

    # --- loading ---------------------------------------------------------------------------

    def _load_sprite(self, name: str, path: Path) -> None:
        image = np.asarray(Image.open(path).convert("RGBA"))
        alpha = image[:, :, 3:4].astype(np.uint16)
        premultiplied = image.copy()
        premultiplied[:, :, :3] = (image[:, :, :3].astype(np.uint16) * alpha + 127) // 255
        height, width = image.shape[:2]
        texture = self.context.texture((width, height), 4, premultiplied.tobytes())
        texture.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
        texture.repeat_x = texture.repeat_y = False
        texture.anisotropy = ANISOTROPY
        texture.build_mipmaps()
        self._textures[name] = texture
        self._sizes[name] = (width, height)

    def _build_array(self, name: str) -> moderngl.VertexArray:
        sprite = self.rig.sprites[name]
        width, height = self._sizes[name]
        columns, rows = sprite.mesh or (1, 1)
        vertices = []
        for row in range(rows + 1):
            for column in range(columns + 1):
                u, v = column / columns, row / rows
                vertices.extend((sprite.x + width * u, sprite.y + height * v, u, v))
        indices = []
        for row in range(rows):
            for column in range(columns):
                a = row * (columns + 1) + column
                b, c, d = a + 1, a + columns + 1, a + columns + 2
                indices.extend((a, b, c, b, d, c))
        vertex_buffer = self.context.buffer(np.array(vertices, dtype="f4"))
        index_buffer = self.context.buffer(np.array(indices, dtype="i4"))
        self._buffers += [vertex_buffer, index_buffer]
        return self.context.vertex_array(
            self._sprite_program, [(vertex_buffer, "2f 2f", "in_pos", "in_uv")], index_buffer
        )

    def _placement(self, settings: OutputSettings) -> tuple[float, tuple[float, float]]:
        """Scale and offset that put the figure at a constant height, bottom centre anchored."""
        left, top, right, bottom = figure_box(self.rig, self._sizes)
        character_height, bottom_margin = framing(self.rig, settings)
        scale = character_height * self.height / (bottom - top)
        centre_x = (left + right) / 2
        offset_x = settings.anchor_x * self.width - centre_x * scale
        offset_y = (1 - bottom_margin) * self.height - bottom * scale
        return scale, (offset_x, offset_y)

    # --- drawing ---------------------------------------------------------------------------

    def draw_list(self, state: FrameState) -> list[DrawCall]:
        """What to draw for a frame, back to front."""
        rig = self.rig
        calls = [DrawCall(name, name, 0.0, 1.0) for name in rig.fixed]
        start, end = rig.expressions[state.expression_from], rig.expressions[state.expression_to]
        mix = state.expression_mix if state.expression_to != state.expression_from else 0.0
        calls.append(
            DrawCall(
                self._head(start, state.mouth_open), self._head(end, state.mouth_open), mix, 1.0
            )
        )
        for hand, side in ((state.hand_L, "L"), (state.hand_R, "R")):
            if hand is not None:
                first, second, hand_mix = hand
                calls.append(
                    DrawCall(
                        rig.hand_poses[first][side], rig.hand_poses[second][side], hand_mix, 1.0
                    )
                )
        if rig.blink_sprite and state.blink > 0:
            calls.append(DrawCall(rig.blink_sprite, rig.blink_sprite, 0.0, state.blink))
        return sorted(calls, key=lambda call: rig.sprites[call.first].z)

    def _head(self, expression: Expression, mouth_open: float) -> str:
        """The one head picture whose mouth state is nearest `mouth_open` (never a blend)."""
        levels = expression_levels(expression, self.rig.mouth_values)
        return expression.heads[nearest_state(levels, mouth_open)]

    def render(self, state: FrameState, only_nodes: set[str] | None = None) -> bytes:
        """Draw one frame. `only_nodes` limits the drawing to sprites on those nodes."""
        context = self.context
        matrices = node_matrices(self.rig, state.params)
        sways = sway_amounts(self.rig, state.params)
        self._msaa.use()
        self._msaa.clear(0.0, 0.0, 0.0, 0.0)
        context.enable(moderngl.BLEND)
        context.blend_func = moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA
        for call in self.draw_list(state):
            sprite = self.rig.sprites[call.first]
            if only_nodes is not None and sprite.node not in only_nodes:
                continue
            self._draw(call, matrices[sprite.node], sways[sprite.node])
        context.disable(moderngl.BLEND)
        context.copy_framebuffer(self._resolved, self._msaa)
        self._output.use()
        self._resolved_texture.use(0)
        self._final_program["u_image"] = 0
        self._final_array.render(moderngl.TRIANGLE_STRIP)
        return self._output.read(components=4)

    def _draw(self, call: DrawCall, node_matrix: np.ndarray, sway: float) -> None:
        program = self._sprite_program
        sprite = self.rig.sprites[call.first]
        scale, (offset_x, offset_y) = self._scale, self._offset
        to_pixels = np.array(
            [[scale, 0, offset_x], [0, scale, offset_y], [0, 0, 1]], dtype=np.float64
        )
        to_clip = np.array(
            [[2 / self.width, 0, -1], [0, -2 / self.height, 1], [0, 0, 1]], dtype=np.float64
        )
        matrix = to_clip @ to_pixels @ node_matrix
        program["u_matrix"].write(matrix.T.astype("f4").tobytes())
        program["u_sway"] = sway
        height = self._sizes[call.first][1]
        program["u_sway_box"] = (sprite.y, height)
        program["u_mix"] = call.mix
        program["u_opacity"] = call.opacity
        program["u_tint"] = sprite.tint
        self._textures[call.first].use(0)
        self._textures[call.second].use(1)
        program["u_a"] = 0
        program["u_b"] = 1
        self._arrays[call.first].render()

    def release(self) -> None:
        """Give every GPU object back. The renderer cannot be used afterwards."""
        for framebuffer in (self._msaa, self._resolved, self._output):
            framebuffer.release()
        for item in (
            *self._textures.values(),
            *self._arrays.values(),
            *self._buffers,
            self._final_array,
            self._msaa_buffer,
            self._resolved_texture,
            self._output_texture,
            self._sprite_program,
            self._final_program,
        ):
            item.release()
