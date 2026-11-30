"""Predator-prey on a Raspberry Pi (or any computer with Python and
pygame): fullscreen, normally left alone in "aquarium mode" -- the whole
world in view, no overlays. Keys for the occasional look around are in
keyboard_input.py (and README.md).

    python3 main.py                 fullscreen at the display's own size
    python3 main.py --windowed      in a window (default 1360x768)
    python3 main.py --size 1360x768 --fps 30

The world is a whole number of vegetation squares across and down, in
the screen's shape, so the All view fills the screen with whole squares
at every edge; populations are scaled to its area (the badge world is
720x540). See grid_for_screen.

Works with pygame 2 (Raspberry Pi OS Bookworm) and pygame 1.9 (Buster).
"""

import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import pygame

import controller
import species as sp
import world as world_mod
import pygame_canvas
import keyboard_input

BADGE_AREA = 720.0 * 540.0
# World size, in vegetation squares (24 world units each) down the screen:
# the grid nearest this that fills the screen is used (see grid_for_screen).
# Fewer squares: a smaller world, fewer and bigger creatures on screen.
WORLD_ROWS = 30
MAX_EDGE_GAP_PX = 1.0     # how far the grid's shape may miss the screen's
BADGE_CAPACITY = 140
REF_SCREEN_H = 240        # the badge's height: UI sizes scale from it
FONT_PX_PER_SCALE = 11    # pygame's default font at 11 px ~ the badge font
# Smallest a creature is drawn, in badge pixels times this (each species'
# minimum follows its size: render.CREATURE_MIN_PER_RADIUS). In the All
# view most creatures are drawn at this minimum (at 3: voles 3 px, sheep
# 6, bison 10); raise it to make them easier to see across a room.
CREATURE_MIN_SCALE = 3
# Zoom levels above the All view, as shown in the corner: how many times
# closer than the All view ("x2" shows half as much of the world across).
# The last level is the one where follow picks an individual. Any number
# of levels works; ones at x1.05 or less are skipped. The start-up line
# lists how many squares each one shows.
ZOOM_LEVELS = (2.0, 4.0, 6.0)
# The view it starts in (or --start-zoom, --follow / --no-follow,
# --species, --overlays / --no-overlays): the zoom level as shown in the
# corner ("all", "x2", ...); whether follow is on; the selected species
# (None: the first, sheep); whether the overlays (census bar, follow
# panel, wind compass, notices) show -- off is "aquarium mode".
START_ZOOM = "all"
START_FOLLOW = False
START_SPECIES = None
START_OVERLAYS = False


def grid_for_screen(width, height, target_rows=WORLD_ROWS):
    """(cols, rows) of vegetation squares for the world. The All view
    scales the world to fit the screen, so for whole squares at every
    edge the grid must have the screen's shape: cols / rows = width /
    height. That's often only possible with a large grid (1360x768 is
    exactly 85x48), so any grid that misses the screen by less than
    MAX_EDGE_GAP_PX pixels counts as a fit (it can't be seen). Of those,
    the one with the number of rows nearest `target_rows`."""
    best = None
    for rows in range(4, 4 * target_rows + 1):
        cols = max(1, int(rows * width / height + 0.5))
        zoom = min(width / float(cols), height / float(rows))
        gap = max(width - cols * zoom, height - rows * zoom)
        if gap < MAX_EDGE_GAP_PX:
            key = (abs(rows - target_rows), rows)
        else:
            key = (1000 + gap, rows)      # nothing fits: the closest miss
        if best is None or key < best[0]:
            best = (key, cols, rows)
    return best[1], best[2]


def make_profile(width, height, target_rows=WORLD_ROWS, zoom_levels=ZOOM_LEVELS):
    cols, rows = grid_for_screen(width, height, target_rows)
    world_w = cols * world_mod.FOOD_CELL
    world_h = rows * world_mod.FOOD_CELL
    scale = world_w * world_h / BADGE_AREA
    ui_scale = max(1, int(height / REF_SCREEN_H + 0.5))
    profile = {
        "world_width": float(world_w),
        "world_height": float(world_h),
        "population_scale": scale,
        # Room for booms: no species caps here (platform_balance.py), so a
        # full pool mustn't become one (v81: ~300 at the highest seen).
        "capacity": int(BADGE_CAPACITY * scale * 1.5) + 10,
        "sim_hz": 12,
        # Plenty of headroom here: catch up after a hitch instead of
        # running in slow motion like the badge does.
        "max_steps_per_frame": 3,
        "ui_scale": ui_scale,
        "creature_min_scale": CREATURE_MIN_SCALE,
        "zoom_levels": tuple(zoom_levels),
        "zoom_relative": True,
        "start_overlays": START_OVERLAYS,
        "can_drive": False,        # arrow keys pan; no steering creatures
        "clock": lambda: time.perf_counter() * 1000.0,
    }
    return profile, FONT_PX_PER_SCALE * ui_scale


