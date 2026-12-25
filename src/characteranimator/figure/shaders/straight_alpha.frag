#version 330
// Edge pixels arrive already mixed with transparent black. Video editors expect the plain colour
// beside the transparency, so the mix is undone here.
uniform sampler2D picture;
in vec2 v_corner;
out vec4 color;

void main() {
    vec4 mixed = texture(picture, v_corner * 0.5 + 0.5);
    color = vec4(mixed.a > 0.0 ? mixed.rgb / mixed.a : vec3(0.0), mixed.a);
}
