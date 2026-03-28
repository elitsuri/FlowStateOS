#version 330 core

in  vec2 vTexCoord;
in  vec2 vLocalPos;   // [-0.5, 0.5]

uniform vec4  uColor;       // base RGBA
uniform vec2  uNodeSize;    // world-space pixel size
uniform float uCornerRadius;// pixel corner radius
uniform float uGlow;        // glow intensity  [0..2]
uniform float uAlpha;       // overall alpha multiplier
uniform float uTime;        // global time (s) for animations
uniform bool  uFocused;     // is this node focused?

out vec4 FragColor;

// ── Signed-distance function for rounded rectangle ────────────────────────
// p   : point relative to rect centre
// b   : half-extents of rect (before rounding)
// r   : corner radius
float sdRoundBox(vec2 p, vec2 b, float r) {
    vec2 d = abs(p) - b + vec2(r);
    return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - r;
}

// ── Soft edge smoothstep ──────────────────────────────────────────────────
float edgeSmooth(float d, float width) {
    return smoothstep(width, -width, d);
}

void main() {
    vec2 halfSize = uNodeSize * 0.5;
    vec2 p        = vLocalPos * uNodeSize;    // pixel coords from centre

    float radius = clamp(uCornerRadius, 2.0, min(halfSize.x, halfSize.y));
    float dist   = sdRoundBox(p, halfSize, radius);

    // Anti-aliased alpha mask
    float mask = edgeSmooth(dist, 1.5);
    if (mask < 0.002) discard;

    // ── Glassmorphism layers ──────────────────────────────────────────────
    // 1. Frosted glass background (semi-transparent tinted panel)
    vec3  glassColor = mix(vec3(0.08, 0.10, 0.15), uColor.rgb, 0.55);
    float glassAlpha = uColor.a * 0.75;

    // 2. Top highlight gradient (subtle rim light)
    float gradY      = vLocalPos.y + 0.5;              // 0..1 top-to-bottom
    float highlight  = smoothstep(0.0, 0.35, gradY) *   // fade from top
                       (1.0 - smoothstep(0.35, 0.7, gradY));
    vec3  rimColor   = vec3(1.0) * highlight * 0.18;

    // 3. Inner shadow / depth tint at bottom
    float shadow     = smoothstep(0.4, 1.0, 1.0 - gradY) * 0.12;

    vec3 finalRGB    = glassColor + rimColor - vec3(shadow);
    float finalAlpha = glassAlpha * mask * uAlpha;

    // ── Border ───────────────────────────────────────────────────────────
    float borderDist  = abs(dist) - 1.0;
    float borderMask  = edgeSmooth(borderDist, 1.0);
    float borderAlpha = borderMask * (1.0 - mask * 0.5);
    vec3  borderColor = mix(uColor.rgb, vec3(1.0), 0.6) * 0.9;

    // ── Glow pulse (focused nodes) ────────────────────────────────────────
    float glowAnim = uGlow;
    if (uFocused) {
        glowAnim *= 1.0 + 0.15 * sin(uTime * 3.5);
    }

    // Glow bleeds slightly outside the border
    float outerGlow = exp(-max(dist, 0.0) * 0.06) * glowAnim * 0.5;
    finalRGB  += uColor.rgb * outerGlow;
    finalAlpha = max(finalAlpha, outerGlow * uAlpha * 0.7);

    // ── Label area: slightly lighter band near top ─────────────────────
    float headerBand = smoothstep(0.38, 0.42, 1.0 - gradY);
    finalRGB  += vec3(0.06) * headerBand;

    // Composite border on top
    finalRGB   = mix(finalRGB, borderColor, borderAlpha * 0.6);
    finalAlpha = max(finalAlpha, borderAlpha * 0.5 * uAlpha);

    FragColor = vec4(finalRGB, finalAlpha);
}
