#pragma once
#include "scene.hpp"   // Vec2, Mat4

namespace flowstate {

// ────────────────────────────────────────────────────────────────────────────
// Spring — generic 1-D spring-damper (critically/under-damped)
// ────────────────────────────────────────────────────────────────────────────
struct Spring1D {
    float value    = 0.0f;
    float target   = 0.0f;
    float velocity = 0.0f;

    // stiffness k, damping d (typical: k=200, d=25 for snappy feel)
    float stiffness = 200.0f;
    float damping   = 28.0f;

    void update(float dt) {
        float force  = (target - value) * stiffness - velocity * damping;
        velocity    += force * dt;
        value       += velocity * dt;
    }

    bool settled(float eps = 0.001f) const {
        return (std::abs(target - value) < eps) &&
               (std::abs(velocity)       < eps);
    }
};

// ────────────────────────────────────────────────────────────────────────────
// Camera — 2-D orthographic camera with spring physics
//
//   World → NDC transform:
//     ndc_x = (world_x - camX) * zoom * (2 / vpW)
//     ndc_y = (world_y - camY) * zoom * (2 / vpH)
//
// ────────────────────────────────────────────────────────────────────────────
class Camera {
public:
    Camera() = default;

    // ── Target setters (spring will interpolate to these) ──────────────
    void setTargetPosition(float x, float y);
    void setTargetZoom(float z);

    // ── Immediate setters (no spring) ──────────────────────────────────
    void snapPosition(float x, float y);
    void snapZoom(float z);

    // ── Per-frame update ───────────────────────────────────────────────
    void update(float dt);

    // ── Viewport ──────────────────────────────────────────────────────
    void setViewport(float w, float h) { m_vpW = w; m_vpH = h; }

    // ── Getters ───────────────────────────────────────────────────────
    float getX()    const { return m_x.value; }
    float getY()    const { return m_y.value; }
    float getZoom() const { return m_zoom.value; }
    float getVpW()  const { return m_vpW; }
    float getVpH()  const { return m_vpH; }

    // Column-major 4×4 orthographic view-projection matrix
    Mat4  getMatrix() const;

    // Convert screen pixel → world coordinate
    Vec2  screenToWorld(float sx, float sy) const;

    // Convert world coordinate → NDC
    Vec2  worldToNDC(float wx, float wy) const;

    bool  isMoving() const;

    // Zoom limits
    float minZoom = 0.1f;
    float maxZoom = 5.0f;

private:
    Spring1D m_x{};
    Spring1D m_y{};
    Spring1D m_zoom{ 1.0f, 1.0f, 0.0f, 150.0f, 22.0f };

    float m_vpW = 1280.0f;
    float m_vpH = 720.0f;
};

// ── Free matrix helpers ────────────────────────────────────────────────────
Mat4 mat4Identity();
Mat4 mat4Ortho(float l, float r, float b, float t, float near, float far);
Mat4 mat4Translate(const Mat4& m, float tx, float ty);
Mat4 mat4Scale(const Mat4& m, float sx, float sy);

} // namespace flowstate
