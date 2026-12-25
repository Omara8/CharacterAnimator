#version 330
uniform mat4 view_projection;
in vec3 position;
in vec3 normal;
in vec4 paint;  // colour in linear light, and how much it shines
out vec3 v_position;
out vec3 v_normal;
out vec4 v_paint;

void main() {
    v_position = position;
    v_normal = normal;
    v_paint = paint;
    gl_Position = view_projection * vec4(position, 1.0);
}
