"""Simulation engine for aircraft flight, squadron coordination, attacks, and cursor snatch."""

from __future__ import annotations

import math
import random

from .config import AircraftKind, AppSettings, BehaviorMode, get_livery
from .entities import Aircraft, Particle, Projectile, ReticleState, TrailPoint
from .physics import (
    AIRCRAFT_SPECS,
    ScreenRect,
    angle_diff,
    clamp,
    clamp_point_to_screens,
    hypot,
    lerp,
    normalize,
    wrap_angle,
)

MAX_SQUADRON_SIZE = 10
MAX_PROJECTILES = 72
MAX_PARTICLES = 180


class SimulationEngine:
    """Drives all aircraft movement, weapons, explosions, and cursor interactions."""

    def __init__(
        self,
        settings: AppSettings | None = None,
        screen_rects: list[ScreenRect] | None = None,
        rng_seed: int | None = None,
    ) -> None:
        self.settings = settings or AppSettings()
        self.screen_rects: list[ScreenRect] = screen_rects or [(0, 0, 1920, 1080)]
        self._rng = random.Random(rng_seed)
        self._next_uid = 1
        self._livery_counters: dict[AircraftKind, int] = {k: 0 for k in AircraftKind}

        self.aircraft: list[Aircraft] = []
        self.projectiles: list[Projectile] = []
        self.particles: list[Particle] = []
        self.reticle = ReticleState()

        cx, cy = self._default_anchor()
        self.cursor_x: float = cx
        self.cursor_y: float = cy
        self.cursor_vx: float = 0.0
        self.cursor_vy: float = 0.0
        self.cursor_idle_time: float = 0.0
        self.last_forced_cursor: tuple[float, float] | None = None
        self.active_snatcher_id: int | None = None

        self.set_single_aircraft(self.settings.aircraft_kind)

    def _default_anchor(self) -> tuple[float, float]:
        rx, ry, rw, rh = self.screen_rects[0]
        return (rx + rw * 0.5, ry + rh * 0.5)

    def set_screen_rects(self, rects: list[ScreenRect]) -> None:
        if rects:
            self.screen_rects = list(rects)

    def _spawn_aircraft(self, kind: AircraftKind, index_hint: int = 0) -> Aircraft:
        uid = self._next_uid
        self._next_uid += 1
        livery_idx = self._livery_counters[kind]
        self._livery_counters[kind] += 1
        livery = get_livery(kind, livery_idx)

        angle = (index_hint * 2.39996) % (2.0 * math.pi)
        spawn_dist = 220.0 + (index_hint % 3) * 45.0
        sx = self.cursor_x + math.cos(angle) * spawn_dist
        sy = self.cursor_y + math.sin(angle) * spawn_dist
        sx, sy = clamp_point_to_screens(sx, sy, self.screen_rects, margin=30.0)

        spec = AIRCRAFT_SPECS[kind]
        init_heading = wrap_angle(angle + math.pi * 0.5)
        init_speed = spec.cruise_speed * (0.35 if spec.can_hover else 1.0)
        craft = Aircraft(
            uid=uid,
            kind=kind,
            livery=livery,
            x=sx,
            y=sy,
            vx=math.cos(init_heading) * init_speed,
            vy=math.sin(init_heading) * init_speed,
            heading=init_heading,
            speed=init_speed,
            orbit_dir=1 if (uid % 2 == 1) else -1,
            orbit_radius_offset=((uid % 4) - 1.5) * 22.0,
            slot_angle=angle,
            hover_phase=self._rng.uniform(0.0, math.tau),
            nav_blink_phase=self._rng.uniform(0.0, math.tau),
            fire_cooldown=self._rng.uniform(0.25, 0.75),
            missile_cooldown=self._rng.uniform(0.6, 1.3),
            snatch_cooldown=self._rng.uniform(1.0, 2.5),
        )
        return craft

    def _rebalance_slots(self) -> None:
        total = max(1, len(self.aircraft))
        for idx, craft in enumerate(self.aircraft):
            craft.slot_angle = (idx / total) * math.tau + 0.35
            if total == 1:
                craft.orbit_radius_offset = 0.0
            else:
                craft.orbit_radius_offset = ((idx % 4) - 1.5) * 22.0

    def set_single_aircraft(self, kind: AircraftKind) -> None:
        self.settings.aircraft_kind = kind
        self.release_snatch()
        self._livery_counters = {k: 0 for k in AircraftKind}
        self.aircraft = [self._spawn_aircraft(kind, 0)]
        self._rebalance_slots()

    def add_aircraft(self, kind: AircraftKind) -> bool:
        if len(self.aircraft) >= MAX_SQUADRON_SIZE:
            return False
        self.aircraft.append(self._spawn_aircraft(kind, len(self.aircraft)))
        self._rebalance_slots()
        return True

    def remove_last_aircraft(self) -> bool:
        if len(self.aircraft) <= 1:
            return False
        removed = self.aircraft.pop()
        if removed.uid == self.active_snatcher_id:
            self.release_snatch()
        self._rebalance_slots()
        return True

    def apply_squadron_preset(self, preset: str) -> None:
        presets: dict[str, list[AircraftKind]] = {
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
        kinds = presets.get(preset, [self.settings.aircraft_kind])
        self.release_snatch()
        self._livery_counters = {k: 0 for k in AircraftKind}
        self.aircraft = [
            self._spawn_aircraft(kind, idx) for idx, kind in enumerate(kinds)
        ]
        self._rebalance_slots()

    def set_mode(self, mode: BehaviorMode) -> None:
        if self.settings.mode == mode:
            return
        self.settings.mode = mode
        if mode not in (BehaviorMode.SNATCH, BehaviorMode.CHAOS):
            self.release_snatch()
        if mode not in (BehaviorMode.STRAFE, BehaviorMode.CHAOS):
            self.reticle.active = False
            self.reticle.lock_progress = 0.0
            self.reticle.locked = False

    def release_snatch(self) -> None:
        """Immediately release any active cursor snatch cleanly."""
        for craft in self.aircraft:
            if craft.snatch_state in ("approaching", "carrying"):
                craft.snatch_state = "cooldown"
                craft.snatch_cooldown = 4.5
                craft.snatch_timer = 0.0
                craft.snatch_struggle = 0.0
        self.active_snatcher_id = None
        self.last_forced_cursor = None

    def step(
        self,
        dt: float,
        cursor_x: float,
        cursor_y: float,
        allow_cursor_interference: bool = True,
    ) -> tuple[float, float] | None:
        """Advance simulation by dt seconds and return new cursor pos if moved."""
        dt = clamp(dt, 0.001, 0.05)
        if self.settings.paused:
            self.last_forced_cursor = None
            return None

        forced_output: tuple[float, float] | None = None

        # Detect user struggle if a previous tick moved the cursor via snatch
        snatcher = self._get_active_snatcher()
        if (
            snatcher is not None
            and snatcher.snatch_state == "carrying"
            and self.last_forced_cursor is not None
        ):
            fx, fy = self.last_forced_cursor
            delta = hypot(cursor_x - fx, cursor_y - fy)
            if delta > 5.0:
                snatcher.snatch_struggle += delta

        # Update cursor velocity and idle tracking
        raw_vx = (cursor_x - self.cursor_x) / dt
        raw_vy = (cursor_y - self.cursor_y) / dt
        self.cursor_vx = lerp(self.cursor_vx, raw_vx, clamp(dt * 12.0, 0.0, 1.0))
        self.cursor_vy = lerp(self.cursor_vy, raw_vy, clamp(dt * 12.0, 0.0, 1.0))
        cursor_speed = hypot(self.cursor_vx, self.cursor_vy)
        if cursor_speed < 18.0:
            self.cursor_idle_time += dt
        else:
            self.cursor_idle_time = 0.0

        self.cursor_x = cursor_x
        self.cursor_y = cursor_y

        if not allow_cursor_interference and self.active_snatcher_id is not None:
            self.release_snatch()

        mode = self.settings.mode
        snatch_enabled = allow_cursor_interference and mode in (
            BehaviorMode.SNATCH,
            BehaviorMode.CHAOS,
        )
        attack_enabled = mode in (BehaviorMode.STRAFE, BehaviorMode.CHAOS)

        # Assign a snatcher if snatch mode is active and none is busy
        if snatch_enabled and self.active_snatcher_id is None:
            self._maybe_start_snatch()

        # Step each aircraft
        for craft in self.aircraft:
            craft.nav_blink_phase = (craft.nav_blink_phase + dt * 3.4) % math.tau
            craft.hover_phase = (craft.hover_phase + dt * 3.1) % math.tau
            craft.rotor_angle = (craft.rotor_angle + dt * 26.0) % math.tau
            craft.prop_angle = (craft.prop_angle + dt * 40.0) % math.tau

            drag_pos = self._step_aircraft(
                craft, dt, attack_enabled=attack_enabled, snatch_enabled=snatch_enabled
            )
            if drag_pos is not None:
                forced_output = drag_pos

            self._update_trails(craft, dt)

        # Step reticle & weapons
        self._step_reticle(dt, attack_enabled)
        knockback_pos = self._step_projectiles(
            dt, allow_knockback=(allow_cursor_interference and self.settings.knockback_enabled)
        )
        if forced_output is None and knockback_pos is not None:
            forced_output = knockback_pos

        self._step_particles(dt)

        if forced_output is not None:
            clamped = clamp_point_to_screens(
                forced_output[0], forced_output[1], self.screen_rects, margin=8.0
            )
            self.last_forced_cursor = clamped
            self.cursor_x, self.cursor_y = clamped
            return clamped

        self.last_forced_cursor = None
        return None

    def _get_active_snatcher(self) -> Aircraft | None:
        if self.active_snatcher_id is None:
            return None
        for craft in self.aircraft:
            if craft.uid == self.active_snatcher_id:
                return craft
        self.active_snatcher_id = None
        return None

    def _maybe_start_snatch(self) -> None:
        ready = [
            c
            for c in self.aircraft
            if c.snatch_state == "idle" and c.snatch_cooldown <= 0.0
        ]
        if not ready:
            return
        chosen = self._rng.choice(ready)
        chosen.snatch_state = "approaching"
        chosen.snatch_timer = 0.0
        chosen.snatch_struggle = 0.0
        self.active_snatcher_id = chosen.uid

    def _pick_snatch_destination(self, cx: float, cy: float) -> tuple[float, float]:
        # Pick a playful drag destination 320-560 px away inside screen bounds
        for _ in range(10):
            angle = self._rng.uniform(0.0, math.tau)
            dist = self._rng.uniform(320.0, 560.0)
            tx = cx + math.cos(angle) * dist
            ty = cy + math.sin(angle) * dist
            clamped_x, clamped_y = clamp_point_to_screens(
                tx, ty, self.screen_rects, margin=90.0
            )
            if hypot(clamped_x - cx, clamped_y - cy) >= 180.0:
                return (clamped_x, clamped_y)
        return clamp_point_to_screens(
            cx + 260.0, cy - 160.0, self.screen_rects, margin=90.0
        )

    def _step_aircraft(
        self,
        craft: Aircraft,
        dt: float,
        attack_enabled: bool,
        snatch_enabled: bool,
    ) -> tuple[float, float] | None:
        spec = AIRCRAFT_SPECS[craft.kind]
        speed_mult = self.settings.speed_multiplier
        scale = self.settings.scale

        if craft.snatch_cooldown > 0.0:
            craft.snatch_cooldown = max(0.0, craft.snatch_cooldown - dt)
            if craft.snatch_cooldown <= 0.0 and craft.snatch_state == "cooldown":
                craft.snatch_state = "idle"

        # Snatch state overrides normal orbit/hover for the active snatcher
        if snatch_enabled and craft.uid == self.active_snatcher_id:
            if craft.snatch_state == "approaching":
                craft.snatch_timer += dt
                self._steer_to_point(
                    craft,
                    self.cursor_x,
                    self.cursor_y,
                    dt,
                    target_speed=spec.sprint_speed * speed_mult * 1.05,
                    turn_boost=1.45,
                )
                if hypot(self.cursor_x - craft.x, self.cursor_y - craft.y) <= 34.0 * scale:
                    craft.snatch_state = "carrying"
                    craft.snatch_timer = 0.0
                    craft.snatch_struggle = 0.0
                    tx, ty = self._pick_snatch_destination(self.cursor_x, self.cursor_y)
                    craft.snatch_target_x = tx
                    craft.snatch_target_y = ty
                    self._spawn_burst_particles(self.cursor_x, self.cursor_y, (255, 220, 90), count=8)
                elif craft.snatch_timer > 4.2:
                    self._end_craft_snatch(craft)
                return None

            if craft.snatch_state == "carrying":
                craft.snatch_timer += dt
                drag_speed = (
                    spec.sprint_speed * 0.78 if not spec.can_hover else spec.sprint_speed * 0.88
                ) * speed_mult
                self._steer_to_point(
                    craft,
                    craft.snatch_target_x,
                    craft.snatch_target_y,
                    dt,
                    target_speed=drag_speed,
                    turn_boost=1.25,
                )
                dist_goal = hypot(
                    craft.snatch_target_x - craft.x, craft.snatch_target_y - craft.y
                )
                if (
                    dist_goal < 40.0
                    or craft.snatch_timer > 2.0
                    or craft.snatch_struggle > 150.0
                ):
                    self._spawn_burst_particles(self.cursor_x, self.cursor_y, (130, 225, 255), count=10)
                    self._end_craft_snatch(craft)
                    return None

                # Tow point slightly behind aircraft center
                tow_offset = 24.0 * scale
                nx = craft.x - math.cos(craft.heading) * tow_offset
                ny = craft.y - math.sin(craft.heading) * tow_offset
                craft.altitude = lerp(craft.altitude, 0.85, clamp(dt * 6.0, 0.0, 1.0))
                return (nx, ny)

        # Normal flight or attack flight
        craft.attack_phase_timer += dt
        if spec.can_hover:
            self._step_helicopter(craft, dt, attack_enabled)
        else:
            self._step_fixed_wing(craft, dt, attack_enabled)

        if attack_enabled:
            self._step_weapons(craft, dt)

        return None

    def _end_craft_snatch(self, craft: Aircraft) -> None:
        mode = self.settings.mode
        craft.snatch_state = "cooldown"
        craft.snatch_timer = 0.0
        craft.snatch_struggle = 0.0
        craft.snatch_cooldown = (
            self._rng.uniform(9.0, 14.0)
            if mode == BehaviorMode.CHAOS
            else self._rng.uniform(6.5, 10.0)
        )
        if self.active_snatcher_id == craft.uid:
            self.active_snatcher_id = None

    def _steer_to_point(
        self,
        craft: Aircraft,
        tx: float,
        ty: float,
        dt: float,
        target_speed: float,
        turn_boost: float = 1.0,
    ) -> None:
        spec = AIRCRAFT_SPECS[craft.kind]
        dx = tx - craft.x
        dy = ty - craft.y
        desired_heading = math.atan2(dy, dx)
        diff = angle_diff(craft.heading, desired_heading)
        max_turn = spec.turn_rate * turn_boost * self.settings.speed_multiplier * dt
        actual_turn = clamp(diff, -max_turn, max_turn)
        craft.heading = wrap_angle(craft.heading + actual_turn)

        craft.speed = lerp(craft.speed, target_speed, clamp(dt * 4.5, 0.0, 1.0))
        craft.vx = math.cos(craft.heading) * craft.speed
        craft.vy = math.sin(craft.heading) * craft.speed
        craft.x += craft.vx * dt
        craft.y += craft.vy * dt

        turn_rate_ratio = actual_turn / max(1e-5, spec.turn_rate * dt)
        craft.bank = lerp(craft.bank, clamp(turn_rate_ratio, -1.0, 1.0), clamp(dt * 8.0, 0.0, 1.0))
        craft.pitch = lerp(craft.pitch, 0.35, clamp(dt * 5.0, 0.0, 1.0))
        craft.afterburner = lerp(craft.afterburner, 1.0, clamp(dt * 6.0, 0.0, 1.0))

    def _step_fixed_wing(self, craft: Aircraft, dt: float, attack_enabled: bool) -> None:
        spec = AIRCRAFT_SPECS[craft.kind]
        scale = self.settings.scale
        speed_mult = self.settings.speed_multiplier

        lead_t = 0.22 if not attack_enabled else 0.14
        target_x = self.cursor_x + clamp(self.cursor_vx * lead_t, -140.0, 140.0)
        target_y = self.cursor_y + clamp(self.cursor_vy * lead_t, -140.0, 140.0)

        dx = craft.x - target_x
        dy = craft.y - target_y
        dist = math.hypot(dx, dy)

        if attack_enabled:
            # Alternate between inbound strafing pass and wide turnaround loop
            cycle = craft.attack_phase_timer % 4.4
            if cycle < 1.8:
                # Inbound strafe toward cursor
                desired_heading = math.atan2(target_y - craft.y, target_x - craft.x)
                target_speed = spec.sprint_speed * 0.92 * speed_mult
                target_alt = 0.88
            else:
                # Orbit / reposition out at wider radius for next pass
                r_orbit = (spec.orbit_radius * 2.25 + craft.orbit_radius_offset) * scale
                desired_heading = self._orbit_vector_heading(
                    dx, dy, dist, r_orbit, craft.orbit_dir
                )
                target_speed = spec.cruise_speed * 1.15 * speed_mult
                target_alt = 1.08
        else:
            base_r = (spec.orbit_radius + craft.orbit_radius_offset) * scale
            if dist > base_r * 1.85:
                # Intercept cursor smoothly
                desired_heading = math.atan2(target_y - craft.y, target_x - craft.x)
                far_factor = clamp((dist - base_r * 1.85) / 420.0, 0.0, 1.0)
                target_speed = lerp(spec.cruise_speed, spec.sprint_speed, far_factor) * speed_mult
                target_alt = 1.05
            else:
                # Continuous circular orbit around cursor — never stops
                desired_heading = self._orbit_vector_heading(
                    dx, dy, dist, base_r, craft.orbit_dir
                )
                target_speed = spec.cruise_speed * speed_mult
                target_alt = 1.0

        diff = angle_diff(craft.heading, desired_heading)
        max_turn = spec.turn_rate * speed_mult * dt
        actual_turn = clamp(diff, -max_turn, max_turn)
        craft.heading = wrap_angle(craft.heading + actual_turn)

        target_speed = max(spec.min_speed * speed_mult, target_speed)
        craft.speed = lerp(craft.speed, target_speed, clamp(dt * 3.8, 0.0, 1.0))
        craft.vx = math.cos(craft.heading) * craft.speed
        craft.vy = math.sin(craft.heading) * craft.speed
        craft.x += craft.vx * dt
        craft.y += craft.vy * dt

        turn_ratio = actual_turn / max(1e-5, spec.turn_rate * dt)
        craft.bank = lerp(craft.bank, clamp(turn_ratio, -1.0, 1.0), clamp(dt * 7.5, 0.0, 1.0))
        craft.altitude = lerp(craft.altitude, target_alt, clamp(dt * 4.0, 0.0, 1.0))

        speed_ratio = clamp(
            (craft.speed - spec.min_speed * speed_mult)
            / max(1.0, (spec.sprint_speed - spec.min_speed) * speed_mult),
            0.0,
            1.0,
        )
        craft.afterburner = lerp(craft.afterburner, 0.25 + 0.75 * speed_ratio, clamp(dt * 5.0, 0.0, 1.0))

    @staticmethod
    def _orbit_vector_heading(
        dx_from_target: float,
        dy_from_target: float,
        dist: float,
        desired_radius: float,
        orbit_dir: int,
    ) -> float:
        """Vector field combining tangential circulation and smooth radial correction."""
        if dist < 1e-3:
            return 0.0
        rx = dx_from_target / dist
        ry = dy_from_target / dist
        # Tangent perpendicular to radial outward vector
        tx = -ry * orbit_dir
        ty = rx * orbit_dir
        radial_err = clamp((desired_radius - dist) / max(30.0, desired_radius), -1.15, 1.15)
        vx = tx + rx * radial_err * 0.95
        vy = ty + ry * radial_err * 0.95
        return math.atan2(vy, vx)

    def _step_helicopter(self, craft: Aircraft, dt: float, attack_enabled: bool) -> None:
        spec = AIRCRAFT_SPECS[craft.kind]
        scale = self.settings.scale
        speed_mult = self.settings.speed_multiplier

        if attack_enabled:
            # Circle slowly at weapon standoff range while keeping nose aimed at cursor
            standoff = (spec.orbit_radius + craft.orbit_radius_offset) * scale
            orbit_ang = craft.slot_angle + craft.attack_phase_timer * 0.65 * craft.orbit_dir
            goal_x = self.cursor_x + math.cos(orbit_ang) * standoff
            goal_y = self.cursor_y + math.sin(orbit_ang) * standoff
        else:
            # Hover in place at a gentle standoff spot beside the cursor
            standoff = spec.standoff_radius * scale
            goal_x = self.cursor_x + math.cos(craft.slot_angle) * standoff
            goal_y = self.cursor_y + math.sin(craft.slot_angle) * standoff

        dx = goal_x - craft.x
        dy = goal_y - craft.y
        dist = math.hypot(dx, dy)

        # PD spring-damper controller so helicopter decelerates and hovers cleanly
        max_spd = spec.sprint_speed * speed_mult
        desired_vx = clamp(dx * 3.8 * speed_mult, -max_spd, max_spd)
        desired_vy = clamp(dy * 3.8 * speed_mult, -max_spd, max_spd)

        if dist < 2.2 and self.cursor_idle_time > 0.12 and not attack_enabled:
            desired_vx = 0.0
            desired_vy = 0.0

        accel_blend = clamp(spec.damping * dt * 1.4, 0.0, 1.0)
        craft.vx = lerp(craft.vx, desired_vx, accel_blend)
        craft.vy = lerp(craft.vy, desired_vy, accel_blend)

        if dist < 1.5 and hypot(craft.vx, craft.vy) < 6.0 and not attack_enabled:
            craft.vx *= 0.7
            craft.vy *= 0.7

        craft.x += craft.vx * dt
        craft.y += craft.vy * dt
        craft.speed = math.hypot(craft.vx, craft.vy)

        # Nose orientation: point toward movement when flying fast, or face cursor when hovering/attacking
        if craft.speed > 95.0 and not attack_enabled:
            desired_heading = math.atan2(craft.vy, craft.vx)
        else:
            desired_heading = math.atan2(self.cursor_y - craft.y, self.cursor_x - craft.x)

        diff = angle_diff(craft.heading, desired_heading)
        max_turn = spec.turn_rate * speed_mult * dt
        actual_turn = clamp(diff, -max_turn, max_turn)
        craft.heading = wrap_angle(craft.heading + actual_turn)

        # Hover bobbing & subtle pitch/bank
        craft.pitch = lerp(
            craft.pitch, clamp(craft.speed / max(1.0, spec.sprint_speed), 0.0, 1.0), clamp(dt * 6.0, 0.0, 1.0)
        )
        turn_ratio = actual_turn / max(1e-5, spec.turn_rate * dt)
        craft.bank = lerp(craft.bank, clamp(turn_ratio * 0.55, -0.6, 0.6), clamp(dt * 6.0, 0.0, 1.0))
        hover_bob = math.sin(craft.hover_phase) * 0.045
        craft.altitude = lerp(craft.altitude, 1.0 + hover_bob, clamp(dt * 5.0, 0.0, 1.0))
        craft.afterburner = 0.0

    def _step_weapons(self, craft: Aircraft, dt: float) -> None:
        dx = self.cursor_x - craft.x
        dy = self.cursor_y - craft.y
        dist = math.hypot(dx, dy)
        aim_angle = math.atan2(dy, dx)
        aim_error = abs(angle_diff(craft.heading, aim_angle))

        craft.fire_cooldown = max(0.0, craft.fire_cooldown - dt)
        craft.missile_cooldown = max(0.0, craft.missile_cooldown - dt)

        # Trigger a 3-round tracer burst when lined up within ~24 deg and inside 480 px
        if (
            craft.fire_cooldown <= 0.0
            and craft.burst_remaining == 0
            and dist < 480.0
            and aim_error < 0.42
        ):
            craft.burst_remaining = 3
            craft.burst_timer = 0.0
            craft.fire_cooldown = self._rng.uniform(0.95, 1.55)

        if craft.burst_remaining > 0:
            craft.burst_timer -= dt
            if craft.burst_timer <= 0.0:
                self._fire_tracer(craft, aim_angle)
                craft.burst_remaining -= 1
                craft.burst_timer = 0.085

        # Periodic homing mini-missile when within 540 px
        if (
            craft.missile_cooldown <= 0.0
            and dist < 540.0
            and dist > 80.0
            and aim_error < 0.85
        ):
            self._fire_missile(craft)
            craft.missile_cooldown = self._rng.uniform(1.8, 3.0)

    def _fire_tracer(self, craft: Aircraft, aim_angle: float) -> None:
        if len(self.projectiles) >= MAX_PROJECTILES:
            return
        scale = self.settings.scale
        nose_x = craft.x + math.cos(craft.heading) * (20.0 * scale)
        nose_y = craft.y + math.sin(craft.heading) * (20.0 * scale)
        spread = self._rng.uniform(-0.045, 0.045)
        shot_angle = wrap_angle(aim_angle + spread)
        spd = 920.0 * self.settings.speed_multiplier
        self.projectiles.append(
            Projectile(
                kind="tracer",
                x=nose_x,
                y=nose_y,
                vx=math.cos(shot_angle) * spd,
                vy=math.sin(shot_angle) * spd,
                heading=shot_angle,
                max_age=0.75,
            )
        )
        if self.settings.show_effects and len(self.particles) < MAX_PARTICLES:
            self.particles.append(
                Particle(
                    kind="muzzle",
                    x=nose_x,
                    y=nose_y,
                    vx=craft.vx * 0.2,
                    vy=craft.vy * 0.2,
                    size=8.0 * scale,
                    end_size=2.0 * scale,
                    max_age=0.11,
                    color_rgba=(255, 235, 145, 240),
                )
            )

    def _fire_missile(self, craft: Aircraft) -> None:
        if len(self.projectiles) >= MAX_PROJECTILES:
            return
        scale = self.settings.scale
        side = 1.0 if (craft.uid + int(craft.attack_phase_timer * 10)) % 2 == 0 else -1.0
        perp = craft.heading + math.pi * 0.5
        mx = craft.x + math.cos(perp) * (10.0 * scale * side)
        my = craft.y + math.sin(perp) * (10.0 * scale * side)
        spd = 520.0 * self.settings.speed_multiplier
        self.projectiles.append(
            Projectile(
                kind="missile",
                x=mx,
                y=my,
                vx=math.cos(craft.heading) * spd,
                vy=math.sin(craft.heading) * spd,
                heading=craft.heading,
                max_age=2.6,
                turn_rate=10.5 * self.settings.speed_multiplier,
            )
        )

    def _step_reticle(self, dt: float, attack_enabled: bool) -> None:
        if not attack_enabled:
            self.reticle.active = False
            self.reticle.lock_progress = 0.0
            self.reticle.locked = False
            return

        self.reticle.active = True
        self.reticle.x = self.cursor_x
        self.reticle.y = self.cursor_y
        self.reticle.angle = (self.reticle.angle + dt * 1.45) % math.tau

        in_range = any(
            hypot(self.cursor_x - c.x, self.cursor_y - c.y) < 430.0
            for c in self.aircraft
        )
        delta = dt * (0.95 if in_range else -0.65)
        self.reticle.lock_progress = clamp(self.reticle.lock_progress + delta, 0.0, 1.0)
        self.reticle.locked = self.reticle.lock_progress >= 0.85

    def _step_projectiles(
        self, dt: float, allow_knockback: bool
    ) -> tuple[float, float] | None:
        remaining: list[Projectile] = []
        knockback_pos: tuple[float, float] | None = None

        for proj in self.projectiles:
            proj.age += dt
            if proj.age >= proj.max_age:
                if proj.kind == "missile":
                    self._spawn_explosion(proj.x, proj.y, radius_scale=0.8)
                continue

            if proj.kind == "missile":
                desired = math.atan2(self.cursor_y - proj.y, self.cursor_x - proj.x)
                diff = angle_diff(proj.heading, desired)
                max_turn = proj.turn_rate * dt
                proj.heading = wrap_angle(proj.heading + clamp(diff, -max_turn, max_turn))
                spd = math.hypot(proj.vx, proj.vy)
                proj.vx = math.cos(proj.heading) * spd
                proj.vy = math.sin(proj.heading) * spd

                proj.smoke_timer += dt
                if proj.smoke_timer >= 0.03 and self.settings.show_effects:
                    proj.smoke_timer = 0.0
                    if len(self.particles) < MAX_PARTICLES:
                        self.particles.append(
                            Particle(
                                kind="smoke",
                                x=proj.x,
                                y=proj.y,
                                vx=self._rng.uniform(-12.0, 12.0),
                                vy=self._rng.uniform(-12.0, 12.0),
                                size=4.5 * self.settings.scale,
                                end_size=13.0 * self.settings.scale,
                                max_age=0.45,
                                color_rgba=(215, 220, 226, 150),
                            )
                        )

            proj.x += proj.vx * dt
            proj.y += proj.vy * dt

            dist_cursor = hypot(proj.x - self.cursor_x, proj.y - self.cursor_y)
            hit_radius = 26.0 if proj.kind == "missile" else 16.0
            if dist_cursor <= hit_radius:
                self._spawn_explosion(
                    proj.x, proj.y, radius_scale=(1.15 if proj.kind == "missile" else 0.55)
                )
                if (
                    allow_knockback
                    and self.active_snatcher_id is None
                    and proj.kind == "missile"
                ):
                    nx, ny, d = normalize(self.cursor_x - proj.x, self.cursor_y - proj.y)
                    if d < 1e-3:
                        ang = self._rng.uniform(0.0, math.tau)
                        nx, ny = math.cos(ang), math.sin(ang)
                    nudge = 20.0
                    knockback_pos = (self.cursor_x + nx * nudge, self.cursor_y + ny * nudge)
                continue

            remaining.append(proj)

        self.projectiles = remaining
        return knockback_pos

    def _spawn_explosion(self, x: float, y: float, radius_scale: float = 1.0) -> None:
        if not self.settings.show_effects:
            return
        scale = self.settings.scale * radius_scale
        if len(self.particles) < MAX_PARTICLES:
            self.particles.append(
                Particle(
                    kind="ring",
                    x=x,
                    y=y,
                    vx=0.0,
                    vy=0.0,
                    size=6.0 * scale,
                    end_size=48.0 * scale,
                    max_age=0.34,
                    color_rgba=(255, 200, 95, 220),
                )
            )
        fire_count = int(7 * radius_scale) + 2
        for _ in range(fire_count):
            if len(self.particles) >= MAX_PARTICLES:
                break
            ang = self._rng.uniform(0.0, math.tau)
            spd = self._rng.uniform(25.0, 130.0) * scale
            self.particles.append(
                Particle(
                    kind="fire",
                    x=x,
                    y=y,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd,
                    size=10.0 * scale,
                    end_size=2.5 * scale,
                    max_age=self._rng.uniform(0.22, 0.42),
                    color_rgba=(255, self._rng.randint(110, 195), 40, 235),
                )
            )
        spark_count = int(6 * radius_scale) + 2
        for _ in range(spark_count):
            if len(self.particles) >= MAX_PARTICLES:
                break
            ang = self._rng.uniform(0.0, math.tau)
            spd = self._rng.uniform(90.0, 220.0) * scale
            self.particles.append(
                Particle(
                    kind="spark",
                    x=x,
                    y=y,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd,
                    size=3.2 * scale,
                    end_size=1.0,
                    max_age=self._rng.uniform(0.2, 0.36),
                    color_rgba=(255, 240, 165, 255),
                )
            )

    def _spawn_burst_particles(
        self, x: float, y: float, rgb: tuple[int, int, int], count: int = 8
    ) -> None:
        if not self.settings.show_effects:
            return
        for _ in range(count):
            if len(self.particles) >= MAX_PARTICLES:
                break
            ang = self._rng.uniform(0.0, math.tau)
            spd = self._rng.uniform(55.0, 150.0)
            self.particles.append(
                Particle(
                    kind="spark",
                    x=x,
                    y=y,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd,
                    size=3.5 * self.settings.scale,
                    end_size=1.0,
                    max_age=0.28,
                    color_rgba=(rgb[0], rgb[1], rgb[2], 240),
                )
            )

    def _step_particles(self, dt: float) -> None:
        alive: list[Particle] = []
        for p in self.particles:
            p.age += dt
            if p.age >= p.max_age:
                continue
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.vx *= max(0.0, 1.0 - dt * 2.4)
            p.vy *= max(0.0, 1.0 - dt * 2.4)
            alive.append(p)
        self.particles = alive

    def _update_trails(self, craft: Aircraft, dt: float) -> None:
        for t in craft.left_trail:
            t.age += dt
        for t in craft.right_trail:
            t.age += dt
        while craft.left_trail and craft.left_trail[0].age >= craft.left_trail[0].max_age:
            craft.left_trail.popleft()
        while craft.right_trail and craft.right_trail[0].age >= craft.right_trail[0].max_age:
            craft.right_trail.popleft()

        if not self.settings.show_effects or craft.kind == AircraftKind.HELICOPTER:
            return

        craft.trail_timer += dt
        if craft.trail_timer < 0.024:
            return
        craft.trail_timer = 0.0

        spec = AIRCRAFT_SPECS[craft.kind]
        scale = self.settings.scale
        wing_half = spec.wing_span * 0.46 * scale * (1.0 - abs(craft.bank) * 0.18)
        back_offset = -6.0 * scale

        cos_h = math.cos(craft.heading)
        sin_h = math.sin(craft.heading)
        perp_x = -sin_h
        perp_y = cos_h

        alpha_scale = 0.28 + 0.55 * abs(craft.bank)
        if craft.kind == AircraftKind.PROP_PLANE:
            alpha_scale *= 0.45

        lx = craft.x + cos_h * back_offset - perp_x * wing_half
        ly = craft.y + sin_h * back_offset - perp_y * wing_half
        rx = craft.x + cos_h * back_offset + perp_x * wing_half
        ry = craft.y + sin_h * back_offset + perp_y * wing_half

        craft.left_trail.append(TrailPoint(lx, ly, alpha_scale=alpha_scale))
        craft.right_trail.append(TrailPoint(rx, ry, alpha_scale=alpha_scale))
