"""Air Escort entry point — desktop cursor wingman & squadron overlay."""

from __future__ import annotations

import argparse
import sys
import time

from PySide6.QtCore import QTimer
from PySide6.QtGui import QCursor, QScreen
from PySide6.QtWidgets import QApplication

from air_escort import APP_NAME
from air_escort.config import AircraftKind, AppSettings, BehaviorMode
from air_escort.overlay import ScreenOverlay
from air_escort.physics import ScreenRect, clamp
from air_escort.simulation import SimulationEngine
from air_escort.ui_panel import ControlPanel, TrayController
from air_escort.win32_utils import GlobalHotkeyPoller


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    defaults = AppSettings()
    parser = argparse.ArgumentParser(description=f"{APP_NAME} desktop cursor overlay")
    parser.add_argument(
        "--aircraft",
        choices=[k.value for k in AircraftKind],
        default=defaults.aircraft_kind.value,
        help=f"Starting aircraft type (default: {defaults.aircraft_kind.value})",
    )
    parser.add_argument(
        "--mode",
        choices=[m.value for m in BehaviorMode],
        default=defaults.mode.value,
        help=f"Starting flight/attack mode (default: {defaults.mode.value})",
    )
    parser.add_argument(
        "--squadron",
        choices=list(defaults.squadron_presets),
        default=None,
        help="Optional squadron preset to spawn on launch",
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=defaults.scale,
        help=f"Aircraft scale between 0.4 and 2.0 (default: {defaults.scale})",
    )
    parser.add_argument(
        "--speed",
        type=float,
        default=defaults.speed_multiplier,
        help=f"Speed multiplier between 0.25 and 2.5 (default: {defaults.speed_multiplier})",
    )
    parser.add_argument(
        "--opacity",
        type=float,
        default=defaults.opacity,
        help=f"Overlay opacity between 0.2 and 1.0 (default: {defaults.opacity})",
    )
    parser.add_argument(
        "--minimized",
        action="store_true",
        help="Start hidden in the system tray without opening the Flight Deck window",
    )
    return parser.parse_args(argv)


def _screen_rects(screens: list[QScreen]) -> list[ScreenRect]:
    rects: list[ScreenRect] = []
    for scr in screens:
        g = scr.geometry()
        rects.append((g.x(), g.y(), g.width(), g.height()))
    return rects or [(0, 0, 1920, 1080)]


class AirEscortApp:
    """Coordinates overlays, simulation loop, hotkeys, control panel, and tray."""

    def __init__(self, qt_app: QApplication, args: argparse.Namespace) -> None:
        self.qt_app = qt_app
        settings = AppSettings(
            aircraft_kind=AircraftKind(args.aircraft),
            mode=BehaviorMode(args.mode),
            scale=clamp(float(args.scale), 0.4, 2.0),
            speed_multiplier=clamp(float(args.speed), 0.25, 2.5),
            opacity=clamp(float(args.opacity), 0.2, 1.0),
        )
        self.sim = SimulationEngine(
            settings=settings,
            screen_rects=_screen_rects(qt_app.screens()),
        )
        if args.squadron:
            self.sim.apply_squadron_preset(args.squadron)

        cursor_pt = QCursor.pos()
        self.sim.cursor_x = float(cursor_pt.x())
        self.sim.cursor_y = float(cursor_pt.y())

        self.overlays: list[ScreenOverlay] = []
        self._rebuild_overlays()

        self.panel = ControlPanel(self.sim)
        self.panel.quit_requested.connect(self.quit)
        self.tray = TrayController(self.sim, self.panel, on_quit=self.quit)

        if not args.minimized:
            self.panel.show()

        self.hotkeys = GlobalHotkeyPoller()
        self._last_tick = time.perf_counter()

        qt_app.screenAdded.connect(lambda _s: self._rebuild_overlays())
        qt_app.screenRemoved.connect(lambda _s: self._rebuild_overlays())

        self.timer = QTimer()
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._on_tick)
        self.timer.start()

    def _rebuild_overlays(self) -> None:
        for ov in self.overlays:
            ov.hide()
            ov.deleteLater()
        self.overlays.clear()

        screens = self.qt_app.screens()
        self.sim.set_screen_rects(_screen_rects(screens))
        for scr in screens:
            ov = ScreenOverlay(scr, self.sim)
            ov.show()
            self.overlays.append(ov)

    def _handle_hotkeys(self) -> None:
        for action in self.hotkeys.poll():
            if action == "safe":
                self.sim.settings.paused = False
                self.sim.set_mode(BehaviorMode.FOLLOW)
                self.panel.sync_from_simulation()
                self.tray.sync_menu()
            elif action == "pause":
                self.sim.settings.paused = not self.sim.settings.paused
                if self.sim.settings.paused:
                    self.sim.release_snatch()
                self.panel.sync_from_simulation()
                self.tray.sync_menu()
            elif action == "mode":
                order = [
                    BehaviorMode.FOLLOW,
                    BehaviorMode.STRAFE,
                    BehaviorMode.SNATCH,
                    BehaviorMode.CHAOS,
                ]
                idx = order.index(self.sim.settings.mode)
                next_mode = order[(idx + 1) % len(order)]
                self.sim.set_mode(next_mode)
                self.panel.sync_from_simulation()
                self.tray.sync_menu()
            elif action == "quit":
                self.quit()
                return

    def _on_tick(self) -> None:
        now = time.perf_counter()
        dt = now - self._last_tick
        self._last_tick = now

        self._handle_hotkeys()

        pos = QCursor.pos()
        cx, cy = float(pos.x()), float(pos.y())

        # Never fight the user's cursor while interacting with the Flight Deck UI
        allow_interference = True
        if self.panel.isVisible() and self.panel.frameGeometry().contains(pos):
            allow_interference = False

        new_pos = self.sim.step(
            dt, cx, cy, allow_cursor_interference=allow_interference
        )
        if new_pos is not None:
            QCursor.setPos(int(round(new_pos[0])), int(round(new_pos[1])))

        for ov in self.overlays:
            ov.update()

    def quit(self) -> None:
        self.timer.stop()
        self.sim.release_snatch()
        for ov in self.overlays:
            ov.hide()
            ov.close()
        self.panel.hide()
        self.tray.tray.hide()
        self.qt_app.quit()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    qt_app = QApplication(sys.argv if argv is None else [sys.argv[0], *argv])
    qt_app.setApplicationName(APP_NAME)
    qt_app.setQuitOnLastWindowClosed(False)

    controller = AirEscortApp(qt_app, args)
    # Keep a strong reference while Qt runs
    qt_app.setProperty("_air_escort_controller", controller)
    return qt_app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
