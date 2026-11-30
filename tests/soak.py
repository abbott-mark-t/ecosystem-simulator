"""Soak test: full app loop with fuzzed physical buttons, tilts and shakes,
mostly in follow mode, plus frequent mid-step extinctions of the followed
(or lined-up) species. usage: soak.py SEED MINUTES [APP]"""
import sys, random, math, traceback, collections, builtins
sys.path.insert(0, "."); import mock; mock.install()
seed, minutes = int(sys.argv[1]), float(sys.argv[2])
APP = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != "-" else "/home/user/pp/out/predator_prey"
mock.CHIP["ok"] = not (len(sys.argv) > 4 and sys.argv[4] == "nochip")
upd, g = mock.load_app(APP, seed)
import species as sp, world as W
A = g.get("app") if not isinstance(g.get("app"), type(None)) and hasattr(g.get("app"), "world") else None
cam, w = (A.camera, A.world) if A else (g["camera"], g["world"]); pool = w.pool
debug_pad = (lambda: g["controls"].chip.describe())
rng = random.Random(seed * 7 + 1)
B = {n: getattr(builtins, "BUTTON_" + n) for n in mock.PHYSICAL}
orig_step = type(w).step; wipes = collections.Counter(); modes = collections.Counter()
def step_maybe_wipe(self, dt):
    orig_step(self, dt)
    if rng.random() < 1 / (12 * 15):
        alive = [s for s in sp.MOBILE_IDS if pool.counts[s]]
        if not alive: return
        r = rng.random(); nxt = cam.next_species
        if cam.following and r < 0.6 and pool.counts[cam.follow_species]: victim = cam.follow_species
        elif cam.waiting() and r < 0.8 and nxt >= 0 and pool.counts[nxt]: victim = nxt
        else: victim = rng.choice(alive)
        for i in range(pool.capacity):
            if pool.alive[i] and pool.species[i] == victim: pool.kill(i, W.DIED_EATEN)
        wipes["followed" if cam.following and victim == cam.follow_species else "other"] += 1
type(w).step = step_maybe_wipe
held = set(); touch = {}; left = 0; tilt = (0.0, 0.0); shaking = 0
PADS = [getattr(builtins, "BUTTON_" + n) for n in ("SELECT", "BACK", "HOME", "MENU")]
try:
    for k in range(int(minutes * 720)):
        if left <= 0:
            r = rng.random()
            if held or touch: held = set(); touch = {}; left = rng.choice([1, 2, 4])
            elif not cam.following and r < 0.5: held = {B["SELECT"]}; left = 2
            elif r < 0.30: held = {B[rng.choice(["UP", "DOWN"])]}; left = 2
            elif r < 0.45: held = {B[rng.choice(["LEFT", "RIGHT"])]}; left = 2
            elif r < 0.50: held = {B["SELECT"]}; left = 2
            elif r < 0.65: touch = {rng.choice(PADS): True}; left = rng.choice([2, 3, 12])   # tap or long touch
            elif r < 0.90:                                                                     # D-pad touch, any strength
                d = rng.sample([B["UP"], B["DOWN"], B["LEFT"], B["RIGHT"]], rng.choice([1, 1, 2]))
                touch = {a: rng.choice([True, rng.uniform(0.05, 1.0), rng.randint(2, 90)]) for a in d}
                left = rng.choice([3, 12, 36, 96])
            else: left = rng.choice([6, 12, 24])
        left -= 1
        if rng.random() < 0.01: tilt = (rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6))
        if rng.random() < 0.002: shaking = 8
        if shaking: shaking -= 1; a = (rng.uniform(-2, 2), rng.uniform(-2, 2), rng.uniform(-1, 3))
        else: a = (math.sin(tilt[0]), math.sin(tilt[1]), math.cos(tilt[0]) * math.cos(tilt[1]))
        mock.frame(upd, held=held, touch=touch, imu=tuple(int(v * 16384) for v in a) + (0, 0, 0), dt_ms=rng.choice([66, 83, 83, 100, 250]))
        modes["driven" if w.drive_slot >= 0 else "species" if cam.species_mode() else "individual" if cam.follow_id >= 0 else "waiting" if cam.waiting() else "off"] += 1
    print("seed %d (%s): %d min, no crash. states: %s; extinctions: %s; pad: %s" % (seed, "chip" if mock.CHIP["ok"] else "no chip", minutes, dict(modes), dict(wipes), debug_pad()))
except Exception:
    tb = traceback.extract_tb(sys.exc_info()[2])[-1]
    print("seed %d: CRASH after %.1f min: %r at %s:%d  %s" % (seed, k / 720, sys.exc_info()[1], tb.filename.split('/')[-1], tb.lineno, tb.line))
