# Air Escort — Project Context & Architecture

## Overview

**Air Escort** is a Windows desktop cursor-companion overlay written in **Python 3.12+ and PySide6** with zero external image/audio assets (all aircraft, effects, and icons are drawn procedurally with `QPainter`). It runs only when explicitly launched by the user and renders transparent, always-on-top, click-through aircraft across all connected monitors.

---

## Repository & Module Map

- **`main.py`** — Application entry point (`AirEscortApp`, `parse_args`, `main`).
  - Parses CLI options (`--aircraft`, `--mode`, `--squadron`, `--scale`, `--speed`, `--opacity`, `--minimized`) whose defaults come directly from `AppSettings` in `air_escort/config.py`.
  - Creates one `ScreenOverlay` per `QScreen` (and rebuilds overlays dynamically on `screenAdded` / `screenRemoved`).
  - Runs the 60 FPS `QTimer` loop (`16 ms`), polls global hotkeys, reads `QCursor.pos()`, disables cursor interference when hovering over the visible `ControlPanel`, steps `SimulationEngine`, moves the OS cursor when snatch/knockback requests it, and triggers `overlay.update()`.
- **`run_air_escort.bat`** — Windows launcher that prefers `pythonw` (no console window) and falls back to `python`, forwarding any CLI arguments (`%*`).
- **`air_escort/__init__.py`** — Package metadata (`APP_NAME`, `VERSION`).
- **`air_escort/config.py`** — Enums (`AircraftKind`, `BehaviorMode`), `Livery` palettes (`JET_LIVERIES`, `PROP_LIVERIES`, `HELI_LIVERIES`), `get_livery()`, and **`AppSettings`** (the single source of truth for startup defaults).
- **`air_escort/physics.py`** — Angle/vector math helpers (`wrap_angle`, `angle_diff`, `lerp`, `clamp`, `hypot`, `normalize`, `point_in_rects`, `clamp_point_to_screens`) and aerodynamic specs (`AIRCRAFT_SPECS` for `FIGHTER_JET`, `PROP_PLANE`, and `HELICOPTER`).
- **`air_escort/entities.py`** — Runtime state dataclasses (`Aircraft`, `TrailPoint`, `Projectile`, `Particle`, `ReticleState`).
- **`air_escort/simulation.py`** — `SimulationEngine`: manages aircraft fleet/squadron (`MAX_SQUADRON_SIZE = 10`), flight physics, weapons, explosions, targeting reticle, blast knockback, and cursor snatch state machine.
- **`air_escort/renderer.py`** — Pure `QPainter` vector renderer (`render_scene`, `create_tray_icon`).
- **`air_escort/overlay.py`** — `ScreenOverlay(QWidget)`: frameless, topmost, translucent, click-through per-monitor surface.
- **`air_escort/win32_utils.py`** — Win32 `ctypes` helpers (`make_window_clickthrough`, `GlobalHotkeyPoller`).
- **`air_escort/ui_panel.py`** — `ControlPanel` ("Flight Deck" window) and `TrayController` (`QSystemTrayIcon` + context menu).
- **`tests/test_simulation.py`** — Headless unit tests covering flight physics, attack/knockback, cursor snatch, squadron presets, CLI/UI sync, and `QPainter` rendering.

---

## Core Design & Invariants

### 1. Multi-Monitor Click-Through Overlays
- Every `QScreen` gets its own `ScreenOverlay` positioned at `screen.geometry()`.
- Monitor coordinates can be negative (e.g., secondary monitors to the left/above primary). `ScreenOverlay.paintEvent` translates the `QPainter` by `(-screen_rect.x(), -screen_rect.y())` so `render_scene()` always operates in unified global desktop coordinates.
- `ScreenOverlay.showEvent` calls `make_window_clickthrough(hwnd)` which sets `WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE` via `GetWindowLongPtrW` / `SetWindowLongPtrW`.
  - **Important invariant**: Never call `SetLayeredWindowAttributes` on Qt `WA_TranslucentBackground` windows, as it breaks per-pixel alpha transparency.

