"""The app itself, independent of any device: owns the world, camera and
renderer, turns one frame's input into actions, steps the simulation and
draws. A platform's entry point builds a Profile and a Canvas, then calls
App.frame() once per display frame with a FrameInput.

Profile (dict; every key optional, see DEFAULT_PROFILE):
    world_width, world_height, capacity   world size and creature slots
    population_scale    multiplies every species' start count and cap
    sim_hz, max_steps_per_frame, think_groups   simulation pacing
    ui_scale            whole-number multiplier for fixed UI sizes
    creature_min_scale  multiplier for creatures' minimum drawn size
                        (2-3 badge pixels); default ui_scale
    zoom_levels         magnifications of the zoom levels above the All
                        view (default camera.DETAIL_ZOOMS: 1, 2, 4); 1
                        shows a view 320 world units wide. The last one is
                        where follow picks an individual.
    zoom_relative       True: zoom_levels are instead how many times closer
                        than the All view each level is -- the number shown
                        in the corner (2 = "x2")
    start_overlays      census bar etc. shown at start (aquarium: False)
    can_drive           steering input drives a followed creature (god
                        mode); without it, steering only pans the camera
    clock               () -> ms, for the debug timings

FrameInput (dict, made fresh each frame; every key optional):
    "intents"   a set of intent names (INTENTS) triggered this frame;
                "aquarium" returns to the All view with no follow, no
                overlays and no debug panel
    "steer"     (x, y), each -1..1: D-pad / arrow keys held, or None
    "accel"     (ax, ay, az) in g, from an accelerometer, or None; drives
                tilt wind and shake detection (core/filters.py)
    "wind"      (x, y), each -1..1, set directly (no accelerometer)
    "shake"     0..1: scatter this fraction of creatures (no accelerometer)
    "light"     0..1 ambient light level, or None if unknown
    "occupied"  True / False: someone in the room, or None if unknown
    "debug"     an extra line for the debug panel (platform specific)
"""

import gc

import species as sp
import world as world_mod
import camera as camera_mod
import filters
import render

INTENTS = ("zoom_in", "zoom_out", "species_prev", "species_next",
           "follow_toggle", "next_member", "overlay_toggle", "debug_toggle",
           "aquarium")

DEFAULT_PROFILE = {
    "world_width": 720.0,
    "world_height": 540.0,
    "capacity": 140,
    "population_scale": 1.0,
    "sim_hz": 12,
    # One sim step per rendered frame at most: if the device can't keep
    # up, the simulation runs in slow motion instead of piling up catch-up
    # steps (which made slow frames even slower).
    "max_steps_per_frame": 1,
    "think_groups": world_mod.THINK_GROUPS,
    "ui_scale": 1,
    "creature_min_scale": None,
    "zoom_levels": None,
    "zoom_relative": False,
    "start_overlays": True,
    "can_drive": True,
    "clock": None,
}

MAX_FRAME_DT = 0.25  # clamp long hitches (e.g. GC) so nothing teleports
SHAKE_MESSAGE_MS = 1200
RETURN_MESSAGE_MS = 2500

# Wind drift at full tilt, in world units/sec at magnification x1. It
# scales with the magnification and only blows on the creatures currently
# on screen: zoomed all the way out it's a gentle breeze across the whole
# world (~2.7 units/sec on the badge), and each zoom level in concentrates
# it on a smaller area at double the strength (x4: ~24 units/sec, about a
# running prey's pace).
WIND_WORLD_PER_SEC = 6.0

NO_INPUT = {}


def _ema(old, new, k=0.1):
    return new if old == 0.0 else old + (new - old) * k


