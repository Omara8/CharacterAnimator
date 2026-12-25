#version 330
// Windows expects edge pixels already mixed with what is behind them, which is how they arrive.
uniform sampler2D picture;
in vec2 v_corner;
out vec4 color;

void main() {
    color = texture(picture, v_corner * 0.5 + 0.5);
}
