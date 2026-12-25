#version 330
// The same lights as figure.frag, without its shadows and textures.
uniform vec3 eye;
in vec3 v_position;
in vec3 v_normal;
in vec4 v_paint;
out vec4 color;

void main() {
    vec3 n = normalize(v_normal);
    vec3 to_eye = normalize(eye - v_position);
    vec3 to_key = normalize(vec3(-0.55, 0.75, 1.0));
    vec3 to_fill = normalize(vec3(0.9, 0.15, 0.8));
    float wrap = clamp((dot(n, to_key) + 0.25) / 1.25, 0.0, 1.0);
    vec3 light_sum = vec3(1.85, 1.72, 1.55) * wrap
        + vec3(0.30, 0.36, 0.48) * max(dot(n, to_fill), 0.0)
        + mix(vec3(0.27, 0.26, 0.27), vec3(0.52, 0.58, 0.70), n.y * 0.5 + 0.5);
    float edge = pow(1.0 - max(dot(n, to_eye), 0.0), 3.0);
    vec3 shade = v_paint.rgb * light_sum + (v_paint.rgb + 0.03) * edge * vec3(0.7, 0.9, 1.3);
    vec3 halfway = normalize(to_key + to_eye);
    shade += v_paint.a * pow(max(dot(n, halfway), 0.0), 48.0) * vec3(1.0, 0.95, 0.9);
    color = vec4(pow(clamp(shade, 0.0, 1.0), vec3(1.0 / 2.2)), 1.0);
}
