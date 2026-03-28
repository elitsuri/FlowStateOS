"""
FlowState OS – Logic Layer

Orchestrates:
  • C++ scene sync (keeps C++ Scene in sync with FlowBuilder graph)
  • Command routing
  • Node interaction responses (focus, expand, collapse)
  • Camera auto-centering
  • Demo scenario seeding
"""

from __future__ import annotations

import logging
import math
import time
from typing import Optional

log = logging.getLogger(__name__)


class FlowLogic:
    """
    Top-level logic controller.
    Holds references to the C++ engine objects and Python graph objects,
    mediates between them.
    """

    def __init__(self, scene, camera, physics, picker,
                 flow_builder, tracker):
        self.scene    = scene
        self.camera   = camera
        self.physics  = physics
        self.picker   = picker
        self.flow     = flow_builder
        self.tracker  = tracker

        # Map: flow_node_id  → cpp_node_id
        self._flow_to_cpp: dict[str, str] = {}
        # Map: cpp_node_id   → flow_node_id
        self._cpp_to_flow: dict[str, str] = {}

        self._focused_cpp_id: Optional[str] = None
        self._expanded_cpp_id: Optional[str] = None

        # Connect flow graph changes → scene sync
        self.flow.on_change(self._sync_scene)

    # ── Scene Sync ────────────────────────────────────────────────────────

    def _sync_scene(self, fb):
        """Called whenever the flow graph changes; pushes updates to C++."""
        # Add new nodes
        for fid, fnode in fb.nodes.items():
            if fid not in self._flow_to_cpp:
                cid = self.scene.add_node(
                    fnode.x, fnode.y, fnode.z,
                    fnode.w, fnode.h,
                    fnode.label,
                    fnode.kind.value,
                )
                self._flow_to_cpp[fid] = cid
                self._cpp_to_flow[cid] = fid
                self.physics.add_body(cid, fnode.x, fnode.y)
                log.debug("Scene sync: added node %s → %s (%s)", fid, cid, fnode.label)
            else:
                # Update position / label
                cid = self._flow_to_cpp[fid]
                self.scene.set_node_position(cid, fnode.x, fnode.y, fnode.z)
                self.scene.set_node_label(cid, fnode.label)
                self.physics.set_target(cid, fnode.x, fnode.y, snap=True)

        # Remove deleted nodes
        deleted = [fid for fid in self._flow_to_cpp if fid not in fb.nodes]
        for fid in deleted:
            cid = self._flow_to_cpp.pop(fid)
            self._cpp_to_flow.pop(cid, None)
            self.scene.remove_node(cid)
            self.physics.remove_body(cid)

        # Sync edges
        # (rebuild edges in C++ scene from flow builder)
        for fnode in fb.nodes.values():
            cid = self._flow_to_cpp.get(fnode.id)
            if cid is None:
                continue
            cpp_node = self.scene.get_node(cid)
            if cpp_node is None:
                continue
            for edge in fb.edges:
                if edge.source == fnode.id:
                    target_cid = self._flow_to_cpp.get(edge.target)
                    if target_cid:
                        self.scene.add_edge(cid, target_cid)

    # ── Input handling ────────────────────────────────────────────────────

    def on_mouse_press(self, screen_x: float, screen_y: float, button: int):
        hit = self.picker.pick(screen_x, screen_y, self.camera, self.scene)
        if hit is None:
            # Clicked empty space: deselect
            self._unfocus_all()
            return None

        cid = hit.node_id
        self.focus_node(cid)
        self.tracker.record(
            __import__("python_engine.tracker", fromlist=["ActionKind"]).ActionKind.NODE_FOCUS,
            payload={"cpp_id": cid},
            node_id=cid,
        )
        return cid

    def on_mouse_drag(self, node_id: str,
                       screen_x: float, screen_y: float,
                       dx: float, dy: float):
        """Called while dragging a node."""
        if node_id is None:
            # Drag on canvas = pan camera
            self.camera.set_target_position(
                self.camera.get_x() - dx / self.camera.get_zoom(),
                self.camera.get_y() + dy / self.camera.get_zoom(),
            )
            return

        # Drag node: update position in world space
        world = self.camera.screen_to_world(screen_x, screen_y)
        self.physics.set_dragging(node_id, True)
        self.physics.set_position(node_id, world.x, world.y)
        self.scene.set_node_position(node_id, world.x, world.y,
                                     self._get_cpp_z(node_id))

    def on_mouse_release(self, node_id: Optional[str],
                          vx: float, vy: float):
        """Release drag — give the node a velocity impulse (inertia)."""
        if node_id:
            zoom = self.camera.get_zoom()
            self.physics.set_dragging(node_id, False)
            self.physics.apply_impulse(node_id, vx / zoom, -vy / zoom)

    def on_scroll(self, delta_x: float, delta_y: float,
                  screen_x: float, screen_y: float):
        """Scroll wheel: zoom toward cursor or pan."""
        if abs(delta_y) > abs(delta_x):
            # Zoom
            world_before = self.camera.screen_to_world(screen_x, screen_y)
            factor = 1.0 + delta_y * 0.001
            new_zoom = self.camera.get_zoom() * factor
            self.camera.set_target_zoom(new_zoom)
            # Shift camera so the world point under cursor stays fixed
            world_after = self.camera.screen_to_world(screen_x, screen_y)
            self.camera.set_target_position(
                self.camera.get_x() - (world_after.x - world_before.x),
                self.camera.get_y() - (world_after.y - world_before.y),
            )
        else:
            # Horizontal scroll → pan
            zoom = self.camera.get_zoom()
            self.camera.set_target_position(
                self.camera.get_x() + delta_x / zoom,
                self.camera.get_y(),
            )

    # ── Node interactions ─────────────────────────────────────────────────

    def focus_node(self, cpp_id: str):
        """Focus a node: glow it, scale it up, fade others."""
        self.scene.set_node_focused(cpp_id, True)
        self._focused_cpp_id = cpp_id

    def _unfocus_all(self):
        self.scene.set_node_focused("", False)
        self._focused_cpp_id = None

    def center_on_node(self, cpp_id: str):
        """Smoothly move camera to center the given node."""
        node = self.scene.get_node(cpp_id)
        if node:
            self.camera.set_target_position(node.position.x, node.position.y)

    def center_on_flow(self):
        """Center camera to show all nodes."""
        nodes = self.scene.get_all_nodes()
        if not nodes:
            return
        avg_x = sum(n.position.x for n in nodes) / len(nodes)
        avg_y = sum(n.position.y for n in nodes) / len(nodes)
        self.camera.set_target_position(avg_x, avg_y)
        # Fit zoom
        if len(nodes) > 1:
            xs = [n.position.x for n in nodes]
            ys = [n.position.y for n in nodes]
            span_x = max(xs) - min(xs) + 400
            span_y = max(ys) - min(ys) + 300
            zoom_x = self.camera.get_vp_w() / span_x
            zoom_y = self.camera.get_vp_h() / span_y
            self.camera.set_target_zoom(min(zoom_x, zoom_y, 1.2))

    # ── Command routing ───────────────────────────────────────────────────

    def execute_command(self, command_text: str) -> str:
        """
        Route a command string to an action.
        Returns a human-readable result.
        """
        from .tracker import ActionKind
        cmd = command_text.strip().lower()

        self.tracker.record(ActionKind.COMMAND, payload={"text": command_text})

        # Simple keyword routing
        if any(w in cmd for w in ["browser", "דפדפן", "web", "אינטרנט"]):
            nid = self.flow.add_node("Browser", kind=self._nk("APP"))
            return f"Opened Browser → node {nid}"

        elif any(w in cmd for w in ["terminal", "shell", "bash", "טרמינל"]):
            nid = self.flow.add_node("Terminal", kind=self._nk("APP"))
            return f"Opened Terminal → node {nid}"

        elif any(w in cmd for w in ["code", "editor", "קוד", "עורך"]):
            nid = self.flow.add_node("Code Editor", kind=self._nk("APP"))
            return f"Opened Code Editor → node {nid}"

        elif any(w in cmd for w in ["task", "todo", "משימה"]):
            label = command_text.split(" ", 1)[-1].strip() or "New Task"
            nid = self.flow.add_node(label, kind=self._nk("TASK"))
            return f"Created task '{label}' → node {nid}"

        elif any(w in cmd for w in ["center", "fit", "מרכז"]):
            self.center_on_flow()
            return "Centered on flow"

        elif any(w in cmd for w in ["clear", "reset", "נקה"]):
            self.scene.clear()
            self.flow._nodes.clear()
            self.flow._edges.clear()
            self._flow_to_cpp.clear()
            self._cpp_to_flow.clear()
            return "Flow cleared"

        elif any(w in cmd for w in ["zoom in", "הגדל"]):
            self.camera.set_target_zoom(self.camera.get_zoom() * 1.5)
            return "Zoomed in"

        elif any(w in cmd for w in ["zoom out", "הקטן"]):
            self.camera.set_target_zoom(self.camera.get_zoom() / 1.5)
            return "Zoomed out"

        else:
            # Generic: create a step node with the command as label
            short = command_text[:40]
            nid = self.flow.add_node(short, kind=self._nk("STEP"))
            return f"Created step '{short}' → node {nid}"

    def _nk(self, name: str):
        from .flow_builder import NodeKind
        return NodeKind[name]

    # ── Per-frame update ──────────────────────────────────────────────────

    def update(self, dt: float):
        """Called every frame."""
        self.physics.update(dt)
        self.scene.update(dt)
        self.camera.update(dt)

        # Sync physics positions → scene positions
        for cid in list(self._cpp_to_flow.keys()):
            if not self.physics.has(cid):
                continue
            pos = self.physics.get_position(cid)
            node = self.scene.get_node(cid)
            if node:
                self.scene.set_node_position(cid, pos.x, pos.y, node.position.z)

    # ── Helpers ──────────────────────────────────────────────────────────

    def _get_cpp_z(self, cid: str) -> float:
        node = self.scene.get_node(cid)
        return node.position.z if node else 0.0

    # ── Demo scenario ─────────────────────────────────────────────────────

    def seed_demo(self):
        """
        Populate the flow graph with an example workflow scenario:
        Search → Browser → Research → Code → Terminal → Deploy
        """
        from .flow_builder import NodeKind

        log.info("Seeding demo flow scenario...")

        nodes_def = [
            ("Search",        NodeKind.STEP,    None),
            ("Browser",       NodeKind.APP,     None),
            ("Research Note", NodeKind.TASK,    None),
            ("Code Editor",   NodeKind.APP,     None),
            ("Terminal",      NodeKind.APP,     None),
            ("Git Commit",    NodeKind.STEP,    None),
            ("Deploy",        NodeKind.STEP,    None),
            ("Slack",         NodeKind.APP,     None),
        ]

        ids = []
        prev = None
        for label, kind, _ in nodes_def:
            nid = self.flow.add_node(label, kind=kind, parent_id=prev)
            ids.append(nid)
            prev = nid

        # Extra branch: Research Note also feeds Code Editor
        if len(ids) >= 4:
            self.flow.add_edge(ids[2], ids[3])

        # Camera: center on flow
        self.center_on_flow()
        log.info("Demo seeded with %d nodes", len(ids))
        return ids
