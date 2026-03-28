#version 330 core

layout (location = 0) in vec2 aPos;
// aPos.x = t  in [0,1] along the curve
// aPos.y = side offset  (-0.5 or +0.5)

uniform mat4  uProjection;
uniform vec2  uP0;        // start point (world)
uniform vec2  uP1;        // control 1   (world)
uniform vec2  uP2;        // control 2   (world)
uniform vec2  uP3;        // end point   (world)
uniform float uWidth;     // stroke width in pixels
uniform float uDepth;

out float vT;
out float vSide;

// Cubic Bezier
vec2 bezier(float t) {
    float u = 1.0 - t;
    return u*u*u*uP0 + 3.0*u*u*t*uP1 + 3.0*u*t*t*uP2 + t*t*t*uP3;
}

vec2 bezierDeriv(float t) {
    float u = 1.0 - t;
    return 3.0*(u*u*(uP1-uP0) + 2.0*u*t*(uP2-uP1) + t*t*(uP3-uP2));
}

void main() {
    float t    = aPos.x;
    float side = aPos.y;
    vT         = t;
    vSide      = side;

    vec2 pt   = bezier(t);
    vec2 tang = normalize(bezierDeriv(t) + vec2(0.0001));
    vec2 norm = vec2(-tang.y, tang.x);

    vec2 worldPos = pt + norm * side * uWidth;
    gl_Position   = uProjection * vec4(worldPos, uDepth * 0.001, 1.0);
}
