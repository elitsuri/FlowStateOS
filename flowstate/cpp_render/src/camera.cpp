#include "../include/camera.hpp"
#include <cmath>
#include <algorithm>

namespace flowstate {

// ── Spring target setters ────────────────────────────────────────────────────
void Camera::setTargetPosition(float x, float y) {
    m_x.target = x;
    m_y.target = y;
}

void Camera::setTargetZoom(float z) {
    m_zoom.target = std::clamp(z, minZoom, maxZoom);
}

void Camera::snapPosition(float x, float y) {
    m_x.value = m_x.target = x;
    m_x.velocity = 0.0f;
    m_y.value = m_y.target = y;
    m_y.velocity = 0.0f;
}

void Camera::snapZoom(float z) {
    m_zoom.value = m_zoom.target = std::clamp(z, minZoom, maxZoom);
    m_zoom.velocity = 0.0f;
}

// ── Per-frame spring update ──────────────────────────────────────────────────
void Camera::update(float dt) {
    m_x.update(dt);
    m_y.update(dt);
    m_zoom.value = std::clamp(m_zoom.value, minZoom, maxZoom);
    m_zoom.target = std::clamp(m_zoom.target, minZoom, maxZoom);
    m_zoom.update(dt);
}

// ── Coordinate conversion helpers ────────────────────────────────────────────
Vec2 Camera::screenToWorld(float sx, float sy) const {
    // NDC
    float ndcX = (sx / m_vpW) * 2.0f - 1.0f;
    float ndcY = 1.0f - (sy / m_vpH) * 2.0f;   // flip Y (screen Y is down)

    float zoom = m_zoom.value;
    float worldX = m_x.value + (ndcX * m_vpW * 0.5f) / zoom;
    float worldY = m_y.value + (ndcY * m_vpH * 0.5f) / zoom;
    return {worldX, worldY};
}

Vec2 Camera::worldToNDC(float wx, float wy) const {
    float zoom = m_zoom.value;
    float ndcX = (wx - m_x.value) * zoom / (m_vpW * 0.5f);
    float ndcY = (wy - m_y.value) * zoom / (m_vpH * 0.5f);
    return {ndcX, ndcY};
}

bool Camera::isMoving() const {
    return !m_x.settled() || !m_y.settled() || !m_zoom.settled();
}

// ── Column-major orthographic view-projection matrix ─────────────────────────
//
//  Orthographic:
//    scaleX = 2 / (right - left)
//    scaleY = 2 / (top - bottom)
//    transX = -(right + left) / (right - left)
//    transY = -(top + bottom) / (top - bottom)
//
//  Combined with camera (translate by -camPos then scale by zoom):
//    effLeft  = camX - vpW/(2*zoom)
//    effRight = camX + vpW/(2*zoom)
//    effBot   = camY - vpH/(2*zoom)
//    effTop   = camY + vpH/(2*zoom)
//
Mat4 Camera::getMatrix() const {
    float zoom = m_zoom.value;
    float cx   = m_x.value;
    float cy   = m_y.value;

    float halfW = m_vpW * 0.5f / zoom;
    float halfH = m_vpH * 0.5f / zoom;

    float l = cx - halfW;
    float r = cx + halfW;
    float b = cy - halfH;
    float t = cy + halfH;
    float n = -1000.0f;
    float f =  1000.0f;

    return mat4Ortho(l, r, b, t, n, f);
}

// ── Matrix utilities ─────────────────────────────────────────────────────────
Mat4 mat4Identity() {
    Mat4 m{};
    m[0] = m[5] = m[10] = m[15] = 1.0f;
    return m;
}

// column-major ortho projection
Mat4 mat4Ortho(float l, float r, float b, float t, float near, float far) {
    Mat4 m{};
    m[0]  =  2.0f / (r - l);
    m[5]  =  2.0f / (t - b);
    m[10] = -2.0f / (far - near);
    m[12] = -(r + l) / (r - l);
    m[13] = -(t + b) / (t - b);
    m[14] = -(far + near) / (far - near);
    m[15] =  1.0f;
    return m;
}

Mat4 mat4Translate(const Mat4& m, float tx, float ty) {
    Mat4 result = m;
    result[12] = m[0]*tx + m[4]*ty + m[12];
    result[13] = m[1]*tx + m[5]*ty + m[13];
    return result;
}

Mat4 mat4Scale(const Mat4& m, float sx, float sy) {
    Mat4 result = m;
    result[0] *= sx;  result[1] *= sx;  result[2] *= sx;
    result[4] *= sy;  result[5] *= sy;  result[6] *= sy;
    return result;
}

} // namespace flowstate
