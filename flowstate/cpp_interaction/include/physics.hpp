#pragma once
#include "../../cpp_render/include/scene.hpp"  // Vec2
#include <unordered_map>
#include <string>

namespace flowstate {

// ────────────────────────────────────────────────────────────────────────────
// PhysicsBody – velocity + damping for a single draggable entity
// ────────────────────────────────────────────────────────────────────────────
struct PhysicsBody {
    Vec2  position;
    Vec2  targetPosition;
    Vec2  velocity;

    float damping      = 0.88f;   // per-frame velocity multiplier (inertia)
    float springK      = 180.0f;  // spring toward targetPosition (when snapping)
    float springDamp   = 26.0f;
    float mass         = 1.0f;

    bool  dragging     = false;   // when dragging: velocity is user-driven
    bool  snapping     = false;   // when true: spring toward targetPosition

    PhysicsBody() = default;
    PhysicsBody(float x, float y) : position(x, y), targetPosition(x, y) {}

    void applyImpulse(float ix, float iy) {
        velocity.x += ix / mass;
        velocity.y += iy / mass;
    }

    void update(float dt) {
        if (dragging) return;          // position driven externally during drag

        if (snapping) {
            Vec2 disp = {targetPosition.x - position.x,
                         targetPosition.y - position.y};
            Vec2 spring = {disp.x * springK, disp.y * springK};
            Vec2 damp   = {velocity.x * springDamp, velocity.y * springDamp};
            velocity.x += (spring.x - damp.x) * dt;
            velocity.y += (spring.y - damp.y) * dt;
        } else {
            velocity *= damping;
        }

        position.x += velocity.x * dt;
        position.y += velocity.y * dt;
    }

    bool isSettled(float eps = 0.5f) const {
        Vec2 d = {targetPosition.x - position.x,
                  targetPosition.y - position.y};
        return d.lengthSq() < eps * eps &&
               velocity.lengthSq() < eps * eps;
    }
};

// ────────────────────────────────────────────────────────────────────────────
// PhysicsWorld – manages bodies for all nodes
// ────────────────────────────────────────────────────────────────────────────
class PhysicsWorld {
public:
    void addBody(const std::string& id, float x, float y);
    void removeBody(const std::string& id);

    void setTarget(const std::string& id, float x, float y, bool snap = true);
    void applyImpulse(const std::string& id, float ix, float iy);
    void setDragging(const std::string& id, bool dragging);
    void setPosition(const std::string& id, float x, float y);

    void update(float dt);

    Vec2 getPosition(const std::string& id) const;
    Vec2 getVelocity(const std::string& id) const;
    bool has(const std::string& id) const;

    // Scroll momentum for the canvas itself
    void addScrollImpulse(float ix, float iy);
    Vec2 getScrollOffset() const { return m_scrollOffset; }
    void updateScroll(float dt);

private:
    std::unordered_map<std::string, PhysicsBody> m_bodies;

    // Canvas scroll physics
    Vec2  m_scrollOffset;
    Vec2  m_scrollVelocity;
    float m_scrollDamping = 0.90f;
};

} // namespace flowstate
