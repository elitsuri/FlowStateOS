#version 330 core

layout (location = 0) in vec2 aPos;

uniform mat4 uProjection;
uniform vec2 uCamPos;
uniform float uZoom;

out vec2 vWorldPos;

void main() {
    // Full-screen quad in NDC
    gl_Position = vec4(aPos, 0.999, 1.0);

    // Reconstruct world position for grid rendering
    // NDC -> world
    // This is done in the fragment shader via gl_FragCoord
    vWorldPos = aPos;  // passed as hint, real calc in frag
}
