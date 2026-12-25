#version 330
uniform sampler2D base_map;
uniform bool cutout;
in vec2 v_uv;

void main() {
    if (cutout && texture(base_map, v_uv).a < 0.5) discard;
}
