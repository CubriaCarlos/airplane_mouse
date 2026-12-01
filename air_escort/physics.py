"""Math helpers and aerodynamic specs for aircraft flight physics."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .config import AircraftKind

ScreenRect = tuple[int, int, int, int]


def wrap_angle(angle: float) -> float:
    """Wrap radians into [-pi, pi]."""
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


def angle_diff(current: float, target: float) -> float:
    """Shortest signed angular delta from current to target in [-pi, pi]."""
    return wrap_angle(target - current)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def hypot(dx: float, dy: float) -> float:
    return math.hypot(dx, dy)


def normalize(dx: float, dy: float) -> tuple[float, float, float]:
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return (1.0, 0.0, 0.0)
    return (dx / length, dy / length, length)


def point_in_rects(x: float, y: float, rects: list[ScreenRect]) -> bool:
    for rx, ry, rw, rh in rects:
        if rx <= x < rx + rw and ry <= y < ry + rh:
            return True
    return False


def clamp_point_to_screens(
    x: float, y: float, rects: list[ScreenRect], margin: float = 8.0
) -> tuple[float, float]:
    """Clamp (x, y) to the nearest point inside the union of monitor rects."""
    if not rects:
        return (x, y)

    best_x, best_y = x, y
    best_dist_sq = float("inf")

    for rx, ry, rw, rh in rects:
        min_x = rx + margin
        max_x = rx + max(margin, rw - margin)
        min_y = ry + margin
        max_y = ry + max(margin, rh - margin)
        cx = clamp(x, min_x, max_x)
        cy = clamp(y, min_y, max_y)
        dx = x - cx
        dy = y - cy
        d2 = dx * dx + dy * dy
        if d2 < best_dist_sq:
            best_dist_sq = d2
            best_x, best_y = cx, cy
            if d2 == 0.0:
                break

    return (best_x, best_y)


@dataclass(frozen=True)
class AircraftSpec:
    cruise_speed: float
    sprint_speed: float
    min_speed: float
    turn_rate: float
    orbit_radius: float
    standoff_radius: float
    accel: float
    damping: float
    wing_span: float
    body_length: float
    can_hover: bool


AIRCRAFT_SPECS: dict[AircraftKind, AircraftSpec] = {
    AircraftKind.FIGHTER_JET: AircraftSpec(
        cruise_speed=360.0,
        sprint_speed=640.0,
        min_speed=290.0,
        turn_rate=4.35,
        orbit_radius=125.0,
        standoff_radius=125.0,
        accel=460.0,
        damping=0.0,
        wing_span=40.0,
        body_length=48.0,
        can_hover=False,
    ),
    AircraftKind.PROP_PLANE: AircraftSpec(
        cruise_speed=255.0,
        sprint_speed=445.0,
        min_speed=205.0,
        turn_rate=4.95,
        orbit_radius=95.0,
        standoff_radius=95.0,
        accel=360.0,
        damping=0.0,
        wing_span=44.0,
        body_length=38.0,
        can_hover=False,
    ),
    AircraftKind.HELICOPTER: AircraftSpec(
        cruise_speed=260.0,
        sprint_speed=435.0,
        min_speed=0.0,
        turn_rate=4.4,
        orbit_radius=205.0,
        standoff_radius=62.0,
        accel=980.0,
        damping=4.8,
        wing_span=44.0,
        body_length=46.0,
        can_hover=True,
    ),
}