def describe_zoom(camera, food):
    """'all 62x35 squares, x1 13.3x7.5, ...': what each level shows."""
    parts = []
    for k, z in enumerate(camera.levels):
        across = camera.screen_width / z / food.cell_size
        down = camera.screen_height / z / food.cell_size
        name = camera.zoom_label(k)
        if k == 0:
            across, down = min(across, food.cols), min(down, food.rows)
        parts.append("%s %.3gx%.3g" % (name, across, down))
    return ", ".join(parts) + " squares"


def _video_candidates():
    """Video drivers to try, in order (None: SDL's own choice)."""
    if os.environ.get("SDL_VIDEODRIVER") or os.environ.get("WAYLAND_DISPLAY"):
        return [None]
    if not os.environ.get("DISPLAY") and os.path.exists("/tmp/.X11-unix/X0"):
        # Started from SSH (or a console) while the Pi's desktop is
        # running: show it on that desktop's screen.
        os.environ["DISPLAY"] = ":0"
        print("predator_prey: no DISPLAY set; using the desktop on :0")
    if os.environ.get("DISPLAY"):
        return [None]
    # No desktop: draw straight to the screen.
    if pygame.version.vernum[0] >= 2:
        return ["kmsdrm", None]
    return ["fbcon", None]


def _open_display():
    errors = []
    for driver in _video_candidates():
        if driver:
            os.environ["SDL_VIDEODRIVER"] = driver
        try:
            pygame.display.init()
            return
        except pygame.error as exc:
            errors.append("%s: %s" % (driver or "default", exc))
            pygame.display.quit()
            if driver:
                del os.environ["SDL_VIDEODRIVER"]
    raise SystemExit("""predator_prey: couldn't open the screen (%s).

This usually means it was started somewhere that can't reach the Pi's
display, such as an SSH session. Either:
  - Pi with the desktop running: run it from a terminal on the desktop,
    or over SSH with:  DISPLAY=:0 python3 %s
  - Pi without a desktop (Lite): run it on the Pi's own console (keyboard
    plugged into the Pi), or over SSH with sudo:  sudo python3 %s
  - Or install it as a service that starts at boot (see README.md).""" % (
        "; ".join(errors), os.path.abspath(__file__), os.path.abspath(__file__)))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Predator-prey simulation")
    ap.add_argument("--windowed", action="store_true", help="run in a window")
    ap.add_argument("--size", default=None, help="WIDTHxHEIGHT (default: the display's, or 1360x768 windowed)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--frames", type=int, default=0, help="quit after this many frames (testing)")
    ap.add_argument("--screenshot", default=None, help="save the last frame here (testing)")
    ap.add_argument("--debug", action="store_true", help="start with the debug panel on")
    ap.add_argument("--rows", type=int, default=WORLD_ROWS,
                    help="world size: about this many vegetation squares down the screen (default %d)" % WORLD_ROWS)
    ap.add_argument("--zoom", default=None, metavar="M1,M2,...",
                    help="zoom levels above the All view, as shown in the corner: "
                         "times closer than the All view, e.g. 2,4,6 (default %s)"
                    % ",".join("%g" % m for m in ZOOM_LEVELS))
    ap.add_argument("--start-zoom", default=START_ZOOM, metavar="LEVEL",
                    help="zoom level to start at, as shown in the corner: all, x2, ... (default %s)" % START_ZOOM)
    ap.add_argument("--follow", dest="follow", action="store_true", default=START_FOLLOW,
                    help="start with follow on" + (" (default)" if START_FOLLOW else ""))
    ap.add_argument("--no-follow", dest="follow", action="store_false",
                    help="start with follow off" + ("" if START_FOLLOW else " (default)"))
    ap.add_argument("--species", default=START_SPECIES, metavar="NAME",
                    help="selected species at start: " + ", ".join(sp.NAMES[s] for s in sp.MOBILE_IDS))
    ap.add_argument("--overlays", dest="overlays", action="store_true", default=START_OVERLAYS,
                    help="start with the overlays showing" + (" (default)" if START_OVERLAYS else ""))
    ap.add_argument("--no-overlays", dest="overlays", action="store_false",
                    help="start without overlays: aquarium mode" + ("" if START_OVERLAYS else " (default)"))
    ap.add_argument("--no-terminal-keys", action="store_true",
                    help="ignore keys typed in this terminal (keys.py still works)")
    args = ap.parse_args(argv)
    zoom_levels = ZOOM_LEVELS
    if args.zoom:
        try:
            zoom_levels = tuple(float(v) for v in args.zoom.split(",") if v.strip())
            if not zoom_levels or min(zoom_levels) <= 0:
                raise ValueError
        except ValueError:
            ap.error("--zoom takes positive numbers separated by commas, e.g. 2,4,6")
    species = sp.MOBILE_IDS[0]
    if args.species:
        names = dict((sp.NAMES[s], s) for s in sp.MOBILE_IDS)
        name = args.species.strip().lower()
        if name not in names and name.endswith("s") and name[:-1] in names:
            name = name[:-1]     # "voles"
        if name not in names:
            ap.error("--species: one of " + ", ".join(names))
        species = names[name]
    zoom_names = ["all"] + ["x%g" % m for m in zoom_levels]
    start = args.start_zoom.strip().lower()
    if start in ("x1", "1"):
        start = "all"
    elif start[:1].isdigit():
        start = "x" + start
    try:
        start = start if start == "all" else "x%g" % float(start[1:])
    except ValueError:
        pass
    if start not in zoom_names:
        ap.error("--start-zoom: one of " + ", ".join(zoom_names))

    _open_display()
    pygame.font.init()
    pygame.display.set_caption("Predator-Prey")
    if args.size:
        w, h = (int(v) for v in args.size.lower().split("x"))
    elif args.windowed:
        w, h = 1360, 768
    else:
        w, h = 0, 0   # the display's own resolution
    flags = 0 if args.windowed else pygame.FULLSCREEN
    surface = pygame.display.set_mode((w, h), flags)
    if not args.windowed:
        pygame.mouse.set_visible(False)

    width, height = surface.get_size()
    profile, font_px = make_profile(width, height, args.rows, zoom_levels)
    canvas = pygame_canvas.PygameCanvas(surface, font_px)
    app = controller.App(canvas, profile)
    app.show_debug = args.debug
    app.show_overlays = args.overlays
    level = app.camera.level_for(start)
    if level < 0:   # a level skipped on this screen (see below)
        level = 0
    app.camera.start_view(app.world, level, args.follow, species)
    # Keys typed in this terminal (e.g. an SSH session) control the app --
    # unless pygame itself is reading this terminal's keyboard (drawing
    # straight to the screen, with no desktop).
    on_desktop = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    terminal = on_desktop and sys.stdin.isatty() and not args.no_terminal_keys
    keys = keyboard_input.KeyboardInput(terminal)
    if terminal:
        print("predator_prey: keys typed here control the app (q quits); "
              "or use keys.py from another terminal")
    food = app.world.food
    print("predator_prey: %dx%d, world %dx%d (%dx%d squares), ui scale %d, %d creatures" % (
        width, height, profile["world_width"], profile["world_height"], food.cols, food.rows,
        profile["ui_scale"], sum(app.world.pool.counts)))
    print("predator_prey: zoom levels " + describe_zoom(app.camera, food))
    shown = [z / app.camera.levels[0] for z in app.camera.levels[1:]]
    skipped = [m for m in zoom_levels if not any(abs(m - s) < 1e-6 for s in shown)]
    if skipped:
        print("predator_prey: skipped zoom %s: they'd show about as much as the All view"
              % ", ".join("x%g" % m for m in skipped))

    clock = pygame.time.Clock()
    frames = 0
    delta = 0
    try:
        while not keys.quit:
            inp = keys.poll()
            app.frame(pygame.time.get_ticks(), delta, inp)
            pygame.display.flip()
            frames += 1
            if args.frames and frames >= args.frames:
                break
            delta = clock.tick(args.fps)
        if args.screenshot:
            pygame.image.save(surface, args.screenshot)
    except KeyboardInterrupt:
        pass
    finally:
        keys.close()
        pygame.quit()
    return app


if __name__ == "__main__":
    main()
