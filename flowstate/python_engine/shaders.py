"""
GLSL shader source strings loaded at runtime.
Mirrors the .glsl files in cpp_render/shaders/ but used by the Python
PyOpenGL renderer (avoids file-path issues when running from different CWDs).
"""

from pathlib import Path

_SHADER_DIR = Path(__file__).parent.parent / "cpp_render" / "shaders"


def _load(name: str) -> str:
    path = _SHADER_DIR / name
    if path.exists():
        return path.read_text()
    raise FileNotFoundError(f"Shader not found: {path}")


# ─────────────────────────────────────────────────────────────────────────────
# Fallback inline shaders (used if .glsl files are missing)
# ─────────────────────────────────────────────────────────────────────────────

NODE_VERT = """
#version 330 core
layout (location = 0) in vec2 aPos;
layout (location = 1) in vec2 aTexCoord;

uniform mat4  uProjection;
uniform vec2  uNodePos;
uniform vec2  uNodeSize;
uniform float uNodeScale;
uniform float uNodeDepth;

out vec2 vTexCoord;
out vec2 vLocalPos;

void main() {
    vLocalPos   = aPos;
    vTexCoord   = aTexCoord;
    vec2 worldPos = uNodePos + aPos * uNodeSize * uNodeScale;
    gl_Position   = uProjection * vec4(worldPos, uNodeDepth * 0.001, 1.0);
}
"""

NODE_FRAG = """
#version 330 core
in  vec2 vTexCoord;
in  vec2 vLocalPos;

uniform vec4  uColor;
uniform vec2  uNodeSize;
uniform float uCornerRadius;
uniform float uGlow;
uniform float uAlpha;
uniform float uTime;
uniform bool  uFocused;

out vec4 FragColor;

float sdRoundBox(vec2 p, vec2 b, float r) {
    vec2 d = abs(p) - b + vec2(r);
    return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - r;
}

void main() {
    vec2  halfSize = uNodeSize * 0.5;
    vec2  p        = vLocalPos * uNodeSize;
    float radius   = clamp(uCornerRadius, 2.0, min(halfSize.x, halfSize.y));
    float dist     = sdRoundBox(p, halfSize, radius);
    float mask     = smoothstep(1.5, -1.5, dist);
    if (mask < 0.002) discard;

    float gradY    = vLocalPos.y + 0.5;
    vec3  glass    = mix(vec3(0.08, 0.10, 0.15), uColor.rgb, 0.55);
    float highlight= smoothstep(0.0, 0.35, gradY) * (1.0 - smoothstep(0.35, 0.7, gradY));
    glass         += vec3(1.0) * highlight * 0.18;
    glass         -= vec3(smoothstep(0.4, 1.0, 1.0 - gradY) * 0.12);

    float glowVal  = uGlow * (uFocused ? 1.0 + 0.15 * sin(uTime * 3.5) : 1.0);
    float outerGlow= exp(-max(dist, 0.0) * 0.06) * glowVal * 0.5;
    glass         += uColor.rgb * outerGlow;

    float borderD  = abs(dist) - 1.0;
    float border   = smoothstep(1.0, -1.0, borderD) * (1.0 - mask * 0.5);
    vec3  bCol     = mix(uColor.rgb, vec3(1.0), 0.6) * 0.9;
    glass          = mix(glass, bCol, border * 0.6);

    float alpha    = max(mask * uColor.a * 0.75, outerGlow * 0.7) * uAlpha;
    alpha          = max(alpha, border * 0.5 * uAlpha);

    FragColor = vec4(glass, alpha);
}
"""

CONNECTOR_VERT = """
#version 330 core
layout (location = 0) in vec2 aPos;

uniform mat4  uProjection;
uniform vec2  uP0, uP1, uP2, uP3;
uniform float uWidth;
uniform float uDepth;

out float vT;
out float vSide;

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
    vT = t; vSide = side;
    vec2 pt   = bezier(t);
    vec2 tang = normalize(bezierDeriv(t) + vec2(0.0001));
    vec2 norm = vec2(-tang.y, tang.x);
    vec2 wp   = pt + norm * side * uWidth;
    gl_Position = uProjection * vec4(wp, uDepth * 0.001, 1.0);
}
"""

