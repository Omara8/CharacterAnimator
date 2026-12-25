#version 330
uniform mat4 view_projection;
uniform mat4 light;
uniform sampler2D bones;  // one row per bone: the three rows of its 3 x 4 matrix
uniform sampler2D face_position, face_normal;  // one place per point, for the points numbered first
uniform int face_points;
in vec3 position;
in vec3 normal;
in vec2 uv;
in vec4 joint;
in vec4 weight;
out vec2 v_uv;
out vec3 v_normal;
out vec3 v_position;
out vec4 v_light;

vec4 moved(vec4 point) {
    vec4 rows[3] = vec4[3](vec4(0.0), vec4(0.0), vec4(0.0));
    for (int i = 0; i < 4; i++)
        for (int k = 0; k < 3; k++)
            rows[k] += weight[i] * texelFetch(bones, ivec2(k, int(joint[i] + 0.5)), 0);
    return vec4(dot(rows[0], point), dot(rows[1], point), dot(rows[2], point), point.w);
}

void main() {
    vec3 shaped = position, shaped_normal = normal;
    if (gl_VertexID < face_points) {
        int line = textureSize(face_position, 0).x;
        ivec2 place = ivec2(gl_VertexID % line, gl_VertexID / line);
        shaped = texelFetch(face_position, place, 0).xyz;
        shaped_normal = texelFetch(face_normal, place, 0).xyz;
    }
    vec4 placed = moved(vec4(shaped, 1.0));
    vec3 turned = moved(vec4(shaped_normal, 0.0)).xyz;
    v_position = placed.xyz;
    v_normal = turned;
    v_uv = uv;
    v_light = light * placed;
    gl_Position = view_projection * placed;
}
