# Architecture

One simulation, several displays. Everything that decides *what happens*
and *what it looks like* is in `core/`; each device has a thin platform
layer in `platforms/<device>/` that supplies a screen, input and settings.

```
src/
  core/                    device-independent (MicroPython + CPython)
    species.py             the food web, as data; colours as (r, g, b)
    world.py               simulation: creatures, food grid, wind, reintroduction
    camera.py              zoom levels, panning, follow modes
    filters.py             accelerometer (in g) -> tilt wind, shake events
    render.py              all drawing, through a Canvas
    controller.py          App: one frame = input -> camera/world -> sim step -> draw
  platforms/badge/         GitHub Universe badge (RP2350, 320x240)
    __init__.py            entry point: badge Profile, run(update)
    badge_canvas.py        Canvas on the badge `screen` (documents the Canvas API)
    badge_input.py         buttons, touch pads, touch D-pad, IMU -> FrameInput
    touchchip.py           analog D-pad strength from the CAP1208 touch chip
    README.md, icon.png
  platforms/pi/            Raspberry Pi / any computer with pygame (fullscreen)
    main.py                entry point: Pi Profile (world shaped like the screen)
    pygame_canvas.py       Canvas on a pygame surface
    keyboard_input.py      keys -> FrameInput (aquarium mode; arrows pan)
    terminal_keys.py       the same keys from a terminal or keys.py (over SSH)
    keys.py                sends keys to the running app
    micropython.py         no-op stand-in for the badge's @micropython.native
    README.md              install, keys, autostart; .desktop and .service files
  build.py                 assembles a flat app folder: core + one platform
  tuning/balance_ranges.py plausible ranges for the ecosystem's tunable
                           settings (tests and tuning only; not built in)
```

How the simulation is tuned -- which species settings are locked (how
they look) and which can be adjusted (how the ecosystem behaves), and
the goals it's measured against -- is in ECOSYSTEM.md.

`python3 build.py badge OUT` (or `pi`) copies core and platform files side by side
(the badge needs one flat folder; core modules import each other by bare
name, which works the same everywhere). It refuses module names the
badge's menu app already uses (`app`, `ui`, ...), since the menu runs in
the same Python session.

## The three interfaces

**Canvas** (drawing; full list in `platforms/badge/badge_canvas.py`):
`width`, `height`, `color(rgb)`, `set_color`, `clear`, `rect`, `circle`,
`ring`, `line`, `text`, `measure_text`, `new_image` (+ `set_color`, `put`)
and `blit`. Colours are converted once, when the renderer starts. The
font, and so text size, belong to the canvas.

**FrameInput** (one dict per frame, all keys optional; see
`core/controller.py`): `intents` (zoom_in, zoom_out, species_prev,
species_next, follow_toggle, next_member, overlay_toggle, debug_toggle,
aquarium -- back to the All view, no follow, no overlays),
`steer` (x, y), `accel` (in g; drives tilt wind and shake), or `wind` /
`shake` directly, `light` (0..1) and `occupied` (bool) for room sensing,
and `debug` (an extra debug-panel line). A platform maps its own controls
to these -- buttons and touch pads on the badge, keys at a terminal, a
light sensor on a Pi.

**Profile** (settings dict passed to `App`): world size, creature
capacity, `population_scale`, sim rate, `think_groups`, `ui_scale`,
`creature_min_scale` (smallest drawn creature size),
`zoom_levels` (magnifications of the levels above the All view),
`start_overlays` (False = "aquarium mode"), `can_drive` (whether steering
a followed creature is possible; otherwise steering only pans) and a
`clock` for the debug timings.

## Resolution independence

- **Zoom** is described by *magnification*: x1 shows a view 320 world
  units wide on any display (`camera.REF_VIEW_W`). The overview fits the
  whole world. So x1/x2/x4 show the same amount of world on the badge
  and on a 1360x768 screen, just with more pixels.
- Everything tied to the zoom -- wind strength, when pebbles appear, when
  the overview switches to the one-blit food image -- uses magnification,
  not pixels per unit. The label shown on screen is the exception: it says
  how many times closer than the All view a level is
  (`Camera.zoom_label`). Both devices set their levels that way too
  (profile `zoom_relative`: badge x2, x5, x8; Pi x2, x4, x6), so the
  same label shows a different magnification on each.
- **Camera speeds** are in screen widths per second, so motion looks the
  same on any display.
- **UI sizes** (census dots, paddings, the energy bar, the wind compass,
  rings) are badge pixels times `ui_scale`, a whole number (1 on the
  badge). Text uses the canvas font.

On the badge all of these work out to exactly the old numbers: the
refactored app was frame-for-frame identical to v26 (pixels and simulation
state), checked by `tests/equiv.py` over a scripted 3,200-frame session.
(The simulation has changed since -- overgrazing, v32 -- so equiv.py
now compares a change against the previous version's output, e.g. to
check that a refactor changes nothing.)

## Room sensing (light, occupancy)

`World.set_environment(light, occupied)` records them each frame they're
given (`world.light`, `world.occupied`, shown in the debug panel when
present). Nothing reacts to them yet: that's where their effects on the
ecosystem go.

## Adding a device

Write `platforms/<device>/` with a Canvas, something that builds a
FrameInput each frame, and an entry point that makes
`controller.App(canvas, profile)` and calls `app.frame(now_ms,
delta_ms, frame_input)` once per display frame. `platforms/pi/` is the
smallest complete example; `tests/test_pi.py` runs it headless.
