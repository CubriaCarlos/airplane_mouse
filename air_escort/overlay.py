"""Transparent, always-on-top, click-through screen overlay widget."""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QPainter, QPaintEvent, QScreen, QShowEvent
from PySide6.QtWidgets import QWidget

from .renderer import render_scene
from .simulation import SimulationEngine
from .win32_utils import make_window_clickthrough


class ScreenOverlay(QWidget):
    """Covers a single QScreen with a click-through transparent drawing surface."""

    def __init__(self, screen: QScreen, sim: SimulationEngine) -> None:
        super().__init__(None)
        self._sim = sim
        self._screen_rect: QRect = screen.geometry()

        self.setWindowTitle("Air Escort Overlay")
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setGeometry(self._screen_rect)

    def sync_screen_geometry(self, screen: QScreen) -> None:
        self._screen_rect = screen.geometry()
        self.setGeometry(self._screen_rect)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        make_window_clickthrough(int(self.winId()))

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.translate(-self._screen_rect.x(), -self._screen_rect.y())
        render_scene(painter, self._sim, self._screen_rect)
        painter.end()
