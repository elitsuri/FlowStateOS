"""
FlowState OS – Python/PyOpenGL Renderer

Draws:
  • Infinite grid background (animated)
  • Flow nodes (glassmorphism rounded panels with glow)
  • Bezier connectors (animated dashed lines)
  • Node labels (rendered via Qt / QPainter → texture)

All OpenGL calls are made here; the C++ engine provides camera matrices,
scene data, and physics positions.
"""

from __future__ import annotations

import ctypes
import logging
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

import numpy as np
from OpenGL import GL
from OpenGL.GL import shaders as glsl

from .shaders import get_shader

log = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _compile_program(vert_src: str, frag_src: str) -> int:
    vert = glsl.compileShader(vert_src, GL.GL_VERTEX_SHADER)
    frag = glsl.compileShader(frag_src, GL.GL_FRAGMENT_SHADER)
    prog = glsl.compileProgram(vert, frag)
    return int(prog)


def _set_uniform(prog: int, name: str, *values):
    loc = GL.glGetUniformLocation(prog, name)
    if loc == -1:
        return
    n = len(values)
    if n == 1:
        v = values[0]
        if isinstance(v, bool):
            GL.glUniform1i(loc, int(v))
        elif isinstance(v, int):
            GL.glUniform1i(loc, v)
        elif isinstance(v, float):
            GL.glUniform1f(loc, v)
        elif isinstance(v, np.ndarray) and v.size == 16:
            GL.glUniformMatrix4fv(loc, 1, GL.GL_FALSE, v.astype(np.float32))
    elif n == 2:
        GL.glUniform2f(loc, *values)
    elif n == 3:
        GL.glUniform3f(loc, *values)
    elif n == 4:
        GL.glUniform4f(loc, *values)


@dataclass
class _LabelTexture:
    tex_id: int
    width: int
    height: int


# ─────────────────────────────────────────────────────────────────────────────
# VAO / Buffer builders
# ─────────────────────────────────────────────────────────────────────────────

def _build_quad_vao() -> Tuple[int, int, int]:
    """Unit quad: positions in [-0.5, 0.5], UVs in [0, 1]."""
    verts = np.array([
        # x      y    u    v
        -0.5, -0.5,  0.0, 0.0,
         0.5, -0.5,  1.0, 0.0,
         0.5,  0.5,  1.0, 1.0,
        -0.5,  0.5,  0.0, 1.0,
    ], dtype=np.float32)
    indices = np.array([0, 1, 2, 2, 3, 0], dtype=np.uint32)

    vao = GL.glGenVertexArrays(1)
    vbo = GL.glGenBuffers(1)
    ebo = GL.glGenBuffers(1)

    GL.glBindVertexArray(vao)
    GL.glBindBuffer(GL.GL_ARRAY_BUFFER, vbo)
    GL.glBufferData(GL.GL_ARRAY_BUFFER, verts.nbytes, verts, GL.GL_STATIC_DRAW)
    GL.glBindBuffer(GL.GL_ELEMENT_ARRAY_BUFFER, ebo)
    GL.glBufferData(GL.GL_ELEMENT_ARRAY_BUFFER, indices.nbytes, indices, GL.GL_STATIC_DRAW)

    stride = 4 * 4  # 4 floats × 4 bytes
    GL.glEnableVertexAttribArray(0)
    GL.glVertexAttribPointer(0, 2, GL.GL_FLOAT, GL.GL_FALSE, stride,
                              ctypes.c_void_p(0))
    GL.glEnableVertexAttribArray(1)
    GL.glVertexAttribPointer(1, 2, GL.GL_FLOAT, GL.GL_FALSE, stride,
                              ctypes.c_void_p(8))
    GL.glBindVertexArray(0)
    return vao, vbo, ebo


def _build_connector_vao(segments: int = 64) -> Tuple[int, int, int]:
    """
    Bezier tube geometry: each vertex encodes (t, side).
    Two triangles per segment = (segments) * 6 indices.
    """
    verts = []
    for i in range(segments + 1):
        t = i / segments
        verts.extend([t, -0.5])
        verts.extend([t,  0.5])

    indices = []
    for i in range(segments):
        b = i * 2
        indices.extend([b, b+1, b+2, b+1, b+3, b+2])

    verts_np   = np.array(verts,   dtype=np.float32)
    indices_np = np.array(indices, dtype=np.uint32)

    vao = GL.glGenVertexArrays(1)
    vbo = GL.glGenBuffers(1)
    ebo = GL.glGenBuffers(1)

    GL.glBindVertexArray(vao)
    GL.glBindBuffer(GL.GL_ARRAY_BUFFER, vbo)
    GL.glBufferData(GL.GL_ARRAY_BUFFER, verts_np.nbytes, verts_np, GL.GL_STATIC_DRAW)
    GL.glBindBuffer(GL.GL_ELEMENT_ARRAY_BUFFER, ebo)
    GL.glBufferData(GL.GL_ELEMENT_ARRAY_BUFFER, indices_np.nbytes, indices_np, GL.GL_STATIC_DRAW)

    GL.glEnableVertexAttribArray(0)
    GL.glVertexAttribPointer(0, 2, GL.GL_FLOAT, GL.GL_FALSE, 8, ctypes.c_void_p(0))
    GL.glBindVertexArray(0)

    return vao, vbo, ebo


