# Air Escort

A Windows desktop cursor companion (inspired by *Cursor Duck*) featuring vector-art airplanes and attack helicopters that follow, orbit, hover near, or playfully attack your mouse cursor across all monitors.

## Features

- **3 Detailed Vector Aircraft**:
  - **Fighter Jet**: Fast swept-wing interceptor with twin afterburners, banking foreshortening, and wingtip contrails. Circles continuously around your cursor.
  - **Prop Plane**: Classic agile prop plane with spinning propeller disc, wing roundels, and light contrails. Circles around your cursor.
  - **Attack Helicopter**: Smooth 2D velocity physics with spinning 4-blade main & tail rotors. Flies to your cursor and **hovers in place** when your mouse stops.
- **4 Flight & Attack Modes**:
  - **Follow**: Pure wingman mode — planes orbit your cursor, helicopters hover nearby.
  - **Strafe & Missiles**: Locks a tactical reticle onto your cursor, performs strafing runs, fires tracer bursts, and launches homing mini-missiles with explosions (and optional **Blast Knockback**).
  - **Cursor Snatch**: Swoops in, latches onto your cursor with a grapple cable, and drags it across the screen before releasing (you can shake/pull the mouse to break free early!).
  - **Full Chaos**: Combines strafing, missiles, knockback, and occasional cursor snatches.
- **Squadron Mode**: Spawn multiple aircraft at once with presets (`Escort`, `3-Jet V`, `Mixed 3`, `Swarm 5`) or build your own wing up to 10 aircraft.
- **Multi-Monitor & Click-Through**: Runs transparently over all screens without blocking clicks, and disables cursor interference whenever your mouse is over the Flight Deck window.

## How to Start

Double-click **`run_air_escort.bat`**, or run from a terminal:

```powershell
python main.py
```

Optional CLI flags:

```powershell
python main.py --aircraft heli
python main.py --squadron escort --mode strafe
python main.py --minimized
```

## Global Safety Hotkeys

- `Ctrl + Alt + S` — **Safe Follow Mode** (immediately cancels attacks & cursor snatch)
- `Ctrl + Alt + P` — **Pause / Resume**
- `Ctrl + Alt + M` — **Cycle Mode**
- `Ctrl + Alt + Q` — **Quit Air Escort**

Closing the Flight Deck window minimizes it to the **System Tray** icon; click the tray icon to reopen it or right-click for quick controls.
