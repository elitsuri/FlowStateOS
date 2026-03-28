#version 330 core

in float vT;
in float vSide;

uniform vec4  uColor;
uniform float uAlpha;
uniform float uTime;
uniform bool  uAnimated;    // animated dashes?
uniform float uDashSpeed;   // dash animation speed
uniform float uDashLen;     // dash period [0..1]

out vec4 FragColor;

void main() {
    float alpha = uColor.a * uAlpha;

    // Fade at endpoints
    float endFade = smoothstep(0.0, 0.08, vT) * smoothstep(1.0, 0.92, vT);
    alpha *= endFade;

    // Animated dash pattern
    if (uAnimated) {
        float phase  = vT - uTime * uDashSpeed;
        float dash   = mod(phase, uDashLen) / uDashLen;
        float onMask = step(0.5, dash);
        alpha *= mix(0.25, 1.0, onMask);
    }

    // Soft edge from SDF-like side coverage
    float edgeFade = 1.0 - abs(vSide) * 1.8;
    edgeFade = clamp(edgeFade, 0.0, 1.0);
    alpha   *= edgeFade;

    if (alpha < 0.01) discard;

    // Core bright with slight glow tint
    vec3 rgb = uColor.rgb;
    rgb = mix(rgb, vec3(1.0), edgeFade * 0.25);

    FragColor = vec4(rgb, alpha);
}
