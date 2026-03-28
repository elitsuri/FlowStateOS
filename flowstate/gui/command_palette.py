"""
FlowState OS – Command Palette

Floating, translucent command palette with:
  • Fuzzy matching against built-in commands
  • English + Hebrew (RTL) text input
  • Animated slide-in / slide-out
  • Keyboard navigation (arrows + Enter)
"""

from __future__ import annotations

import difflib
import logging
from typing import Callable, List, Optional, Tuple

from PySide6.QtCore import (Qt, QPropertyAnimation, QEasingCurve,
                              QTimer, QSize, Signal, QRect)
from PySide6.QtGui  import (QColor, QFont, QFontDatabase, QIcon,
                              QKeyEvent, QPainter, QPalette, QTextOption)
from PySide6.QtWidgets import (
    QApplication, QFrame, QGraphicsDropShadowEffect,
    QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QSizePolicy, QVBoxLayout, QWidget,
)

log = logging.getLogger(__name__)

# ── Built-in command catalogue ────────────────────────────────────────────────

BUILTIN_COMMANDS: List[Tuple[str, str]] = [
    # (display, english keyword list)
    ("Open Browser",           "browser web internet open"),
    ("Open Terminal",          "terminal shell bash cmd"),
    ("Open Code Editor",       "code editor vscode ide"),
    ("New Task",               "task new create todo"),
    ("New Session",            "session new start"),
    ("Center View",            "center fit view reset"),
    ("Zoom In",                "zoom in +"),
    ("Zoom Out",               "zoom out -"),
    ("Clear Flow",             "clear reset flow"),
    ("Toggle Overlay",         "overlay hud toggle"),
    ("Show History",           "history timeline actions"),
    ("פתח דפדפן",             "browser פתח דפדפן"),
    ("פתח טרמינל",            "terminal טרמינל"),
    ("פתח עורך קוד",          "code editor קוד עורך"),
    ("משימה חדשה",            "task new משימה חדשה"),
    ("מרכז תצוגה",            "center מרכז"),
]


