#version 330 core

// Unit quad: positions in [-0.5, 0.5]
layout (location = 0) in vec2 aPos;
layout (location = 1) in vec2 aTexCoord;

// Per-node uniforms
uniform mat4  uProjection;   // orthographic view-projection (column-major)
uniform vec2  uNodePos;      // world-space centre of node
uniform vec2  uNodeSize;     // world-space width/height
uniform float uNodeScale;    // animated scale
uniform float uNodeDepth;    // z-depth for layering

out vec2 vTexCoord;
out vec2 vLocalPos;    // local coords in [-0.5, 0.5]

void main() {
    vLocalPos  = aPos;
    vTexCoord  = aTexCoord;

    vec2 worldPos = uNodePos + aPos * uNodeSize * uNodeScale;
    gl_Position   = uProjection * vec4(worldPos, uNodeDepth * 0.001, 1.0);
}
