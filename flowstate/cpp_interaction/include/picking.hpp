#pragma once
#include "../../cpp_render/include/scene.hpp"
#include "../../cpp_render/include/camera.hpp"
#include <string>
#include <optional>

namespace flowstate {

// ────────────────────────────────────────────────────────────────────────────
// HitResult
// ────────────────────────────────────────────────────────────────────────────
struct HitResult {
    std::string nodeId;
    Vec2        localPos;    // position within node (0..1 normalised)
    float       depth = 0.0f;
};

// ────────────────────────────────────────────────────────────────────────────
// Picker – converts screen-space mouse coords → hit node
// ────────────────────────────────────────────────────────────────────────────
class Picker {
public:
    // screenX/screenY: pixels from top-left
    // Returns the front-most (highest z) hit, or nullopt if miss
    std::optional<HitResult> pick(
        float screenX, float screenY,
        const Camera& camera,
        const Scene&  scene) const;

    // AABB test in world space (z-aware: higher z = on top)
    bool testNode(const Node& node,
                  float worldX, float worldY) const;
};

} // namespace flowstate