### 2. Flight Physics
- **Fixed-Wing (`FIGHTER_JET`, `PROP_PLANE`)**: Always maintain forward speed (`>= min_speed * speed_multiplier`). When far from the cursor, they intercept with velocity lead; when near, `_orbit_vector_heading` blends tangential circulation and radial correction so they circle continuously around the cursor with banking proportional to turn rate.
- **Helicopter (`HELICOPTER`)**: Uses a 2D PD spring-damper controller toward a standoff offset (`standoff_radius` staggered by `slot_angle`). When the cursor stops, velocity damps cleanly to near zero and the helicopter hovers in place with sinusoidal altitude bobbing (`hover_phase`), while rotating its nose toward the cursor.

### 3. Behavior Modes & Safety Guards
- **`FOLLOW`**: Pure wingman escort (planes orbit, helicopters hover).
- **`STRAFE`**: Activates `ReticleState` around the cursor, alternates fixed-wing inbound passes with turnaround loops (and orbits helicopters at standoff firing range), fires 3-round tracer bursts and homing mini-missiles, and spawns explosions. If `knockback_enabled` is `True`, missile hits nudge the cursor ~20 px away from the blast.
- **`SNATCH`**: One aircraft (`active_snatcher_id`) dives to the cursor, latches on within `34 * scale` px, and tows the cursor toward a destination 320–560 px away (clamped inside `screen_rects`). Automatically releases on reaching goal, after `2.0s` max carry time, or early if the user resists (`snatch_struggle > 150.0` px), then enters cooldown.
- **`CHAOS`**: Runs strafing/missiles/knockback alongside periodic cursor snatches.
- **User Protection**:
  - `main.py` passes `allow_cursor_interference=False` whenever `ControlPanel` is visible and contains the cursor, preventing snatch/knockback from fighting UI clicks.
  - `GlobalHotkeyPoller` (`GetAsyncKeyState` rising-edge polling) always listens for:
    - `Ctrl+Alt+S`: Safe `FOLLOW` mode (unpauses, cancels snatch/attacks)
    - `Ctrl+Alt+P`: Pause / Resume
    - `Ctrl+Alt+M`: Cycle `BehaviorMode`
    - `Ctrl+Alt+Q`: Quit

### 4. Squadron Mode
- Supports presets (`escort`, `v_flight`, `mixed`, `swarm`) and manual `+ Jet` / `+ Prop` / `+ Heli` / `- Remove` (1 to `MAX_SQUADRON_SIZE = 10`).
- `_rebalance_slots()` distributes `slot_angle` and `orbit_radius_offset` across members and `get_livery()` cycles through distinct palettes per aircraft kind.

---

## Configuration & Tuning

- **Startup Defaults**: Edit `AppSettings` in **`air_escort/config.py`** (`aircraft_kind`, `mode`, `knockback_enabled`, `show_effects`, `scale`, `speed_multiplier`, `opacity`, `paused`). `main.py` reads `AppSettings()` for all CLI defaults.
- **Flight Tuning**: Edit `AIRCRAFT_SPECS` in **`air_escort/physics.py`** (cruise/sprint/min speeds, turn rates, orbit/standoff radii, damping).
- **Colors / Liveries**: Edit `JET_LIVERIES`, `PROP_LIVERIES`, or `HELI_LIVERIES` in **`air_escort/config.py`**.

---

## Running & Testing

```powershell
# Launch (or double-click run_air_escort.bat)
python main.py

# Example CLI overrides
python main.py --aircraft heli --mode strafe --scale 1.2 --speed 1.0
python main.py --squadron mixed --minimized

# Run unit tests & syntax check
python -m unittest discover -s tests -v
python -m compileall -q air_escort main.py tests
```
