"""Aviation-themed Control Panel window and System Tray controller."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSlider,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME
from .config import AircraftKind, BehaviorMode
from .renderer import create_tray_icon
from .simulation import MAX_SQUADRON_SIZE, SimulationEngine

PANEL_QSS = """
QWidget#ControlPanel {
    background-color: #111722;
    color: #e8f0fc;
    font-family: "Segoe UI", sans-serif;
    font-size: 12px;
}
QLabel {
    color: #e8f0fc;
}
QLabel#ValueLabel {
    color: #ffffff;
    font-weight: 600;
}
QGroupBox {
    border: 1px solid #2b3b54;
    border-radius: 8px;
    margin-top: 12px;
    padding: 10px 8px 8px 8px;
    font-weight: 600;
    color: #9ec5ff;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 5px;
}
QPushButton {
    background-color: #1b2536;
    color: #eef4ff;
    border: 1px solid #354969;
    border-radius: 6px;
    padding: 6px 10px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #24334b;
    border-color: #5a8fd4;
}
QPushButton:checked {
    background-color: #1e5fa8;
    border-color: #79b8ff;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#DangerBtn {
    background-color: #3a1f24;
    border-color: #8c404d;
    color: #ffe0e3;
}
QPushButton#DangerBtn:hover {
    background-color: #542830;
}
QCheckBox {
    spacing: 7px;
    color: #f0f5ff;
}
QCheckBox::indicator {
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid #5a7396;
    background-color: #182233;
}
QCheckBox::indicator:hover {
    border-color: #82b3f0;
}
QCheckBox::indicator:checked {
    background-color: #2176d2;
    border-color: #79b8ff;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #2b3b54;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #6ab2ff;
    width: 14px;
    margin: -4px 0;
    border-radius: 7px;
}
QLabel#HeaderTitle {
    font-size: 16px;
    font-weight: 700;
    color: #ffffff;
}
QLabel#SubtleLabel {
    color: #b5c7e0;
    font-size: 11px;
}
"""


class ControlPanel(QWidget):
    """Compact flight deck control window for configuring Air Escort."""

    state_changed = Signal()
    quit_requested = Signal()

    def __init__(self, sim: SimulationEngine) -> None:
        super().__init__(None)
        self._sim = sim
        self._syncing = False

        self.setObjectName("ControlPanel")
        self.setWindowTitle(f"{APP_NAME} — Flight Deck")
        self.setWindowIcon(create_tray_icon())
        self.setFixedWidth(410)
        self.setStyleSheet(PANEL_QSS)

        self._aircraft_buttons: dict[AircraftKind, QPushButton] = {}
        self._mode_buttons: dict[BehaviorMode, QPushButton] = {}

        self._build_ui()
        self.sync_from_simulation()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        # Header
        header_row = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("AIR ESCORT")
        title.setObjectName("HeaderTitle")
        subtitle = QLabel("Desktop cursor wingman & squadron overlay")
        subtitle.setObjectName("SubtleLabel")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header_row.addLayout(title_col)
        header_row.addStretch(1)

        self._fleet_badge = QLabel("1 Active")
        self._fleet_badge.setStyleSheet(
            "background:#1a2b42; color:#7ec2ff; border:1px solid #355887; "
            "border-radius:10px; padding:3px 9px; font-weight:600;"
        )
        header_row.addWidget(self._fleet_badge)
        root.addLayout(header_row)

        # Single aircraft selector
        craft_group = QGroupBox("Primary Aircraft (Reset to 1)")
        craft_row = QHBoxLayout(craft_group)
        craft_row.setSpacing(6)
        for kind in (
            AircraftKind.FIGHTER_JET,
            AircraftKind.PROP_PLANE,
            AircraftKind.HELICOPTER,
        ):
            btn = QPushButton(kind.label)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, k=kind: self._on_select_single(k))
            self._aircraft_buttons[kind] = btn
            craft_row.addWidget(btn)
        root.addWidget(craft_group)

        # Behavior mode selector
        mode_group = QGroupBox("Flight && Attack Mode")
        mode_grid = QGridLayout(mode_group)
        mode_grid.setSpacing(6)
        modes = [
            BehaviorMode.FOLLOW,
            BehaviorMode.STRAFE,
            BehaviorMode.SNATCH,
            BehaviorMode.CHAOS,
        ]
        for idx, mode in enumerate(modes):
            btn = QPushButton(mode.label.replace("&", "&&"))
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, m=mode: self._on_select_mode(m))
            self._mode_buttons[mode] = btn
            mode_grid.addWidget(btn, idx // 2, idx % 2)
        root.addWidget(mode_group)

        # Squadron controls
        squad_group = QGroupBox("Squadron Mode")
        squad_layout = QVBoxLayout(squad_group)
        squad_layout.setSpacing(6)

        preset_row = QHBoxLayout()
        for preset_id, label in (
            ("escort", "Escort"),
            ("v_flight", "3-Jet V"),
            ("mixed", "Mixed 3"),
            ("swarm", "Swarm 5"),
        ):
            btn = QPushButton(label)
            btn.clicked.connect(
                lambda _=False, p=preset_id: self._on_preset(p)
            )
            preset_row.addWidget(btn)
        squad_layout.addLayout(preset_row)

        add_row = QHBoxLayout()
        for kind, text in (
            (AircraftKind.FIGHTER_JET, "+ Jet"),
            (AircraftKind.PROP_PLANE, "+ Prop"),
            (AircraftKind.HELICOPTER, "+ Heli"),
        ):
            btn = QPushButton(text)
            btn.clicked.connect(lambda _=False, k=kind: self._on_add_craft(k))
            add_row.addWidget(btn)

        remove_btn = QPushButton("- Remove")
        remove_btn.clicked.connect(self._on_remove_craft)
        add_row.addWidget(remove_btn)
        squad_layout.addLayout(add_row)
        root.addWidget(squad_group)

        # Toggles & Sliders
        tune_group = QGroupBox("Flight Tuning && Safety")
        tune_layout = QVBoxLayout(tune_group)
        tune_layout.setSpacing(8)

        check_row = QHBoxLayout()
        self._chk_knockback = QCheckBox("Blast Knockback")
        self._chk_knockback.toggled.connect(self._on_toggles_changed)
        self._chk_effects = QCheckBox("Effects && Contrails")
        self._chk_effects.toggled.connect(self._on_toggles_changed)
        self._chk_paused = QCheckBox("Paused")
        self._chk_paused.toggled.connect(self._on_toggles_changed)
        check_row.addWidget(self._chk_knockback)
        check_row.addWidget(self._chk_effects)
        check_row.addWidget(self._chk_paused)
        tune_layout.addLayout(check_row)

        self._slider_scale, self._lbl_scale = self._make_slider_row(
            tune_layout, "Scale", 40, 200, self._on_sliders_changed
        )
        self._slider_speed, self._lbl_speed = self._make_slider_row(
            tune_layout, "Speed", 25, 250, self._on_sliders_changed
        )
        self._slider_opacity, self._lbl_opacity = self._make_slider_row(
            tune_layout, "Opacity", 20, 100, self._on_sliders_changed
        )
        root.addWidget(tune_group)

        # Hotkey hint & actions
        hotkeys = QLabel(
            "Hotkeys: Ctrl+Alt+S Safe Follow  |  Ctrl+Alt+P Pause\n"
            "Ctrl+Alt+M Cycle Mode  |  Ctrl+Alt+Q Quit"
        )
        hotkeys.setObjectName("SubtleLabel")
        hotkeys.setWordWrap(True)
        root.addWidget(hotkeys)

        footer = QHBoxLayout()
        hide_btn = QPushButton("Hide to Tray")
        hide_btn.clicked.connect(self.hide)
        quit_btn = QPushButton("Quit Air Escort")
        quit_btn.setObjectName("DangerBtn")
        quit_btn.clicked.connect(self.quit_requested.emit)
        footer.addWidget(hide_btn)
        footer.addStretch(1)
        footer.addWidget(quit_btn)
        root.addLayout(footer)

    def _make_slider_row(
        self,
        parent_layout: QVBoxLayout,
        label_text: str,
        low: int,
        high: int,
        callback: Callable[[], None],
    ) -> tuple[QSlider, QLabel]:
        row = QHBoxLayout()
        lbl = QLabel(label_text)
        lbl.setFixedWidth(56)
        slider = QSlider(Qt.Horizontal)
        slider.setRange(low, high)
        slider.valueChanged.connect(lambda _: callback())
        val_lbl = QLabel("")
        val_lbl.setObjectName("ValueLabel")
        val_lbl.setFixedWidth(44)
        val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(lbl)
        row.addWidget(slider)
        row.addWidget(val_lbl)
        parent_layout.addLayout(row)
        return slider, val_lbl

    def sync_from_simulation(self) -> None:
        self._syncing = True
        try:
            s = self._sim.settings
            single_kind = (
                self._sim.aircraft[0].kind
                if len(self._sim.aircraft) == 1
                else None
            )
            for kind, btn in self._aircraft_buttons.items():
                btn.setChecked(kind == single_kind)

            for mode, btn in self._mode_buttons.items():
                btn.setChecked(mode == s.mode)

            self._chk_knockback.setChecked(s.knockback_enabled)
            self._chk_effects.setChecked(s.show_effects)
            self._chk_paused.setChecked(s.paused)

            self._slider_scale.setValue(int(round(s.scale * 100)))
            self._lbl_scale.setText(f"{s.scale:.2f}x")
            self._slider_speed.setValue(int(round(s.speed_multiplier * 100)))
            self._lbl_speed.setText(f"{s.speed_multiplier:.2f}x")
            self._slider_opacity.setValue(int(round(s.opacity * 100)))
            self._lbl_opacity.setText(f"{int(round(s.opacity * 100))}%")

            count = len(self._sim.aircraft)
            self._fleet_badge.setText(
                f"{count}/{MAX_SQUADRON_SIZE} Active"
            )
        finally:
            self._syncing = False

    def _on_select_single(self, kind: AircraftKind) -> None:
        if self._syncing:
            return
        self._sim.set_single_aircraft(kind)
        self.sync_from_simulation()
        self.state_changed.emit()

    def _on_select_mode(self, mode: BehaviorMode) -> None:
        if self._syncing:
            return
        self._sim.set_mode(mode)
        self.sync_from_simulation()
        self.state_changed.emit()

    def _on_preset(self, preset: str) -> None:
        if self._syncing:
            return
        self._sim.apply_squadron_preset(preset)
        self.sync_from_simulation()
        self.state_changed.emit()

    def _on_add_craft(self, kind: AircraftKind) -> None:
        if self._syncing:
            return
        self._sim.add_aircraft(kind)
        self.sync_from_simulation()
        self.state_changed.emit()

    def _on_remove_craft(self) -> None:
        if self._syncing:
            return
        self._sim.remove_last_aircraft()
        self.sync_from_simulation()
        self.state_changed.emit()

    def _on_toggles_changed(self) -> None:
        if self._syncing:
            return
        self._sim.settings.knockback_enabled = self._chk_knockback.isChecked()
        self._sim.settings.show_effects = self._chk_effects.isChecked()
        self._sim.settings.paused = self._chk_paused.isChecked()
        if self._sim.settings.paused:
            self._sim.release_snatch()
        self.state_changed.emit()

    def _on_sliders_changed(self) -> None:
        if self._syncing:
            return
        s = self._sim.settings
        s.scale = self._slider_scale.value() / 100.0
        s.speed_multiplier = self._slider_speed.value() / 100.0
        s.opacity = self._slider_opacity.value() / 100.0
        self._lbl_scale.setText(f"{s.scale:.2f}x")
        self._lbl_speed.setText(f"{s.speed_multiplier:.2f}x")
        self._lbl_opacity.setText(f"{int(round(s.opacity * 100))}%")
        self.state_changed.emit()

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()
        self.hide()


class TrayController(QObject):
    """System tray icon + quick menu synced with SimulationEngine & ControlPanel."""

    def __init__(
        self,
        sim: SimulationEngine,
        panel: ControlPanel,
        on_quit: Callable[[], None],
    ) -> None:
        super().__init__(None)
        self._sim = sim
        self._panel = panel
        self._on_quit = on_quit

        self.tray = QSystemTrayIcon(create_tray_icon(), self)
        self.tray.setToolTip(f"{APP_NAME} — Click to open Flight Deck")
        self.tray.activated.connect(self._on_activated)

        self._menu = QMenu()
        self._mode_actions: dict[BehaviorMode, QAction] = {}
        self._build_menu()
        self.tray.setContextMenu(self._menu)
        self.tray.show()

        self._panel.state_changed.connect(self.sync_menu)
        self.sync_menu()

    def _build_menu(self) -> None:
        open_act = QAction("Open Flight Deck", self._menu)
        open_act.triggered.connect(self._toggle_panel)
        self._menu.addAction(open_act)
        self._menu.addSeparator()

        craft_menu = self._menu.addMenu("Single Aircraft")
        for kind in (
            AircraftKind.FIGHTER_JET,
            AircraftKind.PROP_PLANE,
            AircraftKind.HELICOPTER,
        ):
            act = QAction(kind.label, craft_menu)
            act.triggered.connect(lambda _=False, k=kind: self._set_single(k))
            craft_menu.addAction(act)

        mode_menu = self._menu.addMenu("Mode")
        mode_group = QActionGroup(mode_menu)
        for mode in (
            BehaviorMode.FOLLOW,
            BehaviorMode.STRAFE,
            BehaviorMode.SNATCH,
            BehaviorMode.CHAOS,
        ):
            act = QAction(mode.label, mode_menu, checkable=True)
            act.triggered.connect(lambda _=False, m=mode: self._set_mode(m))
            mode_group.addAction(act)
            mode_menu.addAction(act)
            self._mode_actions[mode] = act

        squad_menu = self._menu.addMenu("Squadron Presets")
        for preset_id, label in (
            ("escort", "Escort (Jet + Heli)"),
            ("v_flight", "3-Jet V-Flight"),
            ("mixed", "Mixed Wing (Jet + Prop + Heli)"),
            ("swarm", "Full Swarm (5 Aircraft)"),
        ):
            act = QAction(label, squad_menu)
            act.triggered.connect(lambda _=False, p=preset_id: self._set_preset(p))
            squad_menu.addAction(act)

        self._menu.addSeparator()
        self._knockback_act = QAction("Blast Knockback", self._menu, checkable=True)
        self._knockback_act.triggered.connect(self._toggle_knockback)
        self._menu.addAction(self._knockback_act)

        self._pause_act = QAction("Pause (Ctrl+Alt+P)", self._menu, checkable=True)
        self._pause_act.triggered.connect(self._toggle_pause)
        self._menu.addAction(self._pause_act)

        self._menu.addSeparator()
        quit_act = QAction("Quit (Ctrl+Alt+Q)", self._menu)
        quit_act.triggered.connect(self._on_quit)
        self._menu.addAction(quit_act)

    def sync_menu(self) -> None:
        s = self._sim.settings
        for mode, act in self._mode_actions.items():
            act.setChecked(mode == s.mode)
        self._knockback_act.setChecked(s.knockback_enabled)
        self._pause_act.setChecked(s.paused)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._toggle_panel()

    def _toggle_panel(self) -> None:
        if self._panel.isVisible():
            self._panel.hide()
        else:
            self._panel.sync_from_simulation()
            self._panel.show()
            self._panel.raise_()
            self._panel.activateWindow()

    def _set_single(self, kind: AircraftKind) -> None:
        self._sim.set_single_aircraft(kind)
        self._panel.sync_from_simulation()
        self.sync_menu()

    def _set_mode(self, mode: BehaviorMode) -> None:
        self._sim.set_mode(mode)
        self._panel.sync_from_simulation()
        self.sync_menu()

    def _set_preset(self, preset: str) -> None:
        self._sim.apply_squadron_preset(preset)
        self._panel.sync_from_simulation()
        self.sync_menu()

    def _toggle_knockback(self, checked: bool) -> None:
        self._sim.settings.knockback_enabled = checked
        self._panel.sync_from_simulation()

    def _toggle_pause(self, checked: bool) -> None:
        self._sim.settings.paused = checked
        if checked:
            self._sim.release_snatch()
        self._panel.sync_from_simulation()
