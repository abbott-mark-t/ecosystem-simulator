"""Core at 1360x768 (the planned Pi display), aquarium mode: no
accelerometer or steering, light / occupancy inputs, occasional terminal
commands. Checks zoom magnifications, camera speeds and UI scale, runs a
while, saves screenshots. usage: test_bigscreen.py [MINUTES] [OUTDIR]"""
import sys, random, os, types
sys.modules["micropython"] = types.SimpleNamespace(native=lambda f: f, viper=lambda f: f)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "core"))
import controller, camera as camera_mod
from pil_canvas import PILCanvas
minutes = float(sys.argv[1]) if len(sys.argv) > 1 else 5
out = sys.argv[2] if len(sys.argv) > 2 else "/tmp/x/big"
os.makedirs(out, exist_ok=True)
random.seed(3)
cv = PILCanvas(1360, 768, font_px=30)
scale = (1280 * 720) / (720 * 540)
app = controller.App(cv, {"world_width": 1280.0, "world_height": 720.0,
                          "capacity": int(140 * scale) + 10, "population_scale": scale,
                          "ui_scale": 3, "start_overlays": False, "can_drive": False})
cam = app.camera
print("levels (zoom):", [round(z, 3) for z in cam.levels],
      "magnification:", [round(z / cam.px_scale, 3) for z in cam.levels])
print("population at start:", sum(app.world.pool.counts), "capacity", app.world.pool.capacity)
assert not app.show_overlays
now = 0
script = {60: {"debug_toggle"}, 120: {"zoom_in"}, 240: {"follow_toggle"}, 400: {"zoom_in"},
          500: {"zoom_in"}, 700: {"next_member"}, 800: {"overlay_toggle"},
          900: {"zoom_out"}, 1000: {"zoom_out"}, 1100: {"zoom_out"}, 1150: {"follow_toggle"}}
shots = {100: "aquarium_debug", 300: "x1_species", 600: "x4_individual", 850: "x4_overlays",
         int(minutes * 720) - 1: "end"}
for k in range(int(minutes * 720)):
    now += 83
    inp = {"intents": script.get(k, ()), "light": 0.5 + 0.5 * ((k // 500) % 2), "occupied": (k // 300) % 2 == 0}
    if 1000 <= k < 1050: inp["steer"] = (1.0, 0.0)    # arrow keys: pan only (no god mode)
    if k == 1060: inp["shake"] = 0.8                  # a "shake" from the terminal
    app.frame(now, 83, inp)
    assert app.world.drive_slot == -1
    if k in shots: cv.im.save("%s/%s.png" % (out, shots[k]))
print("ran %.0f min; light %s occupied %s; populations %s" % (
    minutes, app.world.light, app.world.occupied, list(app.world.pool.counts)))