def _build_fullscreen_quad() -> Tuple[int, int]:
    verts = np.array([
        -1.0, -1.0,
         1.0, -1.0,
         1.0,  1.0,
        -1.0,  1.0,
    ], dtype=np.float32)
    indices = np.array([0, 1, 2, 2, 3, 0], dtype=np.uint32)

    vao = GL.glGenVertexArrays(1)
    vbo = GL.glGenBuffers(1)
    ebo = GL.glGenBuffers(1)

    GL.glBindVertexArray(vao)
    GL.glBindBuffer(GL.GL_ARRAY_BUFFER, vbo)
    GL.glBufferData(GL.GL_ARRAY_BUFFER, verts.nbytes, verts, GL.GL_STATIC_DRAW)
    GL.glBindBuffer(GL.GL_ELEMENT_ARRAY_BUFFER, ebo)
    GL.glBufferData(GL.GL_ELEMENT_ARRAY_BUFFER, indices.nbytes, indices, GL.GL_STATIC_DRAW)

    GL.glEnableVertexAttribArray(0)
    GL.glVertexAttribPointer(0, 2, GL.GL_FLOAT, GL.GL_FALSE, 8, ctypes.c_void_p(0))
    GL.glBindVertexArray(0)
    return vao, ebo


# ─────────────────────────────────────────────────────────────────────────────
# FlowRenderer
# ─────────────────────────────────────────────────────────────────────────────