class App:
    def __init__(self, canvas, profile=None):
        p = dict(DEFAULT_PROFILE)
        if profile:
            p.update(profile)
        self.profile = p
        if p["population_scale"] != 1.0:
            sp.scale_populations(p["population_scale"])
        world_mod.THINK_GROUPS = p["think_groups"]
        self.sim_dt = 1.0 / p["sim_hz"]
        self.max_steps = p["max_steps_per_frame"]
        self.can_drive = p["can_drive"]
        self.clock = p["clock"] or (lambda: 0)

        self.world = world_mod.World(p["world_width"], p["world_height"], p["capacity"])
        self.world.populate()
        self._seen_return = None
        self.camera = camera_mod.Camera(p["world_width"], p["world_height"],
                                        canvas.width, canvas.height, p["zoom_levels"],
                                        p["zoom_relative"])
        self.renderer = render.Renderer(canvas, p["ui_scale"], p["creature_min_scale"])
        self.tilt = filters.TiltFilter()
        self.shake = filters.ShakeDetector()

        self.accumulator = 0.0
        self.show_debug = False
        # Overlays: the census bar, the follow info panel, the wind compass
        # and on-screen notices. overlay_toggle hides / shows them all;
        # changing what the census bar shows (species, follow on/off)
        # brings them back.
        self.show_overlays = p["start_overlays"]
        self.message = None
        self.message_until = 0
        self.stats = {"pad": None, "shake": 0.0, "fps": 0.0, "frame_ms": 0.0, "step_ms": 0.0,
                      "steps": 0, "draw_ms": 0.0, "mem_k": 0}
        self._mem_check_at = 0

    def frame(self, now, ticks_delta, inp=NO_INPUT):
        """One display frame. `now`: ms clock; `ticks_delta`: ms since the
        last frame; `inp`: this frame's FrameInput (module docstring)."""
        world = self.world
        camera = self.camera
        if self.stats["pad"] is None and "debug" in inp:
            self.stats["pad"] = ""   # the platform has a debug line: reserve it

        dt_frame = ticks_delta / 1000.0 if ticks_delta > 0 else 0.0
        if dt_frame > MAX_FRAME_DT:
            dt_frame = MAX_FRAME_DT

        accel = inp.get("accel")
        if accel is not None:
            ax, ay, az = accel
            wind_x, wind_y = self.tilt.update(ax, ay, az, now)
            shake_strength = self.shake.update(ax, ay, az, now)
        else:
            wind_x, wind_y = inp.get("wind") or (0.0, 0.0)
            shake_strength = inp.get("shake")
        if shake_strength:
            world.request_perturb(shake_strength)
            self.message = "shake!"
            self.message_until = now + SHAKE_MESSAGE_MS

        if "light" in inp or "occupied" in inp:
            world.set_environment(inp.get("light"), inp.get("occupied"))

        intents = inp.get("intents") or ()
        if "zoom_in" in intents:
            camera.zoom_in(world)
        if "zoom_out" in intents:
            camera.zoom_out(world)
        changed = False
        if "species_prev" in intents:
            changed = camera.step_species(world, -1)   # (not in the All / everyone views)
        if "species_next" in intents:
            changed = camera.step_species(world, 1) or changed
        if "follow_toggle" in intents:
            camera.toggle_follow(world)
            changed = True
        if changed:
            self.show_overlays = True   # so it's clear what the press just changed
        if "next_member" in intents:
            camera.next_member(world)
        if "overlay_toggle" in intents:
            self.show_overlays = not self.show_overlays
        if "debug_toggle" in intents:
            self.show_debug = not self.show_debug
        if "aquarium" in intents:
            camera.reset(world)
            self.show_overlays = False
            self.show_debug = False
        # Steering: drive the followed individual (god mode, where the
        # device supports it), else move the camera (in species follow,
        # overriding it while held).
        dx, dy = inp.get("steer") or (0.0, 0.0)
        if self.can_drive and camera.follow_id >= 0:
            world.set_drive(camera.follow_id, dx, dy)
        else:
            world.set_drive(-1, 0.0, 0.0)
            camera.manual_pan(dx, dy, dt_frame)

        if world.last_return is not self._seen_return:
            self._seen_return = world.last_return
            sid, _when, edge = self._seen_return
            if sp.ROLE_BY_ID[sid] == sp.APEX:
                self.message = "a %s is back, from the %s!" % (sp.NAMES[sid], edge)
            else:
                self.message = "%s are back, from the %s" % (sp.PLURAL_BY_ID[sid], edge)
            self.message_until = now + RETURN_MESSAGE_MS
        if self.message is not None and now >= self.message_until:
            self.message = None

        camera.update(world, dt_frame, self.accumulator)
        world.set_wind(wind_x, wind_y, WIND_WORLD_PER_SEC * camera.magnification(),
                       camera.view_bounds())
        world.wind_immune = camera.follow_id  # main character: the wind can't touch it

        sim_dt = self.sim_dt
        self.accumulator += dt_frame
        clock = self.clock
        step_start = clock()
        steps = 0
        while self.accumulator >= sim_dt:
            world.step(sim_dt)
            self.accumulator -= sim_dt
            steps += 1
            if steps >= self.max_steps:
                if self.accumulator > sim_dt:
                    self.accumulator = sim_dt  # drop backlog instead of spiraling
                break
        step_ms = clock() - step_start

        # Time elapsed since the last sim step: creatures are drawn this far
        # ahead along their velocity, so motion is smooth between steps.
        lead = self.accumulator

        stats = self.stats
        draw_start = clock()
        self.renderer.draw_frame(world, camera, lead, self.show_debug, self.show_overlays,
                                 stats, self.message)
        draw_ms = clock() - draw_start

        if self.show_debug:
            if ticks_delta > 0:
                stats["fps"] = _ema(stats["fps"], 1000.0 / ticks_delta)
                stats["frame_ms"] = _ema(stats["frame_ms"], float(ticks_delta))
            if steps:
                stats["step_ms"] = _ema(stats["step_ms"], step_ms / steps, 0.2)
            stats["steps"] = steps
            stats["draw_ms"] = _ema(stats["draw_ms"], float(draw_ms))
            stats["pad"] = inp.get("debug")
            # Peak-hold the shake score so a quick shake is readable.
            stats["shake"] = max(self.shake.score, stats["shake"] * 0.97)
            if now >= self._mem_check_at:
                stats["mem_k"] = gc.mem_free() // 1024 if hasattr(gc, "mem_free") else 0
                self._mem_check_at = now + 1000
