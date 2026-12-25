#version 330
const float SOFT_EDGE = 1.6 / 4096.0;  // step between looks at the shadow, as a share of its width
uniform sampler2D base_map;
uniform sampler2D glow_map;
uniform sampler2D relief_map;
uniform sampler2DShadow shadow_map;
uniform vec3 eye;
layout(std140) uniform Surface {
    vec4 base_color;
    float gloss;
    float rim;
    float ambient;
    bool has_base, has_glow, unlit, cutout;
    float relief;  // how deep the small bumps are; 0 without any
};
in vec2 v_uv;
in vec3 v_normal;
in vec3 v_position;
in vec4 v_light;
out vec4 color;

vec3 to_linear(vec3 c) { return pow(c, vec3(2.2)); }

float key_visibility(vec3 n, vec3 to_key) {
    vec3 spot = v_light.xyz / v_light.w * 0.5 + 0.5;
    float bias = max(0.0008, 0.003 * (1.0 - dot(n, to_key)));
    float lit = 0.0;
    for (int x = -3; x <= 3; x++)
        for (int y = -3; y <= 3; y++)
            lit += texture(shadow_map, vec3(spot.xy + vec2(x, y) * SOFT_EDGE, spot.z - bias));
    return lit / 49.0;
}

// Tilts the normal by the relief picture. How that picture lies on the surface is worked out from
// the points next to this one, so a model needs no tangents of its own.
vec3 with_relief(vec3 n) {
    vec3 right_step = dFdx(v_position), up_step = dFdy(v_position);
    vec2 right_uv = dFdx(v_uv), up_uv = dFdy(v_uv);
    float area = right_uv.x * up_uv.y - up_uv.x * right_uv.y;
    vec3 along = (right_step * up_uv.y - up_step * right_uv.y) * sign(area);
    along -= n * dot(n, along);
    vec3 down = (up_step * right_uv.x - right_step * up_uv.x) * sign(area);
    down -= n * dot(n, down);
    if (dot(along, along) == 0.0 || dot(down, down) == 0.0) return n;
    vec3 bump = texture(relief_map, v_uv).xyz * 2.0 - 1.0;
    bump.xy *= relief;
    return normalize(normalize(along) * bump.x - normalize(down) * bump.y + n * bump.z);
}

void main() {
    vec4 paint = has_base ? texture(base_map, v_uv) : vec4(1.0);
    if (cutout && paint.a * base_color.a < 0.5) discard;
    vec3 albedo = to_linear(paint.rgb) * base_color.rgb;
    if (unlit) {
        color = vec4(pow(albedo, vec3(1.0 / 2.2)), 1.0);
        return;
    }
    vec3 n = normalize(gl_FrontFacing ? v_normal : -v_normal);
    if (relief != 0.0) n = with_relief(n);
    vec3 to_eye = normalize(eye - v_position);
    vec3 to_key = normalize(vec3(-0.55, 0.75, 1.0));
    vec3 to_fill = normalize(vec3(0.9, 0.15, 0.8));
    vec3 to_cool_rim = normalize(vec3(0.8, 0.5, -0.8));
    vec3 to_warm_rim = normalize(vec3(-0.9, 0.3, -0.7));

    float shadow = key_visibility(n, to_key);
    float wrap = clamp((dot(n, to_key) + 0.25) / 1.25, 0.0, 1.0);
    vec3 light_sum = vec3(1.85, 1.72, 1.55) * wrap * mix(0.22, 1.0, shadow)
        + vec3(0.30, 0.36, 0.48) * max(dot(n, to_fill), 0.0)
        + mix(vec3(0.27, 0.26, 0.27), vec3(0.52, 0.58, 0.70), n.y * 0.5 + 0.5);
    float edge = pow(1.0 - max(dot(n, to_eye), 0.0), 3.0);
    vec3 rim_light = vec3(0.7, 0.9, 1.3) * max(dot(n, to_cool_rim), 0.0)
        + vec3(1.1, 0.75, 0.45) * max(dot(n, to_warm_rim), 0.0);
    vec3 shade = (albedo * light_sum + (albedo + 0.03) * edge * rim_light * 2.2 * rim) * ambient;

    vec3 halfway = normalize(to_key + to_eye);
    float tightness = gloss > 0.3 ? 140.0 : 24.0;
    shade += gloss * pow(max(dot(n, halfway), 0.0), tightness) * shadow * vec3(1.0, 0.95, 0.9);
    if (has_glow) shade += to_linear(texture(glow_map, v_uv).rgb) * 1.6;
    shade = shade * (1.0 + shade * 0.12) / (1.0 + shade * 0.55) * 1.18;
    color = vec4(pow(shade, vec3(1.0 / 2.2)), 1.0);
}
