#include "../include/physics.hpp"
#include <stdexcept>

namespace flowstate {

void PhysicsWorld::addBody(const std::string& id, float x, float y) {
    m_bodies.emplace(id, PhysicsBody{x, y});
}

void PhysicsWorld::removeBody(const std::string& id) {
    m_bodies.erase(id);
}

void PhysicsWorld::setTarget(const std::string& id, float x, float y, bool snap) {
    if (auto it = m_bodies.find(id); it != m_bodies.end()) {
        it->second.targetPosition = {x, y};
        it->second.snapping       = snap;
    }
}

void PhysicsWorld::applyImpulse(const std::string& id, float ix, float iy) {
    if (auto it = m_bodies.find(id); it != m_bodies.end())
        it->second.applyImpulse(ix, iy);
}

void PhysicsWorld::setDragging(const std::string& id, bool dragging) {
    if (auto it = m_bodies.find(id); it != m_bodies.end()) {
        it->second.dragging = dragging;
        if (!dragging) it->second.snapping = false;
    }
}

void PhysicsWorld::setPosition(const std::string& id, float x, float y) {
    if (auto it = m_bodies.find(id); it != m_bodies.end()) {
        it->second.position       = {x, y};
        it->second.targetPosition = {x, y};
    }
}

void PhysicsWorld::update(float dt) {
    for (auto& [_, body] : m_bodies)
        body.update(dt);
    updateScroll(dt);
}

Vec2 PhysicsWorld::getPosition(const std::string& id) const {
    if (auto it = m_bodies.find(id); it != m_bodies.end())
        return it->second.position;
    return {};
}

Vec2 PhysicsWorld::getVelocity(const std::string& id) const {
    if (auto it = m_bodies.find(id); it != m_bodies.end())
        return it->second.velocity;
    return {};
}

bool PhysicsWorld::has(const std::string& id) const {
    return m_bodies.count(id) > 0;
}

void PhysicsWorld::addScrollImpulse(float ix, float iy) {
    m_scrollVelocity.x += ix;
    m_scrollVelocity.y += iy;
}

void PhysicsWorld::updateScroll(float dt) {
    m_scrollOffset.x   += m_scrollVelocity.x * dt;
    m_scrollOffset.y   += m_scrollVelocity.y * dt;
    m_scrollVelocity   *= m_scrollDamping;

    if (m_scrollVelocity.lengthSq() < 0.01f) {
        m_scrollVelocity = {};
    }
}

} // namespace flowstate