CONNECTOR_FRAG = """
#version 330 core
in float vT;
in float vSide;

uniform vec4  uColor;
uniform float uAlpha;
uniform float uTime;
uniform bool  uAnimated;
uniform float uDashSpeed;
uniform float uDashLen;

out vec4 FragColor;

void main() {
    float alpha = uColor.a * uAlpha;
    float endFade = smoothstep(0.0, 0.08, vT) * smoothstep(1.0, 0.92, vT);
    alpha *= endFade;
    if (uAnimated) {
        float phase = vT - uTime * uDashSpeed;
        float dash  = mod(phase, uDashLen) / uDashLen;
        alpha      *= mix(0.25, 1.0, step(0.5, dash));
    }
    float edgeFade = clamp(1.0 - abs(vSide) * 1.8, 0.0, 1.0);
    alpha *= edgeFade;
    if (alpha < 0.01) discard;
    vec3 rgb = mix(uColor.rgb, vec3(1.0), edgeFade * 0.25);
    FragColor = vec4(rgb, alpha);
}
"""

BACKGROUND_VERT = """
#version 330 core
layout (location = 0) in vec2 aPos;
out vec2 vNDC;
void main() {
    vNDC = aPos;
    gl_Position = vec4(aPos, 0.999, 1.0);
}
"""

BACKGROUND_FRAG = """
#version 330 core
in vec2 vNDC;

uniform vec2  uCamPos;
uniform float uZoom;
uniform vec2  uViewport;
uniform float uTime;

out vec4 FragColor;

float gridLine(float coord, float spacing, float lw) {
    float d = abs(mod(coord + spacing * 0.5, spacing) - spacing * 0.5);
    return smoothstep(lw, 0.0, d);
}

void main() {
    vec2 ndc   = (gl_FragCoord.xy / uViewport) * 2.0 - 1.0;
    ndc.y      = -ndc.y;
    vec2 world = uCamPos + ndc * (uViewport * 0.5) / uZoom;

    vec3 bg    = mix(vec3(0.04,0.05,0.09), vec3(0.07,0.08,0.14),
                     length(ndc)*0.5);

    float fs   = 60.0;
    float ds   = max(0.5, min(1.5, uZoom * 1.2));
    float dot  = gridLine(world.x,fs,ds) * gridLine(world.y,fs,ds);

    float cs   = 300.0;
    float lw   = max(0.3, 0.5/uZoom);
    float grid = max(gridLine(world.y,cs,lw), gridLine(world.x,cs,lw)) * 0.25;

    float vig  = 1.0 - smoothstep(0.5, 1.4, length(ndc));
    float pulse= 0.004 * sin(uTime * 0.3);

    vec3 col   = bg;
    col       += vec3(0.22,0.26,0.38) * dot * 0.6 * vig;
    col       += vec3(0.15,0.20,0.35) * grid;
    col       += vec3(pulse*0.5, pulse*0.3, pulse);

    FragColor  = vec4(col * vig + col*(1.0-vig)*0.6, 1.0);
}
"""

# Label rendering (simple quad + texture coords for text blit)
LABEL_VERT = """
#version 330 core
layout (location = 0) in vec2 aPos;
layout (location = 1) in vec2 aUV;

uniform mat4 uProjection;
uniform vec2 uPos;
uniform vec2 uSize;

out vec2 vUV;

void main() {
    vUV = aUV;
    gl_Position = uProjection * vec4(uPos + aPos * uSize, 0.5, 1.0);
}
"""

LABEL_FRAG = """
#version 330 core
in  vec2 vUV;

uniform sampler2D uTexture;
uniform float     uAlpha;
uniform vec4      uColor;

out vec4 FragColor;

void main() {
    vec4 tex   = texture(uTexture, vUV);
    FragColor  = vec4(uColor.rgb, tex.a * uAlpha);
}
"""


def get_shader(name: str) -> str:
    """Return shader source by name (tries file first, falls back to inline)."""
    try:
        return _load(name)
    except FileNotFoundError:
        pass

    mapping = {
        "node.vert":       NODE_VERT,
        "node.frag":       NODE_FRAG,
        "connector.vert":  CONNECTOR_VERT,
        "connector.frag":  CONNECTOR_FRAG,
        "background.vert": BACKGROUND_VERT,
        "background.frag": BACKGROUND_FRAG,
        "label.vert":      LABEL_VERT,
        "label.frag":      LABEL_FRAG,
    }
    if name in mapping:
        return mapping[name]
    raise KeyError(f"Unknown shader: {name}")
