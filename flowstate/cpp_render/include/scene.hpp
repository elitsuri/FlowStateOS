#pragma once
#include <vector>
#include <string>
#include <unordered_map>
#include <array>
#include <optional>
#include <cstdint>

namespace flowstate {

// ────────────────────────────────────────────────────────────────────────────
// Basic math types (header-only, no external deps)
// ────────────────────────────────────────────────────────────────────────────

struct Vec2 {
    float x = 0.0f, y = 0.0f;
    Vec2() = default;
    Vec2(float x, float y) : x(x), y(y) {}
    Vec2 operator+(const Vec2& o) const { return {x + o.x, y + o.y}; }
    Vec2 operator-(const Vec2& o) const { return {x - o.x, y - o.y}; }
    Vec2 operator*(float s)        const { return {x * s, y * s}; }
    Vec2& operator+=(const Vec2& o) { x += o.x; y += o.y; return *this; }
    Vec2& operator*=(float s)       { x *= s;   y *= s;   return *this; }
    float dot(const Vec2& o)  const { return x * o.x + y * o.y; }
    float lengthSq()          const { return x * x + y * y; }
};

struct Vec3 {
    float x = 0.0f, y = 0.0f, z = 0.0f;
    Vec3() = default;
    Vec3(float x, float y, float z) : x(x), y(y), z(z) {}
};

struct Color {
    float r = 1.0f, g = 1.0f, b = 1.0f, a = 1.0f;
    Color() = default;
    Color(float r, float g, float b, float a = 1.0f) : r(r), g(g), b(b), a(a) {}
};

// 4×4 matrix stored in column-major order (matches OpenGL)
using Mat4 = std::array<float, 16>;

// ────────────────────────────────────────────────────────────────────────────
// Node
// ────────────────────────────────────────────────────────────────────────────

enum class NodeType : uint8_t {
    Generic = 0,
    App,
    Task,
    Session,
    Step
};

struct Node {
    std::string id;
    NodeType    type     = NodeType::Generic;
    Vec3        position;           // world-space (x, y, z-depth)
    Vec2        size;               // pixel size
    Color       color;
    std::string label;

    float  targetScale = 1.0f;
    float  currentScale = 1.0f;
    float  alpha       = 1.0f;
    float  targetAlpha = 1.0f;
    float  glow        = 0.0f;
    float  targetGlow  = 0.0f;
    bool   focused     = false;
    bool   visible     = true;

    std::vector<std::string> connections;   // outgoing edge node ids
};

// ────────────────────────────────────────────────────────────────────────────
// Scene – owns all nodes, provides spatial queries
// ────────────────────────────────────────────────────────────────────────────

class Scene {
public:
    Scene() = default;

    // Mutators -----------------------------------------------------------
    std::string addNode(float x, float y, float z,
                        float w, float h,
                        const std::string& label = "",
                        int   type = 0);

    void        removeNode(const std::string& id);
    void        setNodePosition(const std::string& id, float x, float y, float z);
    void        setNodeSize(const std::string& id, float w, float h);
    void        setNodeColor(const std::string& id, float r, float g, float b, float a);
    void        setNodeLabel(const std::string& id, const std::string& label);
    void        setNodeFocused(const std::string& id, bool focused);
    void        setNodeGlow(const std::string& id, float glow);
    void        addEdge(const std::string& fromId, const std::string& toId);
    void        removeEdge(const std::string& fromId, const std::string& toId);

    // Animate towards targets
    void        update(float dt);

    // Queries ------------------------------------------------------------
    std::vector<const Node*> getAllNodes() const;
    std::vector<const Node*> getVisibleNodes(
        float camX, float camY, float zoom,
        float vpW,  float vpH) const;

    const Node* getNode(const std::string& id) const;
    Node*       getNode(const std::string& id);

    std::size_t nodeCount() const { return m_nodes.size(); }
    void        clear();

private:
    std::unordered_map<std::string, Node> m_nodes;
    std::vector<std::string>              m_order;  // insertion order
    uint64_t                              m_nextId = 1;

    std::string generateId();
    bool        inFrustum(const Node& n,
                          float camX, float camY, float zoom,
                          float vpW,  float vpH) const;
};

} // namespace flowstate
