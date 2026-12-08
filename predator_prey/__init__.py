"""Predator-prey flocking simulator: prey flock and graze a renewable food
grid, predators hunt prey, tilt biases movement, and shaking scatters
creatures. See README.md for controls.

Badge entry point. The simulation, camera and drawing are the shared core
(controller, world, camera, render, ...); this file only wires them to the
badge's display (badge_canvas) and controls (badge_input).
"""

import os
import sys

APP_DIR = "/system/apps/predator_prey"
os.chdir(APP_DIR)
sys.path.insert(0, APP_DIR)

import controller
import render
import badge_canvas
import badge_input

# Pebbles on bare soil only from x5 in (render.LANDMARK_MIN_ZOOM: shared
# 0.8, which on the badge is x2): at x2 they were ~320 rectangles a frame,
# most of its drawing, and x2 ran at ~9 fps (v92). Grass squares already
# show the camera moving at x2. To have them at x2 again: 0.8.
render.LANDMARK_MIN_ZOOM = 2.0

badge.mode(HIRES | VSYNC)
badge.default_clear = None

# Tilting is a control here (it makes wind), so the firmware's automatic
# flip to upside-down when the badge tips past vertical is switched off
# and the display is locked to its normal orientation. Restored on exit.
try:
    _previous_autorotate = badge.autorotate()
    badge.autorotate(False)
    badge.rotate_180(False)
except (AttributeError, TypeError):
    _previous_autorotate = None

PROFILE = {
    "world_width": 720.0,
    "world_height": 540.0,
    "capacity": 140,          # starting populations and caps: species.py
    # Zoom levels above the whole world, as shown: x2, x5, x8 closer.
    "zoom_levels": (2.0, 5.0, 8.0),
    "zoom_relative": True,
    "sim_hz": 12,
    "max_steps_per_frame": 1,
    "ui_scale": 1,
    "start_overlays": True,
    "can_drive": True,        # the touch D-pad steers a followed creature
    "clock": lambda: badge.ticks,
}

app = controller.App(badge_canvas.BadgeCanvas(), PROFILE)
controls = badge_input.BadgeInput()


def update():
    now = badge.ticks
    app.frame(now, badge.ticks_delta, controls.poll(now))


def on_exit():
    if _previous_autorotate is not None:
        try:
            badge.autorotate(_previous_autorotate)
        except (AttributeError, TypeError):
            pass


run(update)
