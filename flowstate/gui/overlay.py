"""
FlowState OS – HUD Overlay

Semi-transparent overlay drawn on top of the OpenGL canvas.
Shows:
  • Camera info (zoom, position)
  • FPS counter
  • Active node label
  • Flow graph stats
  • Mini breadcrumb trail
  • Key hints
"""

from __future__ import annotations

import time
import collections
from typing import Optional

from PySide6.QtCore  import Qt, QRect, QTimer, QPointF
from PySide6.QtGui   import (QColor, QFont, QFontMetrics, QPainter,
                               QPainterPath, QPen, QBrush, QLinearGradient)
from PySide6.QtWidgets import QWidget


class HUDOverlay(QWidget):
    """
    Transparent overlay widget painted via QPainter on top of the GL canvas.
    Rendered every frame by the main window's paintEvent.
    """

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAutoFillBackground(False)
        self.raise_()

        self._cam_x    = 0.0
        self._cam_y    = 0.0
        self._zoom     = 1.0
        self._fps      = 60.0
        self._node_cnt = 0
        self._edge_cnt = 0
        self._active   = ""
        self._crumbs: list[str] = []
        self._visible  = True

        self._fps_samples = collections.deque(maxlen=60)
        self._last_frame  = time.perf_counter()

        # Fonts
        self._font_small  = QFont("SF Pro Display, Segoe UI, Arial", 10)
        self._font_medium = QFont("SF Pro Display, Segoe UI, Arial", 12)
        self._font_medium.setBold(True)

    # ── Public update API ─────────────────────────────────────────────────

    def update_state(self,
                     cam_x:    float,
                     cam_y:    float,
                     zoom:     float,
                     node_cnt: int,
                     edge_cnt: int,
                     active:   str = "",
                     crumbs:   Optional[list[str]] = None):
        self._cam_x    = cam_x
        self._cam_y    = cam_y
        self._zoom     = zoom
        self._node_cnt = node_cnt
        self._edge_cnt = edge_cnt
        self._active   = active
        self._crumbs   = crumbs or []

        # FPS
        now = time.perf_counter()
        dt  = now - self._last_frame
        self._last_frame = now
        if dt > 0:
            self._fps_samples.append(1.0 / dt)
        if self._fps_samples:
            self._fps = sum(self._fps_samples) / len(self._fps_samples)

        self.update()

    def toggle_visible(self):
        self._visible = not self._visible
        self.update()

    # ── Paint ─────────────────────────────────────────────────────────────

    def paintEvent(self, event):
        if not self._visible:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.TextAntialiasing)

        self._draw_stats_panel(painter)
        self._draw_breadcrumbs(painter)
        self._draw_active_label(painter)
        self._draw_key_hints(painter)

        painter.end()

    def _draw_panel(self, painter: QPainter, rect: QRect,
                    bg_alpha: int = 160, border_alpha: int = 80):
        """Draw a frosted-glass-style panel."""
        path = QPainterPath()
        path.addRoundedRect(rect.x(), rect.y(),
                             rect.width(), rect.height(), 10, 10)
        painter.fillPath(path, QColor(10, 12, 20, bg_alpha))
        pen = QPen(QColor(80, 120, 220, border_alpha), 1)
        painter.setPen(pen)
        painter.drawPath(path)

    def _draw_stats_panel(self, painter: QPainter):
        margin = 16
        panel_w = 200
        panel_h = 115
        rect = QRect(margin, margin, panel_w, panel_h)
        self._draw_panel(painter, rect)

        painter.setFont(self._font_small)
        painter.setPen(QColor(140, 160, 220, 200))

        lines = [
            f"FPS     {self._fps:.0f}",
            f"Zoom    {self._zoom:.2f}×",
            f"Camera  ({self._cam_x:.0f}, {self._cam_y:.0f})",
            f"Nodes   {self._node_cnt}",
            f"Edges   {self._edge_cnt}",
        ]
        x_text = margin + 12
        y_text = margin + 18
        for line in lines:
            painter.drawText(x_text, y_text, line)
            y_text += 18

    def _draw_breadcrumbs(self, painter: QPainter):
        if not self._crumbs:
            return
        margin  = 16
        crumb_y = self.height() - 46
        panel_h = 30

        # Measure total width
        painter.setFont(self._font_small)
        fm = QFontMetrics(self._font_small)
        sep = " › "
        sep_w = fm.horizontalAdvance(sep)
        total_w = sum(fm.horizontalAdvance(c) for c in self._crumbs)
        total_w += sep_w * (len(self._crumbs) - 1)
        total_w += 24

        rect = QRect(margin, crumb_y, total_w, panel_h)
        self._draw_panel(painter, rect, bg_alpha=140, border_alpha=60)

        x = margin + 12
        y = crumb_y + 19
        for i, crumb in enumerate(self._crumbs):
            if i > 0:
                painter.setPen(QColor(80, 100, 180, 150))
                painter.drawText(x, y, sep)
                x += sep_w
            painter.setPen(QColor(180, 200, 255, 220))
            painter.drawText(x, y, crumb)
            x += fm.horizontalAdvance(crumb)

    def _draw_active_label(self, painter: QPainter):
        if not self._active:
            return
        painter.setFont(self._font_medium)
        fm   = QFontMetrics(self._font_medium)
        text = f"● {self._active}"
        tw   = fm.horizontalAdvance(text) + 24
        th   = 32
        cx   = (self.width() - tw) // 2
        rect = QRect(cx, 16, tw, th)
        self._draw_panel(painter, rect, bg_alpha=170, border_alpha=100)

        painter.setPen(QColor(160, 210, 255, 230))
        painter.drawText(rect, Qt.AlignCenter, text)

    def _draw_key_hints(self, painter: QPainter):
        hints = [
            ("Space",      "Command"),
            ("Scroll",     "Zoom"),
            ("Drag",       "Pan / Move"),
            ("Click",      "Focus"),
            ("Ctrl+Z",     "Undo"),
            ("F",          "Fit"),
        ]
        margin = 16
        panel_w = 170
        line_h  = 16
        panel_h = len(hints) * line_h + 16
        rect = QRect(self.width() - panel_w - margin,
                     self.height() - panel_h - margin,
                     panel_w, panel_h)
        self._draw_panel(painter, rect, bg_alpha=130, border_alpha=50)

        painter.setFont(self._font_small)
        x = rect.x() + 10
        y = rect.y() + 14
        for key, desc in hints:
            painter.setPen(QColor(130, 160, 255, 210))
            painter.drawText(x, y, key)
            painter.setPen(QColor(120, 130, 160, 160))
            painter.drawText(x + 60, y, desc)
            y += line_h
