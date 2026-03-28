"""
FlowState OS – Flow Graph Builder

Builds and maintains the dynamic flow graph:
  nodes = workflow steps / tasks / apps
  edges = causal or temporal relationships

Uses networkx under the hood; the C++ Scene is the authoritative
render representation. FlowBuilder keeps the logical graph in sync.
"""

from __future__ import annotations

import math
import time
import uuid
import logging
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Dict, List, Optional, Tuple

import networkx as nx

log = logging.getLogger(__name__)


class NodeKind(Enum):
    GENERIC = 0
    APP     = 1
    TASK    = 2
    SESSION = 3
    STEP    = 4


@dataclass
class FlowNode:
    id:       str
    kind:     NodeKind = NodeKind.GENERIC
    label:    str      = ""
    metadata: dict     = field(default_factory=dict)
    created:  float    = field(default_factory=time.time)

    # Layout hints (set by auto-layout algorithm)
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    w: float = 280.0
    h: float = 180.0


@dataclass
class FlowEdge:
    source:   str
    target:   str
    weight:   float = 1.0
    animated: bool  = True
    label:    str   = ""


class FlowBuilder:
    """
    Manages the logical flow graph and auto-layout.
    Emits layout positions that the UI uses to place C++ Scene nodes.
    """

    # Horizontal spacing between nodes in the flow
    H_SPACING = 380.0
    V_SPACING = 260.0
    # Depth step per hierarchy level
    Z_STEP    = 2.0

    def __init__(self):
        self._graph: nx.DiGraph = nx.DiGraph()
        self._nodes: Dict[str, FlowNode] = {}
        self._edges: List[FlowEdge] = []
        self._active_id: Optional[str] = None
        self._groups: Dict[str, List[str]] = {}     # group_id → [node_ids]
        self._on_change_callbacks = []

    # ── Node management ────────────────────────────────────────────────────

    def add_node(self,
                 label:    str,
                 kind:     NodeKind = NodeKind.GENERIC,
                 metadata: Optional[dict] = None,
                 parent_id: Optional[str] = None,
                 w: float = 280.0,
                 h: float = 180.0) -> str:
        nid = f"fn_{uuid.uuid4().hex[:8]}"
        node = FlowNode(
            id=nid,
            kind=kind,
            label=label,
            metadata=metadata or {},
            w=w, h=h,
        )
        self._nodes[nid] = node
        self._graph.add_node(nid)

        # Auto-connect to previous active node
        if parent_id and parent_id in self._nodes:
            self.add_edge(parent_id, nid)
        elif self._active_id and self._active_id in self._nodes:
            self.add_edge(self._active_id, nid)

        self._active_id = nid
        self._relayout()
        self._notify()
        return nid

    def remove_node(self, node_id: str):
        if node_id not in self._nodes:
            return
        del self._nodes[node_id]
        self._graph.remove_node(node_id)
        self._edges = [e for e in self._edges
                       if e.source != node_id and e.target != node_id]
        if self._active_id == node_id:
            self._active_id = None
        self._relayout()
        self._notify()

    def set_active(self, node_id: str):
        self._active_id = node_id

    def get_active(self) -> Optional[str]:
        return self._active_id

    # ── Edge management ───────────────────────────────────────────────────

    def add_edge(self, source: str, target: str,
                 weight: float = 1.0, animated: bool = True):
        if source == target:
            return
        if self._graph.has_edge(source, target):
            return
        self._graph.add_edge(source, target, weight=weight)
        self._edges.append(FlowEdge(source, target, weight=weight, animated=animated))
        self._notify()

    def remove_edge(self, source: str, target: str):
        if self._graph.has_edge(source, target):
            self._graph.remove_edge(source, target)
        self._edges = [e for e in self._edges
                       if not (e.source == source and e.target == target)]
        self._notify()

    # ── Groups ────────────────────────────────────────────────────────────

    def create_group(self, name: str, node_ids: List[str]) -> str:
        gid = f"grp_{uuid.uuid4().hex[:6]}"
        self._groups[gid] = [n for n in node_ids if n in self._nodes]
        return gid

    # ── Queries ───────────────────────────────────────────────────────────

    @property
    def nodes(self) -> Dict[str, FlowNode]:
        return self._nodes

    @property
    def edges(self) -> List[FlowEdge]:
        return self._edges

    def get_node(self, node_id: str) -> Optional[FlowNode]:
        return self._nodes.get(node_id)

    def get_predecessors(self, node_id: str) -> List[str]:
        return list(self._graph.predecessors(node_id))

    def get_successors(self, node_id: str) -> List[str]:
        return list(self._graph.successors(node_id))

    def get_path(self, source: str, target: str) -> List[str]:
        try:
            return nx.shortest_path(self._graph, source, target)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return []

    def get_workflow_sequence(self) -> List[str]:
        """Topologically sorted node ids."""
        try:
            return list(nx.topological_sort(self._graph))
        except nx.NetworkXUnfeasible:
            return list(self._nodes.keys())

    # ── Layout ────────────────────────────────────────────────────────────

    def _relayout(self):
        """
        Assign (x, y, z) positions.
        Uses a multi-row horizontal layout:
          - Primary workflow chain: left-to-right (increasing x)
          - Sub-tasks / branches: offset in Y
          - Z increases with graph depth (for parallax layering)
        """
        if not self._nodes:
            return

        # Hierarchical layout using networkx
        try:
            pos = nx.nx_agraph.graphviz_layout(self._graph, prog="dot")
        except Exception:
            pos = self._fallback_layout()

        # Normalise & scale
        if pos:
            xs = [p[0] for p in pos.values()]
            ys = [p[1] for p in pos.values()]
            min_x, max_x = min(xs), max(xs)
            min_y, max_y = min(ys), max(ys)
            span_x = max(max_x - min_x, 1.0)
            span_y = max(max_y - min_y, 1.0)
            n = len(pos)
            canvas_w = max(n * self.H_SPACING, 1200.0)
            canvas_h = max(n * 0.5 * self.V_SPACING, 600.0)

            for nid, (px, py) in pos.items():
                if nid in self._nodes:
                    nx_norm = (px - min_x) / span_x
                    ny_norm = (py - min_y) / span_y
                    self._nodes[nid].x = (nx_norm - 0.5) * canvas_w
                    self._nodes[nid].y = (ny_norm - 0.5) * canvas_h

        # Assign z-depth by topological rank
        try:
            for rank, nid in enumerate(nx.topological_sort(self._graph)):
                if nid in self._nodes:
                    self._nodes[nid].z = rank * self.Z_STEP
        except nx.NetworkXUnfeasible:
            pass

    def _fallback_layout(self) -> Dict[str, Tuple[float, float]]:
        """Simple horizontal chain layout when graphviz is unavailable."""
        pos = {}
        try:
            order = list(nx.topological_sort(self._graph))
        except nx.NetworkXUnfeasible:
            order = list(self._nodes.keys())

        # Find branches (nodes with multiple predecessors or successors)
        row: Dict[str, int] = {}
        col: Dict[str, int] = {}
        for i, nid in enumerate(order):
            preds = list(self._graph.predecessors(nid))
            if not preds:
                row[nid] = 0
                col[nid] = i
            else:
                # Same row as predecessor, or new row if siblings exist
                pred_row = row.get(preds[0], 0)
                siblings = list(self._graph.successors(preds[0]))
                own_idx  = siblings.index(nid) if nid in siblings else 0
                row[nid] = pred_row + own_idx
                pred_col = col.get(preds[0], 0)
                col[nid] = pred_col + 1

        for nid in order:
            c = col.get(nid, 0)
            r = row.get(nid, 0)
            pos[nid] = (c * self.H_SPACING, -r * self.V_SPACING)
        return pos

    # ── Change notifications ──────────────────────────────────────────────

    def on_change(self, callback):
        """Register a callback(flow_builder) called on graph changes."""
        self._on_change_callbacks.append(callback)

    def _notify(self):
        for cb in self._on_change_callbacks:
            try:
                cb(self)
            except Exception as exc:
                log.exception("FlowBuilder callback error: %s", exc)

    # ── Serialisation ────────────────────────────────────────────────────

    def to_dict(self) -> dict:
        return {
            "nodes": [
                {
                    "id":    n.id,
                    "kind":  n.kind.name,
                    "label": n.label,
                    "x": n.x, "y": n.y, "z": n.z,
                    "w": n.w, "h": n.h,
                    "metadata": n.metadata,
                }
                for n in self._nodes.values()
            ],
            "edges": [
                {"source": e.source, "target": e.target,
                 "weight": e.weight, "animated": e.animated}
                for e in self._edges
            ],
            "active": self._active_id,
        }
