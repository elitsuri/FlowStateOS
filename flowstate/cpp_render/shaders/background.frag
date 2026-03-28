#version 330 core

in vec2 vWorldPos;

uniform vec2  uCamPos;
uniform float uZoom;
uniform vec2  uViewport;    // (width, height) in pixels
uniform float uTime;

out vec4 FragColor;

// ── Grid SDF helper ──────────────────────────────────────────────────────────
float gridLine(float coord, float spacing, float lineWidth) {
    float d = abs(mod(coord + spacing * 0.5, spacing) - spacing * 0.5);
    return smoothstep(lineWidth, 0.0, d);
}

void main() {
    // Reconstruct world-space position from screen coords
    vec2 ndc   = (gl_FragCoord.xy / uViewport) * 2.0 - 1.0;
    ndc.y      = -ndc.y;
    vec2 world = uCamPos + ndc * (uViewport * 0.5) / uZoom;

    // ── Deep space background gradient ───────────────────────────────────
    vec3 bgColor = mix(vec3(0.04, 0.05, 0.09),
                       vec3(0.07, 0.08, 0.14),
                       length(ndc) * 0.5);

    // ── Fine grid (small dots) ────────────────────────────────────────────
    float fineSpacing = 60.0;
    float dotSize     = max(0.5, min(1.5, uZoom * 1.2));
    float dotMaskX    = gridLine(world.x, fineSpacing, dotSize);
    float dotMaskY    = gridLine(world.y, fineSpacing, dotSize);
    float dotMask     = dotMaskX * dotMaskY;
    vec3  dotColor    = vec3(0.22, 0.26, 0.38);

    // ── Coarse grid lines ─────────────────────────────────────────────────
    float coarseSpacing = 300.0;
    float lineW         = max(0.3, 0.5 / uZoom);
    float hLine = gridLine(world.y, coarseSpacing, lineW);
    float vLine = gridLine(world.x, coarseSpacing, lineW);
    float gridMask = max(hLine, vLine) * 0.25;

    // ── Origin crosshair ──────────────────────────────────────────────────
    float originX   = gridLine(world.x, 1e9, 1.0 / uZoom);
    float originY   = gridLine(world.y, 1e9, 1.0 / uZoom);
    float originMask = max(
        gridLine(world.x, 1e9, 2.0 / uZoom),
        gridLine(world.y, 1e9, 2.0 / uZoom)
    ) * 0.15;

    // ── Subtle vignette ────────────────────────────────────────────────────
    float vignette = 1.0 - smoothstep(0.5, 1.4, length(ndc));

    // ── Composite ─────────────────────────────────────────────────────────
    vec3 color = bgColor;
    color      = mix(color, dotColor, dotMask * 0.6 * vignette);
    color     += vec3(0.15, 0.20, 0.35) * gridMask;
    color     += vec3(0.10, 0.15, 0.30) * originMask;

    // Ambient pulse (very subtle)
    float pulse = 0.004 * sin(uTime * 0.3);
    color      += vec3(pulse * 0.5, pulse * 0.3, pulse);

    FragColor = vec4(color * vignette + color * (1.0 - vignette) * 0.6, 1.0);
}
