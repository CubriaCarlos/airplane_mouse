"""Unit tests for Air Escort physics, behaviors, squadron presets, and QPainter rendering."""

from __future__ import annotations

import math
import unittest

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from air_escort.config import AircraftKind, AppSettings, BehaviorMode
from air_escort.entities import Particle, Projectile
from air_escort.physics import AIRCRAFT_SPECS, hypot
from air_escort.renderer import create_tray_icon, render_scene
from air_escort.simulation import SimulationEngine

MULTI_MONITOR_RECTS = [(0, 0, 1920, 1080), (-1920, -5, 1920, 1080)]


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class SimulationBehaviorTests(unittest.TestCase):
    def test_fixed_wing_keeps_flying_and_orbits_stationary_cursor(self) -> None:
        for kind in (AircraftKind.FIGHTER_JET, AircraftKind.PROP_PLANE):
            with self.subTest(kind=kind):
                settings = AppSettings(aircraft_kind=kind, mode=BehaviorMode.FOLLOW)
                sim = SimulationEngine(
                    settings=settings, screen_rects=MULTI_MONITOR_RECTS, rng_seed=42
                )
                cx, cy = 800.0, 500.0
                for _ in range(360):  # 6 seconds at 60 Hz
                    out = sim.step(1.0 / 60.0, cx, cy)
                    self.assertIsNone(out)

                craft = sim.aircraft[0]
                spec = AIRCRAFT_SPECS[kind]
                self.assertGreaterEqual(
                    craft.speed, spec.min_speed * settings.speed_multiplier * 0.95
                )
                dist = hypot(craft.x - cx, craft.y - cy)
                self.assertGreater(dist, spec.orbit_radius * 0.6)
                self.assertLess(dist, spec.orbit_radius * 1.45)

                # Confirm continuous angular motion over another 0.5s
                ang0 = math.atan2(craft.y - cy, craft.x - cx)
                for _ in range(30):
                    sim.step(1.0 / 60.0, cx, cy)
                ang1 = math.atan2(craft.y - cy, craft.x - cx)
                self.assertGreater(abs(ang1 - ang0), 0.25)

    def test_helicopter_approaches_and_hovers_in_place(self) -> None:
        settings = AppSettings(
            aircraft_kind=AircraftKind.HELICOPTER, mode=BehaviorMode.FOLLOW
        )
        sim = SimulationEngine(
            settings=settings, screen_rects=MULTI_MONITOR_RECTS, rng_seed=7
        )
        sim.aircraft[0].x = 200.0
        sim.aircraft[0].y = 200.0

        cx, cy = 700.0, 540.0
        for _ in range(360):
            out = sim.step(1.0 / 60.0, cx, cy)
            self.assertIsNone(out)

        heli = sim.aircraft[0]
        self.assertLess(heli.speed, 15.0)
        dist = hypot(heli.x - cx, heli.y - cy)
        self.assertLess(dist, AIRCRAFT_SPECS[AircraftKind.HELICOPTER].standoff_radius + 20.0)

    def test_strafe_mode_reticle_weapons_and_knockback_toggle(self) -> None:
        settings = AppSettings(
            aircraft_kind=AircraftKind.FIGHTER_JET,
            mode=BehaviorMode.STRAFE,
            knockback_enabled=True,
        )
        sim = SimulationEngine(
            settings=settings, screen_rects=MULTI_MONITOR_RECTS, rng_seed=11
        )
        cx, cy = 900.0, 500.0
        saw_reticle = False
        saw_projectile = False
        saw_explosion = False
        saw_knockback = False

        for _ in range(600):  # up to 10s
            res = sim.step(1.0 / 60.0, cx, cy)
            if sim.reticle.active:
                saw_reticle = True
            if sim.projectiles:
                saw_projectile = True
            if any(p.kind in ("ring", "fire") for p in sim.particles):
                saw_explosion = True
            if res is not None:
                nudge = hypot(res[0] - cx, res[1] - cy)
                self.assertGreater(nudge, 5.0)
                self.assertLessEqual(nudge, 35.0)
                saw_knockback = True
                cx, cy = res

        self.assertTrue(saw_reticle)
        self.assertTrue(saw_projectile)
        self.assertTrue(saw_explosion)
        self.assertTrue(saw_knockback)

        # Now disable knockback and verify step returns None even when missile hits
        sim.settings.knockback_enabled = False
        sim.projectiles.append(
            Projectile(
                kind="missile",
                x=cx - 5.0,
                y=cy,
                vx=500.0,
                vy=0.0,
                heading=0.0,
                max_age=1.0,
            )
        )
        res = sim.step(1.0 / 60.0, cx, cy)
        self.assertIsNone(res)

    def test_snatch_mode_carries_clamped_and_releases_on_timeout_and_struggle(self) -> None:
        settings = AppSettings(
            aircraft_kind=AircraftKind.FIGHTER_JET, mode=BehaviorMode.SNATCH
        )
        sim = SimulationEngine(
            settings=settings, screen_rects=MULTI_MONITOR_RECTS, rng_seed=21
        )
        # Put cursor on secondary negative-coordinate monitor
        cx, cy = -950.0, 420.0
        sim.cursor_x, sim.cursor_y = cx, cy
        sim.aircraft[0].snatch_cooldown = 0.0
        sim.aircraft[0].x = -960.0
        sim.aircraft[0].y = 430.0

        carries = 0
        for _ in range(240):
            res = sim.step(1.0 / 60.0, cx, cy)
            if res is not None:
                carries += 1
                cx, cy = res
                # Must stay inside union of multi-monitor rects
                in_any = any(
                    rx <= cx < rx + rw and ry <= cy < ry + rh
                    for rx, ry, rw, rh in MULTI_MONITOR_RECTS
                )
                self.assertTrue(in_any, f"Snatched cursor out of bounds: {res}")

        self.assertGreater(carries, 10)
        # After 4 seconds (> 2.0s max carry), snatcher must have released into cooldown
        self.assertIsNone(sim.active_snatcher_id)

        # Verify struggle escape releases immediately
        sim2 = SimulationEngine(
            settings=AppSettings(
                aircraft_kind=AircraftKind.HELICOPTER, mode=BehaviorMode.SNATCH
            ),
            screen_rects=MULTI_MONITOR_RECTS,
            rng_seed=99,
        )
        sim2.aircraft[0].snatch_cooldown = 0.0
        sim2.aircraft[0].x = 500.0
        sim2.aircraft[0].y = 500.0
        cx2, cy2 = 500.0, 500.0
        caught = False
        for _ in range(60):
            res = sim2.step(1.0 / 60.0, cx2, cy2)
            if res is not None:
                caught = True
                cx2, cy2 = res
                break
        self.assertTrue(caught)
        self.assertIsNotNone(sim2.active_snatcher_id)

        # Simulate user yanking mouse 200 px away from forced pos
        for _ in range(3):
            if sim2.active_snatcher_id is None:
                break
            sim2.step(1.0 / 60.0, cx2 + 200.0, cy2)
        self.assertIsNone(sim2.active_snatcher_id)

    def test_squadron_presets_and_distinct_slots(self) -> None:
        sim = SimulationEngine(screen_rects=MULTI_MONITOR_RECTS, rng_seed=3)
        expected = {
            "escort": [AircraftKind.FIGHTER_JET, AircraftKind.HELICOPTER],
            "v_flight": [
                AircraftKind.FIGHTER_JET,
                AircraftKind.FIGHTER_JET,
                AircraftKind.FIGHTER_JET,
            ],
            "mixed": [
                AircraftKind.FIGHTER_JET,
                AircraftKind.PROP_PLANE,
                AircraftKind.HELICOPTER,
            ],
            "swarm": [
                AircraftKind.FIGHTER_JET,
                AircraftKind.FIGHTER_JET,
                AircraftKind.PROP_PLANE,
                AircraftKind.HELICOPTER,
                AircraftKind.HELICOPTER,
            ],
        }
        for preset, kinds in expected.items():
            sim.apply_squadron_preset(preset)
            self.assertEqual([c.kind for c in sim.aircraft], kinds)
            slots = [round(c.slot_angle, 4) for c in sim.aircraft]
            self.assertEqual(len(slots), len(set(slots)))

    def test_renderer_draws_all_aircraft_and_effects_on_qimage(self) -> None:
        _ensure_qapp()
        sim = SimulationEngine(
            settings=AppSettings(mode=BehaviorMode.CHAOS),
            screen_rects=MULTI_MONITOR_RECTS,
            rng_seed=5,
        )
        sim.apply_squadron_preset("mixed")
        sim.aircraft[0].x, sim.aircraft[0].y = -900.0, 300.0
        sim.aircraft[1].x, sim.aircraft[1].y = -820.0, 340.0
        sim.aircraft[2].x, sim.aircraft[2].y = -760.0, 290.0
        sim.aircraft[0].snatch_state = "carrying"
        sim.reticle.active = True
        sim.reticle.x = -850.0
        sim.reticle.y = 320.0
        sim.reticle.lock_progress = 0.9
        sim.reticle.locked = True
        sim.projectiles.append(
            Projectile(kind="tracer", x=-860.0, y=315.0, vx=400.0, vy=0.0, heading=0.0)
        )
        sim.projectiles.append(
            Projectile(kind="missile", x=-830.0, y=325.0, vx=300.0, vy=0.0, heading=0.0)
        )
        sim.particles.append(
            Particle(
                kind="ring",
                x=-850.0,
                y=320.0,
                vx=0.0,
                vy=0.0,
                size=8.0,
                end_size=36.0,
                age=0.1,
                max_age=0.4,
            )
        )

        # Render secondary negative-coord monitor viewport
        viewport = QRect(-1920, -5, 1920, 1080)
        img = QImage(600, 400, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)

        # Shift viewport origin near the aircraft cluster (-1150, 120)
        test_vp = QRect(-1150, 120, 600, 400)
        painter = QPainter(img)
        painter.translate(-test_vp.x(), -test_vp.y())
        render_scene(painter, sim, test_vp)
        painter.end()

        non_transparent = 0
        for px in range(0, img.width(), 4):
            for py in range(0, img.height(), 4):
                if img.pixelColor(px, py).alpha() > 0:
                    non_transparent += 1
        self.assertGreater(non_transparent, 40)

        icon = create_tray_icon()
        self.assertFalse(icon.isNull())
        self.assertEqual(viewport.x(), -1920)

    def test_control_panel_sync_and_cli_defaults(self) -> None:
        _ensure_qapp()
        import main as entry
        from air_escort.ui_panel import ControlPanel

        defaults = AppSettings()
        args = entry.parse_args([])
        self.assertEqual(args.aircraft, defaults.aircraft_kind.value)
        self.assertEqual(args.mode, defaults.mode.value)
        self.assertAlmostEqual(args.scale, defaults.scale)
        self.assertAlmostEqual(args.speed, defaults.speed_multiplier)
        self.assertAlmostEqual(args.opacity, defaults.opacity)

        sim = SimulationEngine(
            settings=AppSettings(speed_multiplier=0.7),
            screen_rects=MULTI_MONITOR_RECTS,
        )
        panel = ControlPanel(sim)
        self.assertEqual(panel._lbl_speed.text(), "0.70x")
        self.assertEqual(panel._lbl_scale.text(), f"{sim.settings.scale:.2f}x")
        self.assertEqual(
            panel._lbl_opacity.text(), f"{int(round(sim.settings.opacity * 100))}%"
        )
        self.assertIn("&&", panel._chk_effects.text())
        panel.close()


if __name__ == "__main__":
    unittest.main()
