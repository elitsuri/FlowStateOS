#include "../include/scene.hpp"
#include <algorithm>
#include <cmath>
#include <sstream>

namespace flowstate {

// ── ID generator ─────────────────────────────────────────────────────────────
std::string Scene::generateId() {
    std::ostringstream oss;
    oss << "node_" << m_nextId++;
    return oss.str();
}

// ── addNode ──────────────────────────────────────────────────────────────────
std::string Scene::addNode(float x, float y, float z,
                            float w, float h,
                            const std::string& label,
                            int type)
{
    std::string id = generateId();
    Node& n = m_nodes[id];
    n.id       = id;
    n.type     = static_cast<NodeType>(type);
    n.position = {x, y, z};
    n.size     = {w, h};
    n.label    = label;
    n.alpha    = 1.0f;
    n.targetAlpha = 1.0f;
    n.currentScale = 1.0f;
    n.targetScale  = 1.0f;
    n.glow     = 0.0f;
    n.targetGlow = 0.0f;

    // Default colors per type
    switch (n.type) {
        case NodeType::App:     n.color = {0.18f, 0.45f, 0.90f, 0.85f}; break;
        case NodeType::Task:    n.color = {0.20f, 0.80f, 0.55f, 0.85f}; break;
        case NodeType::Session: n.color = {0.70f, 0.25f, 0.90f, 0.85f}; break;
        case NodeType::Step:    n.color = {0.95f, 0.55f, 0.10f, 0.85f}; break;
        default:                n.color = {0.30f, 0.35f, 0.45f, 0.85f}; break;
    }

    m_order.push_back(id);
    return id;
}

// ── removeNode ───────────────────────────────────────────────────────────────
void Scene::removeNode(const std::string& id) {
    m_nodes.erase(id);
    m_order.erase(std::remove(m_order.begin(), m_order.end(), id), m_order.end());
    // Remove from all connection lists
    for (auto& [_, node] : m_nodes) {
        auto& c = node.connections;
        c.erase(std::remove(c.begin(), c.end(), id), c.end());
    }
}

// ── setters ──────────────────────────────────────────────────────────────────
void Scene::setNodePosition(const std::string& id, float x, float y, float z) {
    if (auto it = m_nodes.find(id); it != m_nodes.end()) {
        it->second.position = {x, y, z};
    }
}

void Scene::setNodeSize(const std::string& id, float w, float h) {
    if (auto it = m_nodes.find(id); it != m_nodes.end()) {
        it->second.size = {w, h};
    }
}

void Scene::setNodeColor(const std::string& id, float r, float g, float b, float a) {
    if (auto it = m_nodes.find(id); it != m_nodes.end()) {
        it->second.color = {r, g, b, a};
    }
}

void Scene::setNodeLabel(const std::string& id, const std::string& label) {
    if (auto it = m_nodes.find(id); it != m_nodes.end()) {
        it->second.label = label;
    }
}

void Scene::setNodeFocused(const std::string& id, bool focused) {
    for (auto& [nid, node] : m_nodes) {
        bool isFocused = (nid == id) && focused;
        node.focused      = isFocused;
        node.targetGlow   = isFocused ? 1.2f : 0.0f;
        node.targetScale  = isFocused ? 1.06f : 1.0f;
        node.targetAlpha  = (!focused || isFocused) ? 1.0f : 0.55f;
    }
}

void Scene::setNodeGlow(const std::string& id, float glow) {
    if (auto it = m_nodes.find(id); it != m_nodes.end()) {
        it->second.targetGlow = glow;
    }
}

void Scene::addEdge(const std::string& fromId, const std::string& toId) {
    if (auto it = m_nodes.find(fromId); it != m_nodes.end()) {
        auto& conns = it->second.connections;
        if (std::find(conns.begin(), conns.end(), toId) == conns.end())
            conns.push_back(toId);
    }
}

void Scene::removeEdge(const std::string& fromId, const std::string& toId) {
    if (auto it = m_nodes.find(fromId); it != m_nodes.end()) {
        auto& c = it->second.connections;
        c.erase(std::remove(c.begin(), c.end(), toId), c.end());
    }
}

// ── update (animate towards targets) ─────────────────────────────────────────
void Scene::update(float dt) {
    constexpr float SPRING_K    = 15.0f;
    constexpr float SPRING_DAMP = 0.85f;

    for (auto& [_, node] : m_nodes) {
        // Lerp scale, alpha, glow
        float lerpFactor = 1.0f - std::pow(SPRING_DAMP, dt * 60.0f);
        lerpFactor = std::max(0.0f, std::min(1.0f, lerpFactor));

        node.currentScale += (node.targetScale - node.currentScale) * SPRING_K * dt;
        node.alpha        += (node.targetAlpha - node.alpha)        * SPRING_K * dt;
        node.glow         += (node.targetGlow  - node.glow)         * SPRING_K * dt;
    }
}

// ── frustum culling ──────────────────────────────────────────────────────────
bool Scene::inFrustum(const Node& n,
                       float camX, float camY, float zoom,
                       float vpW,  float vpH) const
{
    // World-space half-extents of viewport
    float halfW = (vpW * 0.5f) / zoom;
    float halfH = (vpH * 0.5f) / zoom;

    float left   = camX - halfW;
    float right  = camX + halfW;
    float bottom = camY - halfH;
    float top    = camY + halfH;

    float hw = n.size.x * 0.5f;
    float hh = n.size.y * 0.5f;

    return !(n.position.x + hw < left  ||
             n.position.x - hw > right ||
             n.position.y + hh < bottom||
             n.position.y - hh > top);
}

// ── queries ──────────────────────────────────────────────────────────────────
std::vector<const Node*> Scene::getAllNodes() const {
    std::vector<const Node*> result;
    result.reserve(m_order.size());
    for (const auto& id : m_order) {
        if (auto it = m_nodes.find(id); it != m_nodes.end())
            result.push_back(&it->second);
    }
    return result;
}

std::vector<const Node*> Scene::getVisibleNodes(
    float camX, float camY, float zoom,
    float vpW,  float vpH) const
{
    std::vector<const Node*> result;
    for (const auto& id : m_order) {
        if (auto it = m_nodes.find(id); it != m_nodes.end()) {
            const Node& n = it->second;
            if (n.visible && inFrustum(n, camX, camY, zoom, vpW, vpH))
                result.push_back(&n);
        }
    }
    // Sort back-to-front by z (lower z drawn first)
    std::sort(result.begin(), result.end(), [](const Node* a, const Node* b){
        return a->position.z < b->position.z;
    });
    return result;
}

const Node* Scene::getNode(const std::string& id) const {
    if (auto it = m_nodes.find(id); it != m_nodes.end())
        return &it->second;
    return nullptr;
}

Node* Scene::getNode(const std::string& id) {
    if (auto it = m_nodes.find(id); it != m_nodes.end())
        return &it->second;
    return nullptr;
}

void Scene::clear() {
    m_nodes.clear();
    m_order.clear();
    m_nextId = 1;
}

} // namespace flowstate
