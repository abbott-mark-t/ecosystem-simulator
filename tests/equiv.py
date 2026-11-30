"""Run an app build through a fixed, scripted session and fingerprint every
frame (pixels + world state). usage: equiv.py APP_DIR OUT.txt [SEED]
Two builds that behave identically produce identical files."""
import sys, builtins, hashlib, math, random
sys.path.insert(0, "."); import mock; mock.install()
app, out = sys.argv[1], sys.argv[2]
seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
mock.CHIP_RNG.seed(12345)
upd, g = mock.load_app(app, seed)
B = lambda n: getattr(builtins, "BUTTON_" + n)
script_rng = random.Random(777)          # the input script's own randomness
lines = []
def world_obj():
    return g["world"] if "world" in g else g["app"].world
def fingerprint(k):
    w = world_obj(); p = w.pool
    h = hashlib.sha1(builtins.screen.im.tobytes())
    st = hashlib.sha1(repr([(p.alive[i], p.species[i], round(p.x[i], 3), round(p.y[i], 3)) for i in range(p.capacity)]).encode())
    lines.append("%d %s %s" % (k, h.hexdigest()[:16], st.hexdigest()[:16]))
# scripted session: buttons, pad taps, D-pad (analog), tilt, shake, follow at each zoom
plan = []
def add(n, held=(), touch=None, imu=(0, 0, 16384, 0, 0, 0)):
    plan.extend([(held, touch or {}, imu)] * n)
def press(name): add(2, held={B(name)}); add(1)
def tap(name): add(3, touch={B(name): True}); add(1)
add(120)
press("RIGHT"); press("RIGHT"); press("UP"); add(40)
add(40, touch={B("RIGHT"): 0.6})                      # pan, analog
press("SELECT"); add(80)                              # species follow at x1
press("UP"); add(60)                                  # x2 species follow
add(30, touch={B("LEFT"): 1.0}); add(60)              # manual override, then glide back
press("UP"); add(40)                                  # x4 individual
add(40, touch={B("UP"): 0.5, B("RIGHT"): 0.5})        # god mode, diagonal
tap("BACK"); add(30); tap("BACK"); add(30)            # next member x2
tap("SELECT"); add(30); press("LEFT"); add(30)        # overlays off, back on via LEFT
tap("HOME"); add(30)                                  # debug on
tilt = (int(16384 * math.sin(0.5)), 0, int(16384 * math.cos(0.5)), 0, 0, 0)
add(90, imu=tilt)                                     # wind
for k in range(10):                                   # shake
    add(1, imu=(int(16384 * 1.3 * (1 if k % 2 else -1)), 0, 16384, 0, 0, 0))
add(60)
press("DOWN"); press("DOWN"); add(60); press("DOWN"); add(60)
press("SELECT"); add(40); tap("HOME"); add(20)
add(12 * 60 * 3)                                      # 3 minutes unattended
for k, (held, touch, imu) in enumerate(plan):
    mock.frame(upd, held=held, touch=touch, imu=imu)
    fingerprint(k)
open(out, "w").write("\n".join(lines) + "\n")
print("%s: %d frames fingerprinted" % (app, len(lines)))
