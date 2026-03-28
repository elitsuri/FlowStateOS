"""
FlowState OS – Main Window

Architecture:
  ┌─ QMainWindow ──────────────────────────────────────────────────────┐
  │  ┌─ FlowCanvas (QOpenGLWidget) ─────────────────────────────────┐  │
  │  │  GPU rendering: background, nodes, connectors                │  │
  │  └──────────────────────────────────────────────────────────────┘  │
  │  ┌─ HUDOverlay (transparent QWidget) ──────────────────────────┐   │
  │  │  QPainter: stats, breadcrumbs, hints                        │   │
  │  └─────────────────────────────────────────────────────────────┘   │
  │  ┌─ CommandPalette (floating QWidget) ─────────────────────────┐   │
  │  │  Fuzzy command palette with RTL support                     │   │
  │  └─────────────────────────────────────────────────────────────┘   │
  └────────────────────────────────────────────────────────────────────┘
"""

from __future__ import annotations

import logging
import sys
import time
from typing import Optional

import numpy as np
from PySide6.QtCore  import (Qt, QTimer, QElapsedTimer, QSize,
                               QEvent, QPointF)
from PySide6.QtGui   import (QFont, QImage, QPainter, QColor,
                               QSurfaceFormat, QKeyEvent,
                               QMouseEvent, QWheelEvent)
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget,
                                QVBoxLayout, QStatusBar, QLabel)

log = logging.getLogger(__name__)

# ── OpenGL format ──────────────────────────────────────────────────────────────
def _make_gl_format() -> QSurfaceFormat:
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setStencilBufferSize(8)
    fmt.setSamples(4)
    fmt.setSwapInterval(1)   # vsync
    return fmt


# ── Label texture generation ──────────────────────────────────────────────────
def _render_label_texture(text: str,
                           node_w: float, node_h: float,
                           color: tuple = (1.0, 1.0, 1.0, 1.0)) -> tuple:
    """
    Render a label string into an RGBA numpy array via Qt QPainter.
    Returns (rgba_array, width_px, height_px).
    """
    scale = 2          # hi-DPI
    tex_w  = max(int(node_w * scale), 2)
    tex_h  = max(int(node_h * scale), 2)

    img = QImage(tex_w, tex_h, QImage.Format_RGBA8888)
    img.fill(QColor(0, 0, 0, 0))

    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)

    # Node type badge (top strip)
    badge_h = int(tex_h * 0.28)
    p.fillRect(0, 0, tex_w, badge_h, QColor(255, 255, 255, 25))

    font = QFont("SF Pro Display, Segoe UI, Arial", max(int(14 * scale * 0.4), 8))
    font.setBold(True)
    p.setFont(font)
    r, g, b, a = color
    p.setPen(QColor(int(r*255), int(g*255), int(b*255), 230))

    from PySide6.QtCore import QRect as QRectPainter, Qt as QtAlias
    # Check for RTL (Hebrew)
    has_rtl = any('\u0590' <= c <= '\u05FF' for c in text)
    align = QtAlias.AlignRight | QtAlias.AlignVCenter if has_rtl else \
            QtAlias.AlignLeft  | QtAlias.AlignVCenter

    label_rect = QRectPainter(8*scale, 0, tex_w - 16*scale, badge_h)
    p.drawText(label_rect, align | QtAlias.TextWordWrap, text)

    # Divider line
    p.setPen(QColor(255, 255, 255, 40))
    p.drawLine(0, badge_h, tex_w, badge_h)

    p.end()

    # Convert QImage → numpy RGBA
    ptr = img.bits()
    arr = np.frombuffer(ptr, dtype=np.uint8).reshape(tex_h, tex_w, 4).copy()
    return arr, tex_w, tex_h


# ─────────────────────────────────────────────────────────────────────────────
# FlowCanvas – QOpenGLWidget
# ─────────────────────────────────────────────────────────────────────────────