class FlowRenderer:
    """
    Main GPU renderer for FlowState OS.
    Must be created after an OpenGL context is current.
    """

    CONNECTOR_SEGMENTS = 64
    CORNER_RADIUS      = 18.0

    def __init__(self):
        self._initialized   = False
        self._node_prog     = 0
        self._conn_prog     = 0
        self._bg_prog       = 0
        self._label_prog    = 0

        self._node_vao      = 0
        self._node_vbo      = 0
        self._node_ebo      = 0
        self._conn_vao      = 0
        self._conn_ebo      = 0
        self._bg_vao        = 0

        self._viewport      = (1280, 720)
        self._time          = 0.0
        self._label_cache: Dict[str, _LabelTexture] = {}

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def initialize(self) -> bool:
        try:
            self._node_prog = _compile_program(
                get_shader("node.vert"), get_shader("node.frag"))
            self._conn_prog = _compile_program(
                get_shader("connector.vert"), get_shader("connector.frag"))
            self._bg_prog   = _compile_program(
                get_shader("background.vert"), get_shader("background.frag"))
            self._label_prog = _compile_program(
                get_shader("label.vert"), get_shader("label.frag"))

            self._node_vao, self._node_vbo, self._node_ebo = _build_quad_vao()
            self._conn_vao, _, self._conn_ebo = _build_connector_vao(
                self.CONNECTOR_SEGMENTS)
            self._bg_vao, _ = _build_fullscreen_quad()

            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
            GL.glEnable(GL.GL_DEPTH_TEST)
            GL.glDepthFunc(GL.GL_LEQUAL)

            self._initialized = True
            log.info("FlowRenderer initialised (OpenGL %s)",
                     GL.glGetString(GL.GL_VERSION).decode())
            return True
        except Exception as exc:
            log.exception("FlowRenderer init failed: %s", exc)
            return False

    def resize(self, w: int, h: int):
        self._viewport = (w, h)
        GL.glViewport(0, 0, w, h)

    def cleanup(self):
        for lt in self._label_cache.values():
            GL.glDeleteTextures([lt.tex_id])
        self._label_cache.clear()

    # ── Per-frame ────────────────────────────────────────────────────────────

    def begin_frame(self, time: float):
        self._time = time
        GL.glClearColor(0.04, 0.05, 0.09, 1.0)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)

    def render_background(self, cam_x: float, cam_y: float, zoom: float):
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glUseProgram(self._bg_prog)
        _set_uniform(self._bg_prog, "uCamPos",   cam_x, cam_y)
        _set_uniform(self._bg_prog, "uZoom",     zoom)
        _set_uniform(self._bg_prog, "uViewport", *self._viewport)
        _set_uniform(self._bg_prog, "uTime",     self._time)
        GL.glBindVertexArray(self._bg_vao)
        GL.glDrawElements(GL.GL_TRIANGLES, 6, GL.GL_UNSIGNED_INT, None)
        GL.glBindVertexArray(0)
        GL.glEnable(GL.GL_DEPTH_TEST)

    def render_node(self, node, proj_matrix: np.ndarray):
        """Draw a single Node (from the C++ scene)."""
        if not self._initialized:
            return
        pos   = node.position
        size  = node.size
        color = node.color

        GL.glUseProgram(self._node_prog)
        _set_uniform(self._node_prog, "uProjection",  proj_matrix)
        _set_uniform(self._node_prog, "uNodePos",     pos.x, pos.y)
        _set_uniform(self._node_prog, "uNodeSize",    size.x, size.y)
        _set_uniform(self._node_prog, "uNodeScale",   node.currentScale)
        _set_uniform(self._node_prog, "uNodeDepth",   pos.z)
        _set_uniform(self._node_prog, "uColor",       color.r, color.g, color.b, color.a)
        _set_uniform(self._node_prog, "uCornerRadius",self.CORNER_RADIUS)
        _set_uniform(self._node_prog, "uGlow",        node.glow)
        _set_uniform(self._node_prog, "uAlpha",       node.alpha)
        _set_uniform(self._node_prog, "uTime",        self._time)
        _set_uniform(self._node_prog, "uFocused",     node.focused)

        GL.glBindVertexArray(self._node_vao)
        GL.glDrawElements(GL.GL_TRIANGLES, 6, GL.GL_UNSIGNED_INT, None)
        GL.glBindVertexArray(0)

    def render_connector(self,
                          p0: Tuple[float, float],
                          p3: Tuple[float, float],
                          proj_matrix: np.ndarray,
                          color: Tuple[float, float, float, float] = (0.4, 0.6, 1.0, 0.7),
                          width: float = 3.0,
                          depth: float = -0.5,
                          animated: bool = True):
        """Draw an animated cubic Bezier connector between two world points."""
        if not self._initialized:
            return

        # Control points: soft S-curve
        dx = (p3[0] - p0[0]) * 0.5
        p1 = (p0[0] + dx, p0[1])
        p2 = (p3[0] - dx, p3[1])

        GL.glUseProgram(self._conn_prog)
        _set_uniform(self._conn_prog, "uProjection", proj_matrix)
        _set_uniform(self._conn_prog, "uP0",         *p0)
        _set_uniform(self._conn_prog, "uP1",         *p1)
        _set_uniform(self._conn_prog, "uP2",         *p2)
        _set_uniform(self._conn_prog, "uP3",         *p3)
        _set_uniform(self._conn_prog, "uWidth",      width)
        _set_uniform(self._conn_prog, "uDepth",      depth)
        _set_uniform(self._conn_prog, "uColor",      *color)
        _set_uniform(self._conn_prog, "uAlpha",      1.0)
        _set_uniform(self._conn_prog, "uTime",       self._time)
        _set_uniform(self._conn_prog, "uAnimated",   animated)
        _set_uniform(self._conn_prog, "uDashSpeed",  0.18)
        _set_uniform(self._conn_prog, "uDashLen",    0.08)

        GL.glBindVertexArray(self._conn_vao)
        n_indices = self.CONNECTOR_SEGMENTS * 6
        GL.glDrawElements(GL.GL_TRIANGLES, n_indices, GL.GL_UNSIGNED_INT, None)
        GL.glBindVertexArray(0)

    def render_label(self,
                     label_id: str,
                     rgba_data: np.ndarray,
                     tex_w: int, tex_h: int,
                     world_pos: Tuple[float, float],
                     world_size: Tuple[float, float],
                     proj_matrix: np.ndarray,
                     alpha: float = 1.0):
        """Upload label texture (from Qt painter) and blit it over a node."""
        if not self._initialized:
            return

        # Upload or update texture
        if label_id not in self._label_cache:
            tid = GL.glGenTextures(1)
            GL.glBindTexture(GL.GL_TEXTURE_2D, tid)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)
            GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, tex_w, tex_h,
                            0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, rgba_data)
            self._label_cache[label_id] = _LabelTexture(tid, tex_w, tex_h)
        else:
            lt = self._label_cache[label_id]
            if lt.width != tex_w or lt.height != tex_h:
                GL.glBindTexture(GL.GL_TEXTURE_2D, lt.tex_id)
                GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, tex_w, tex_h,
                                0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, rgba_data)
                lt.width, lt.height = tex_w, tex_h

        lt = self._label_cache[label_id]
        GL.glUseProgram(self._label_prog)
        _set_uniform(self._label_prog, "uProjection", proj_matrix)
        _set_uniform(self._label_prog, "uPos",        *world_pos)
        _set_uniform(self._label_prog, "uSize",       *world_size)
        _set_uniform(self._label_prog, "uAlpha",      alpha)
        _set_uniform(self._label_prog, "uColor",      1.0, 1.0, 1.0, 1.0)
        _set_uniform(self._label_prog, "uTexture",    0)

        GL.glActiveTexture(GL.GL_TEXTURE0)
        GL.glBindTexture(GL.GL_TEXTURE_2D, lt.tex_id)

        GL.glBindVertexArray(self._node_vao)    # reuse same quad
        GL.glDrawElements(GL.GL_TRIANGLES, 6, GL.GL_UNSIGNED_INT, None)
        GL.glBindVertexArray(0)

    def invalidate_label(self, label_id: str):
        if label_id in self._label_cache:
            GL.glDeleteTextures([self._label_cache[label_id].tex_id])
            del self._label_cache[label_id]

    def end_frame(self):
        GL.glFlush()