class CommandPalette(QWidget):
    """
    Floating command palette widget.
    Parent should be the main window so it can be centred.
    """

    command_submitted = Signal(str)    # emitted when user submits a command
    closed            = Signal()

    # ── Geometry ──────────────────────────────────────────────────────────
    PALETTE_W = 680
    PALETTE_H = 420
    MAX_ITEMS  = 8

    def __init__(self, parent: QWidget, on_command: Optional[Callable] = None):
        super().__init__(parent)
        self._on_command = on_command
        self._visible    = False
        self._selected   = 0

        self.setFixedSize(self.PALETTE_W, self.PALETTE_H)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.SubWindow)
        self._build_ui()
        self._build_animation()
        self.hide()

    # ── UI construction ───────────────────────────────────────────────────

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Frosted glass container
        self._container = QFrame(self)
        self._container.setObjectName("PaletteContainer")
        self._container.setStyleSheet("""
            QFrame#PaletteContainer {
                background: rgba(12, 14, 22, 210);
                border: 1px solid rgba(80, 120, 220, 130);
                border-radius: 14px;
            }
        """)
        layout.addWidget(self._container)

        inner = QVBoxLayout(self._container)
        inner.setContentsMargins(16, 14, 16, 14)
        inner.setSpacing(8)

        # Search input
        self._input = QLineEdit()
        self._input.setPlaceholderText("Type a command or search…  /  הקלד פקודה…")
        self._input.setStyleSheet("""
            QLineEdit {
                background: rgba(255,255,255,12);
                border: 1px solid rgba(100,140,255,120);
                border-radius: 8px;
                color: #E8EAF6;
                font-size: 17px;
                padding: 10px 14px;
                selection-background-color: rgba(80,120,255,150);
            }
            QLineEdit:focus {
                border-color: rgba(120,160,255,200);
                background: rgba(255,255,255,18);
            }
        """)
        self._input.textChanged.connect(self._on_text_changed)
        self._input.installEventFilter(self)
        inner.addWidget(self._input)

        # Results list
        self._list = QListWidget()
        self._list.setStyleSheet("""
            QListWidget {
                background: transparent;
                border: none;
                outline: none;
            }
            QListWidget::item {
                color: #C8D0F0;
                font-size: 15px;
                padding: 9px 12px;
                border-radius: 6px;
            }
            QListWidget::item:selected,
            QListWidget::item:hover {
                background: rgba(80,120,255,70);
                color: #FFFFFF;
            }
        """)
        self._list.setFocusPolicy(Qt.NoFocus)
        self._list.itemActivated.connect(self._on_item_activated)
        inner.addWidget(self._list)

        # Status / hint line
        self._hint = QLabel("↑↓ navigate   Enter execute   Esc close")
        self._hint.setStyleSheet("""
            color: rgba(150, 160, 200, 130);
            font-size: 11px;
            padding: 2px 4px;
        """)
        self._hint.setAlignment(Qt.AlignCenter)
        inner.addWidget(self._hint)

        # Drop shadow
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(40)
        shadow.setColor(QColor(30, 60, 180, 160))
        shadow.setOffset(0, 8)
        self._container.setGraphicsEffect(shadow)

        self._populate_list("")

    def _build_animation(self):
        self._anim = QPropertyAnimation(self, b"geometry")
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    # ── Public API ────────────────────────────────────────────────────────

    def toggle(self):
        if self._visible:
            self.close_palette()
        else:
            self.open_palette()

    def open_palette(self):
        if self._visible:
            return
        self._visible = True
        self._reposition()
        self.show()
        self.raise_()
        self._input.clear()
        self._input.setFocus()
        self._animate_in()

    def close_palette(self):
        if not self._visible:
            return
        self._visible = False
        self._animate_out()

    # ── Matching ─────────────────────────────────────────────────────────

    def _fuzzy_match(self, query: str) -> List[str]:
        if not query.strip():
            return [c[0] for c in BUILTIN_COMMANDS[:self.MAX_ITEMS]]
        q = query.lower()
        results = []
        for display, keywords in BUILTIN_COMMANDS:
            combined = (display + " " + keywords).lower()
            ratio = difflib.SequenceMatcher(None, q, combined).ratio()
            if q in combined or ratio > 0.35:
                results.append((ratio, display))
        results.sort(key=lambda x: -x[0])
        return [r[1] for r in results[:self.MAX_ITEMS]]

    def _populate_list(self, query: str):
        self._list.clear()
        matches = self._fuzzy_match(query)
        for text in matches:
            item = QListWidgetItem(text)
            # RTL support: detect Hebrew chars
            if any('\u0590' <= c <= '\u05FF' for c in text):
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self._list.addItem(item)
        if self._list.count() > 0:
            self._list.setCurrentRow(0)
            self._selected = 0

    # ── Slots ─────────────────────────────────────────────────────────────

    def _on_text_changed(self, text: str):
        self._populate_list(text)

    def _on_item_activated(self, item: QListWidgetItem):
        self._submit(item.text())

    def _submit(self, text: str):
        cmd = text.strip()
        if not cmd:
            return
        log.info("Command: %s", cmd)
        self.command_submitted.emit(cmd)
        if self._on_command:
            self._on_command(cmd)
        self.close_palette()

    # ── Keyboard navigation ───────────────────────────────────────────────

    def eventFilter(self, obj, event):
        if obj is self._input and isinstance(event, QKeyEvent):
            key = event.key()
            count = self._list.count()
            if key == Qt.Key_Down:
                self._selected = min(self._selected + 1, count - 1)
                self._list.setCurrentRow(self._selected)
                return True
            elif key == Qt.Key_Up:
                self._selected = max(self._selected - 1, 0)
                self._list.setCurrentRow(self._selected)
                return True
            elif key in (Qt.Key_Return, Qt.Key_Enter):
                item = self._list.currentItem()
                if item:
                    self._submit(item.text())
                elif self._input.text().strip():
                    self._submit(self._input.text())
                return True
            elif key == Qt.Key_Escape:
                self.close_palette()
                return True
        return super().eventFilter(obj, event)

    # ── Layout & animation ───────────────────────────────────────────────

    def _reposition(self):
        parent = self.parentWidget()
        if parent:
            pw, ph = parent.width(), parent.height()
        else:
            pw, ph = 1280, 720
        x = (pw - self.PALETTE_W) // 2
        y = int(ph * 0.15)
        self.setGeometry(x, y, self.PALETTE_W, self.PALETTE_H)

    def _animate_in(self):
        start = self.geometry()
        end   = start
        start_shifted = QRect(start.x(), start.y() - 20,
                               start.width(), start.height())
        self._anim.setStartValue(start_shifted)
        self._anim.setEndValue(end)
        self._anim.start()

    def _animate_out(self):
        start = self.geometry()
        end   = QRect(start.x(), start.y() - 20, start.width(), start.height())
        self._anim.setStartValue(start)
        self._anim.setEndValue(end)
        self._anim.finished.connect(self.hide)
        self._anim.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._visible:
            self._reposition()