class FlowCanvas(QOpenGLWidget):

    TARGET_FPS = 60

    def __init__(self, logic, parent=None):
        super().__init__(parent)
        self.logic    = logic
        self._renderer: Optional[object] = None  # FlowRenderer
        self._timer   = QTimer(self)
        self._timer.timeout.connect(self.update)

        self._drag_node_id: Optional[str] = None
        self._drag_last_x  = 0.0
        self._drag_last_y  = 0.0
        self._drag_vx      = 0.0
        self._drag_vy      = 0.0
        self._last_time    = time.perf_counter()
        self._elapsed      = QElapsedTimer()
        self._elapsed.start()

        self._label_cache_dirty: set[str] = set()
        self._label_textures: dict[str, tuple] = {}  # cpp_id → (arr, w, h)

        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)

    # ── OpenGL lifecycle ──────────────────────────────────────────────────

    def initializeGL(self):
        from python_engine.renderer import FlowRenderer
        self._renderer = FlowRenderer()
        if not self._renderer.initialize():
            log.error("FlowRenderer failed to initialize")
            return
        w, h = self.width(), self.height()
        self._renderer.resize(w, h)
        self.logic.camera.set_viewport(w, h)
        self._timer.start(1000 // self.TARGET_FPS)
        log.info("FlowCanvas GL ready (%dx%d)", w, h)

    def resizeGL(self, w: int, h: int):
        if self._renderer:
            self._renderer.resize(w, h)
        self.logic.camera.set_viewport(float(w), float(h))

    def paintGL(self):
        if not self._renderer or not self._renderer._initialized:
            return

        # ── Delta time ────────────────────────────────────────────────────
        now = time.perf_counter()
        dt  = min(now - self._last_time, 0.05)
        self._last_time = now
        t   = self._elapsed.elapsed() / 1000.0

        # ── Physics + logic update ────────────────────────────────────────
        self.logic.update(dt)

        # ── Camera ────────────────────────────────────────────────────────
        cam  = self.logic.camera
        proj = cam.get_matrix()     # numpy float32[16]

        # ── Render ────────────────────────────────────────────────────────
        self._renderer.begin_frame(t)
        self._renderer.render_background(cam.get_x(), cam.get_y(), cam.get_zoom())

        # Nodes
        visible = self.logic.scene.get_visible_nodes(
            cam.get_x(), cam.get_y(), cam.get_zoom(),
            cam.get_vp_w(), cam.get_vp_h()
        )
        for node in visible:
            self._renderer.render_node(node, proj)
            self._render_node_label(node, proj)

        # Connectors
        for node in visible:
            for target_id in node.connections:
                target = self.logic.scene.get_node(target_id)
                if target:
                    self._renderer.render_connector(
                        (node.position.x,   node.position.y),
                        (target.position.x, target.position.y),
                        proj,
                        color=(node.color.r*0.8, node.color.g*0.8,
                               node.color.b*0.9, 0.65),
                        width=2.5,
                        depth=(node.position.z + target.position.z) * 0.5,
                        animated=True,
                    )

        self._renderer.end_frame()

        # ── Update overlay ────────────────────────────────────────────────
        self._update_overlay(t)

    def _render_node_label(self, node, proj):
        """Render label texture on top of a node."""
        if not node.label:
            return
        cid = node.id
        color = (node.color.r, node.color.g, node.color.b, 1.0)

        if cid not in self._label_textures or cid in self._label_cache_dirty:
            arr, tw, th = _render_label_texture(
                node.label, node.size.x, node.size.y, color)
            self._label_textures[cid] = (arr, tw, th)
            self._label_cache_dirty.discard(cid)

        arr, tw, th = self._label_textures[cid]
        self._renderer.render_label(
            label_id=cid,
            rgba_data=arr,
            tex_w=tw, tex_h=th,
            world_pos=(node.position.x, node.position.y),
            world_size=(node.size.x, node.size.y),
            proj_matrix=proj,
            alpha=node.alpha,
        )

    def _update_overlay(self, _t: float):
        cam     = self.logic.camera
        scene   = self.logic.scene
        all_n   = scene.get_all_nodes()
        focused = None
        for n in all_n:
            if n.focused:
                focused = n.label
                break

        # Build breadcrumbs from flow graph sequence
        seq  = self.logic.flow.get_workflow_sequence()
        crumbs = []
        cpp_map = self.logic._flow_to_cpp
        for fid in seq[:5]:
            cid  = cpp_map.get(fid)
            if cid:
                n = scene.get_node(cid)
                if n:
                    crumbs.append(n.label or fid)

        edges = sum(len(n.connections) for n in all_n)
        self.window()._overlay.update_state(
            cam_x    = cam.get_x(),
            cam_y    = cam.get_y(),
            zoom     = cam.get_zoom(),
            node_cnt = scene.node_count(),
            edge_cnt = edges,
            active   = focused or "",
            crumbs   = crumbs,
        )

    # ── Mouse events ──────────────────────────────────────────────────────

    def mousePressEvent(self, event: QMouseEvent):
        sx, sy = event.position().x(), event.position().y()
        self._drag_last_x = sx
        self._drag_last_y = sy
        self._drag_vx = 0.0
        self._drag_vy = 0.0

        if event.button() == Qt.LeftButton:
            hit = self.logic.picker.pick(sx, sy, self.logic.camera, self.logic.scene)
            if hit:
                self._drag_node_id = hit.node_id
                self.logic.focus_node(hit.node_id)
                from python_engine.tracker import ActionKind
                self.logic.tracker.record(ActionKind.NODE_FOCUS,
                                           payload={"id": hit.node_id})
            else:
                self._drag_node_id = None
                self.logic.scene.set_node_focused("", False)

        self.setCursor(Qt.ClosedHandCursor if self._drag_node_id is None
                        else Qt.SizeAllCursor)

    def mouseMoveEvent(self, event: QMouseEvent):
        if not (event.buttons() & Qt.LeftButton):
            return
        sx, sy = event.position().x(), event.position().y()
        dx = sx - self._drag_last_x
        dy = sy - self._drag_last_y
        self._drag_vx = dx
        self._drag_vy = dy
        self._drag_last_x = sx
        self._drag_last_y = sy

        self.logic.on_mouse_drag(self._drag_node_id, sx, sy, dx, dy)

    def mouseReleaseEvent(self, event: QMouseEvent):
        self.logic.on_mouse_release(self._drag_node_id,
                                     self._drag_vx, self._drag_vy)
        self._drag_node_id = None
        self.unsetCursor()

    def wheelEvent(self, event: QWheelEvent):
        delta  = event.angleDelta()
        pos    = event.position()
        mods   = event.modifiers()
        dx_raw = delta.x()
        dy_raw = delta.y()

        if mods & Qt.ControlModifier:
            # Ctrl+Scroll → zoom
            self.logic.on_scroll(0.0, float(dy_raw), pos.x(), pos.y())
        else:
            self.logic.on_scroll(float(dx_raw), float(dy_raw), pos.x(), pos.y())

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        sx, sy = event.position().x(), event.position().y()
        hit = self.logic.picker.pick(sx, sy, self.logic.camera, self.logic.scene)
        if hit:
            self.logic.center_on_node(hit.node_id)
        else:
            self.logic.center_on_flow()


# ─────────────────────────────────────────────────────────────────────────────
# FlowMainWindow
# ─────────────────────────────────────────────────────────────────────────────

class FlowMainWindow(QMainWindow):
    """Main application window."""

    def __init__(self, logic):
        super().__init__()
        self.logic = logic
        self._build_window()
        self._build_status_bar()
        self._install_shortcuts()

    def _build_window(self):
        from .command_palette import CommandPalette
        from .overlay         import HUDOverlay

        self.setWindowTitle("FlowState OS")
        self.resize(1440, 900)
        self.setMinimumSize(800, 500)

        # Dark base style
        self.setStyleSheet("""
            QMainWindow { background: #070810; }
            QStatusBar  { background: rgba(8,10,18,200);
                          color: rgba(120,140,200,180);
                          font-size: 11px; border-top: 1px solid rgba(60,80,160,80); }
        """)

        # Central: OpenGL canvas
        self._canvas = FlowCanvas(logic=self.logic, parent=self)
        self.setCentralWidget(self._canvas)

        # Overlay (transparent, on top)
        self._overlay = HUDOverlay(self._canvas)
        self._overlay.setGeometry(self._canvas.rect())

        # Command palette
        self._palette = CommandPalette(
            parent=self,
            on_command=self._on_command,
        )
        self._palette.command_submitted.connect(self._on_command)

    def _build_status_bar(self):
        sb = QStatusBar(self)
        self.setStatusBar(sb)
        self._status_label = QLabel("FlowState OS  •  Ready")
        sb.addWidget(self._status_label)

        self._hint_label = QLabel("Space: Command  |  F: Fit  |  Scroll: Zoom")
        self._hint_label.setStyleSheet("color: rgba(100,120,180,150);")
        sb.addPermanentWidget(self._hint_label)

    def _install_shortcuts(self):
        from PySide6.QtGui import QShortcut, QKeySequence
        from PySide6.QtCore import Qt

        # Space → command palette
        QShortcut(Qt.Key_Space,       self, self._palette.toggle)
        QShortcut(Qt.CTRL | Qt.Key_P, self, self._palette.toggle)
        # F → fit flow
        QShortcut(Qt.Key_F,           self, self.logic.center_on_flow)
        # Ctrl+Z / Ctrl+Shift+Z
        QShortcut(Qt.CTRL | Qt.Key_Z, self, self.logic.tracker.undo)
        QShortcut(Qt.CTRL | Qt.SHIFT | Qt.Key_Z, self, self.logic.tracker.redo)
        # H → toggle overlay
        QShortcut(Qt.Key_H,           self, self._overlay.toggle_visible)
        # Escape → close palette / deselect
        QShortcut(Qt.Key_Escape,      self, self._on_escape)
        # + / - zoom
        QShortcut(Qt.Key_Plus,        self,
                  lambda: self.logic.camera.set_target_zoom(self.logic.camera.get_zoom() * 1.25))
        QShortcut(Qt.Key_Minus,       self,
                  lambda: self.logic.camera.set_target_zoom(self.logic.camera.get_zoom() / 1.25))
        # Demo reset
        QShortcut(Qt.CTRL | Qt.Key_R, self, self._reset_demo)

    # ── Event handlers ────────────────────────────────────────────────────

    def _on_command(self, text: str):
        result = self.logic.execute_command(text)
        self._status_label.setText(f"⚡  {result}")
        log.info("Command result: %s", result)

    def _on_escape(self):
        if self._palette._visible:
            self._palette.close_palette()
        else:
            self.logic.scene.set_node_focused("", False)

    def _reset_demo(self):
        self.logic.scene.clear()
        self.logic.flow._nodes.clear()
        self.logic.flow._edges.clear()
        self.logic._flow_to_cpp.clear()
        self.logic._cpp_to_flow.clear()
        self.logic.seed_demo()
        self._status_label.setText("Demo flow reloaded")

    # ── Window resize ─────────────────────────────────────────────────────

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_canvas"):
            self._overlay.setGeometry(self._canvas.rect())
