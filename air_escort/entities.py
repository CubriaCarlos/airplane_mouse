"""Runtime entity dataclasses for aircraft, projectiles, particles, and trails."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .config import AircraftKind, Livery


@dataclass
class TrailPoint:
    x: float
    y: float
    age: float = 0.0
    max_age: float = 0.65
    alpha_scale: float = 1.0


@dataclass
class Aircraft:
    uid: int
    kind: AircraftKind
    livery: Livery
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    heading: float = 0.0
    speed: float = 0.0
    bank: float = 0.0
    pitch: float = 0.0
    altitude: float = 1.0
    rotor_angle: float = 0.0
    prop_angle: float = 0.0
    nav_blink_phase: float = 0.0
    afterburner: float = 0.0

    orbit_dir: int = 1
    orbit_radius_offset: float = 0.0
    slot_angle: float = 0.0
    hover_phase: float = 0.0

    left_trail: deque[TrailPoint] = field(default_factory=lambda: deque(maxlen=36))
    right_trail: deque[TrailPoint] = field(default_factory=lambda: deque(maxlen=36))
    trail_timer: float = 0.0

    fire_cooldown: float = 0.5
    missile_cooldown: float = 2.2
    burst_remaining: int = 0
    burst_timer: float = 0.0
    attack_phase_timer: float = 0.0

    snatch_state: str = "idle"  # idle | approaching | carrying | cooldown
    snatch_timer: float = 0.0
    snatch_cooldown: float = 1.5
    snatch_target_x: float = 0.0
    snatch_target_y: float = 0.0
    snatch_struggle: float = 0.0


@dataclass
class Projectile:
    kind: str  # "tracer" | "missile"
    x: float
    y: float
    vx: float
    vy: float
    heading: float
    age: float = 0.0
    max_age: float = 1.4
    turn_rate: float = 0.0
    smoke_timer: float = 0.0


@dataclass
class Particle:
    kind: str  # "smoke" | "fire" | "spark" | "ring" | "muzzle"
    x: float
    y: float
    vx: float
    vy: float
    size: float
    end_size: float
    age: float = 0.0
    max_age: float = 0.5
    color_rgba: tuple[int, int, int, int] = (255, 180, 70, 220)


@dataclass
class ReticleState:
    active: bool = False
    x: float = 0.0
    y: float = 0.0
    angle: float = 0.0
    lock_progress: float = 0.0
    locked: bool = False
