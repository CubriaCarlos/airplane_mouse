"""Configuration models, enums, and aircraft liveries for Air Escort."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class AircraftKind(str, Enum):
    FIGHTER_JET = "jet"
    PROP_PLANE = "prop"
    HELICOPTER = "heli"

    @property
    def label(self) -> str:
        return {
            AircraftKind.FIGHTER_JET: "Fighter Jet",
            AircraftKind.PROP_PLANE: "Prop Plane",
            AircraftKind.HELICOPTER: "Attack Heli",
        }[self]


class BehaviorMode(str, Enum):
    FOLLOW = "follow"
    STRAFE = "strafe"
    SNATCH = "snatch"
    CHAOS = "chaos"

    @property
    def label(self) -> str:
        return {
            BehaviorMode.FOLLOW: "Follow",
            BehaviorMode.STRAFE: "Strafe & Missiles",
            BehaviorMode.SNATCH: "Cursor Snatch",
            BehaviorMode.CHAOS: "Full Chaos",
        }[self]


@dataclass(frozen=True)
class Livery:
    name: str
    primary: tuple[int, int, int]
    secondary: tuple[int, int, int]
    accent: tuple[int, int, int]
    canopy: tuple[int, int, int]
    trim: tuple[int, int, int]
    glow: tuple[int, int, int]


JET_LIVERIES: tuple[Livery, ...] = (
    Livery(
        name="Interceptor Slate",
        primary=(82, 96, 114),
        secondary=(54, 64, 78),
        accent=(235, 130, 45),
        canopy=(52, 165, 235),
        trim=(215, 224, 234),
        glow=(255, 165, 55),
    ),
    Livery(
        name="Arctic Falcon",
        primary=(214, 222, 232),
        secondary=(120, 136, 156),
        accent=(220, 58, 68),
        canopy=(45, 145, 215),
        trim=(45, 55, 70),
        glow=(110, 215, 255),
    ),
    Livery(
        name="Nighthawk Viper",
        primary=(48, 54, 66),
        secondary=(30, 34, 42),
        accent=(64, 200, 175),
        canopy=(245, 185, 55),
        trim=(140, 155, 175),
        glow=(255, 130, 45),
    ),
    Livery(
        name="Desert Raptor",
        primary=(176, 152, 116),
        secondary=(132, 110, 82),
        accent=(205, 78, 52),
        canopy=(65, 165, 210),
        trim=(236, 226, 204),
        glow=(255, 175, 65),
    ),
)

PROP_LIVERIES: tuple[Livery, ...] = (
    Livery(
        name="Crimson Baron",
        primary=(198, 48, 52),
        secondary=(146, 32, 38),
        accent=(246, 206, 70),
        canopy=(115, 205, 245),
        trim=(245, 244, 238),
        glow=(220, 235, 250),
    ),
    Livery(
        name="Pacific Mustang",
        primary=(184, 194, 204),
        secondary=(116, 128, 142),
        accent=(44, 122, 210),
        canopy=(90, 190, 240),
        trim=(235, 195, 60),
        glow=(225, 238, 250),
    ),
    Livery(
        name="Emerald Spitfire",
        primary=(74, 122, 86),
        secondary=(52, 88, 62),
        accent=(238, 184, 58),
        canopy=(120, 205, 240),
        trim=(238, 235, 220),
        glow=(215, 232, 245),
    ),
)

HELI_LIVERIES: tuple[Livery, ...] = (
    Livery(
        name="Tactical Olive",
        primary=(82, 98, 72),
        secondary=(54, 66, 48),
        accent=(235, 168, 48),
        canopy=(65, 178, 225),
        trim=(190, 202, 175),
        glow=(255, 170, 60),
    ),
    Livery(
        name="Coast Guard Rescue",
        primary=(236, 94, 48),
        secondary=(184, 62, 28),
        accent=(248, 248, 250),
        canopy=(58, 165, 225),
        trim=(36, 46, 60),
        glow=(255, 205, 80),
    ),
    Livery(
        name="Stealth Gunship",
        primary=(56, 62, 74),
        secondary=(36, 40, 48),
        accent=(225, 68, 78),
        canopy=(55, 195, 185),
        trim=(165, 176, 190),
        glow=(255, 125, 45),
    ),
)


def get_livery(kind: AircraftKind, index: int) -> Livery:
    palette = {
        AircraftKind.FIGHTER_JET: JET_LIVERIES,
        AircraftKind.PROP_PLANE: PROP_LIVERIES,
        AircraftKind.HELICOPTER: HELI_LIVERIES,
    }[kind]
    return palette[index % len(palette)]


@dataclass
class AppSettings:
    aircraft_kind: AircraftKind = AircraftKind.FIGHTER_JET
    mode: BehaviorMode = BehaviorMode.FOLLOW
    knockback_enabled: bool = True
    show_effects: bool = True
    scale: float = 1.0
    speed_multiplier: float = 1.0
    opacity: float = 1.0
    paused: bool = False
    squadron_presets: tuple[str, ...] = field(
        default=("escort", "v_flight", "mixed", "swarm"), init=False
    )
