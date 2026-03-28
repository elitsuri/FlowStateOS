#include "../include/picking.hpp"
#include <algorithm>
#include <cmath>

namespace flowstate {

bool Picker::testNode(const Node& node, float worldX, float worldY) const {
    float hw = node.size.x * 0.5f * node.currentScale;
    float hh = node.size.y * 0.5f * node.currentScale;
    float cx = node.position.x;
    float cy = node.position.y;
    return (worldX >= cx - hw && worldX <= cx + hw &&
            worldY >= cy - hh && worldY <= cy + hh);
}

std::optional<HitResult> Picker::pick(
    float screenX, float screenY,
    const Camera& camera,
    const Scene&  scene) const
{
    Vec2 world = camera.screenToWorld(screenX, screenY);

    const Node* best = nullptr;
    float       bestZ = -1e30f;

    for (const Node* n : scene.getAllNodes()) {
        if (!n->visible) continue;
        if (n->alpha < 0.01f) continue;
        if (testNode(*n, world.x, world.y)) {
            if (n->position.z > bestZ) {
                bestZ = n->position.z;
                best  = n;
            }
        }
    }

    if (!best) return std::nullopt;

    HitResult hr;
    hr.nodeId  = best->id;
    hr.depth   = best->position.z;
    hr.localPos = {
        (world.x - best->position.x) / best->size.x + 0.5f,
        (world.y - best->position.y) / best->size.y + 0.5f
    };
    return hr;
}

} // namespace flowstate
