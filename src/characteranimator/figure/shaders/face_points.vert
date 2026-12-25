#version 330
uniform ivec2 size;  // of the pictures that hold one place per point
uniform float amount;
in uint point;
in vec3 position;
in vec3 normal;
flat out vec3 v_position;
flat out vec3 v_normal;

void main() {
    ivec2 place = ivec2(int(point) % size.x, int(point) / size.x);
    v_position = position * amount;
    v_normal = normal * amount;
    gl_Position = vec4((vec2(place) + 0.5) / vec2(size) * 2.0 - 1.0, 0.0, 1.0);
}
