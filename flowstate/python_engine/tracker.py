"""
FlowState OS – Action Tracker

Records every user action and maps it to flow graph mutations.
Provides an undo stack and history timeline.
"""

from __future__ import annotations

import time
import logging
from collections import deque
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable, Deque, Dict, List, Optional

log = logging.getLogger(__name__)


class ActionKind(Enum):
    # Navigation
    NAVIGATE      = auto()
    ZOOM_IN       = auto()
    ZOOM_OUT      = auto()
    PAN           = auto()
    # Nodes
    NODE_CREATE   = auto()
    NODE_DELETE   = auto()
    NODE_MOVE     = auto()
    NODE_FOCUS    = auto()
    NODE_EXPAND   = auto()
    NODE_COLLAPSE = auto()
    # Flow
    EDGE_CREATE   = auto()
    EDGE_DELETE   = auto()
    GROUP_CREATE  = auto()
    # Commands
    COMMAND       = auto()
    SEARCH        = auto()
    # Application
    APP_OPEN      = auto()
    APP_CLOSE     = auto()


@dataclass
class Action:
    kind:      ActionKind
    timestamp: float = field(default_factory=time.time)
    payload:   Dict[str, Any] = field(default_factory=dict)
    node_id:   Optional[str]  = None
    undoable:  bool = True

    # For undo: store inverse action
    _undo_fn: Optional[Callable] = field(default=None, repr=False)


class ActionTracker:
    """
    Records actions, maintains undo/redo stacks,
    and drives automatic flow-graph updates via registered handlers.
    """

    MAX_HISTORY = 500

    def __init__(self, flow_builder=None):
        self._history: Deque[Action]  = deque(maxlen=self.MAX_HISTORY)
        self._undo_stack: List[Action] = []
        self._redo_stack: List[Action] = []
        self._handlers: Dict[ActionKind, List[Callable]] = {}
        self._flow_builder = flow_builder
        self._recording = True

    # ── Registration ─────────────────────────────────────────────────────

    def register(self, kind: ActionKind, handler: Callable[[Action], None]):
        """Register a handler for a specific action kind."""
        self._handlers.setdefault(kind, []).append(handler)

    def set_flow_builder(self, fb):
        self._flow_builder = fb

    # ── Recording ────────────────────────────────────────────────────────

    def record(self, kind: ActionKind,
               payload: Optional[Dict] = None,
               node_id: Optional[str] = None,
               undo_fn: Optional[Callable] = None) -> Action:
        """Record and dispatch an action."""
        if not self._recording:
            return Action(kind=kind)

        action = Action(
            kind=kind,
            payload=payload or {},
            node_id=node_id,
            undoable=undo_fn is not None,
            _undo_fn=undo_fn,
        )
        self._history.append(action)

        if action.undoable:
            self._undo_stack.append(action)
            self._redo_stack.clear()

        # Dispatch to handlers
        for handler in self._handlers.get(kind, []):
            try:
                handler(action)
            except Exception as exc:
                log.exception("Action handler error (%s): %s", kind, exc)

        # Auto-create flow node for meaningful actions
        self._auto_flow(action)

        return action

    # ── Undo / Redo ──────────────────────────────────────────────────────

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        action = self._undo_stack.pop()
        if action._undo_fn:
            try:
                action._undo_fn()
                self._redo_stack.append(action)
                return True
            except Exception as exc:
                log.exception("Undo failed: %s", exc)
        return False

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        action = self._redo_stack.pop()
        # Re-record without adding to undo stack
        self._recording = False
        try:
            for handler in self._handlers.get(action.kind, []):
                handler(action)
        finally:
            self._recording = True
        self._undo_stack.append(action)
        return True

    # ── Queries ──────────────────────────────────────────────────────────

    @property
    def history(self) -> List[Action]:
        return list(self._history)

    def recent(self, n: int = 10) -> List[Action]:
        hist = list(self._history)
        return hist[-n:]

    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    # ── Auto flow-graph sync ──────────────────────────────────────────────

    _AUTO_FLOW_KINDS = {
        ActionKind.APP_OPEN,
        ActionKind.COMMAND,
        ActionKind.SEARCH,
        ActionKind.NODE_CREATE,
    }

    def _auto_flow(self, action: Action):
        if self._flow_builder is None:
            return
        if action.kind not in self._AUTO_FLOW_KINDS:
            return
        label = action.payload.get("label") or action.kind.name.replace("_", " ").title()
        from .flow_builder import NodeKind
        kind_map = {
            ActionKind.APP_OPEN:    NodeKind.APP,
            ActionKind.COMMAND:     NodeKind.STEP,
            ActionKind.SEARCH:      NodeKind.STEP,
            ActionKind.NODE_CREATE: NodeKind.TASK,
        }
        node_kind = kind_map.get(action.kind, NodeKind.GENERIC)
        self._flow_builder.add_node(
            label=label,
            kind=node_kind,
            metadata={"action": action.kind.name,
                       "ts": action.timestamp,
                       **action.payload},
        )
