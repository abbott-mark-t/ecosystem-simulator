"""Catches and deaths as seen on screen (v80): a fast hunter catches its
prey where their paths meet -- it doesn't pass over it first (it checked
only when it re-planned, every THINK_GROUPS steps: a hawk covers ~7 units
between, its eat radius is 4) -- and a creature that starves is recorded
for the renderer's fade. usage: test_catch.py"""
import os, sys, types, random, math
sys.modules["micropython"] = types.SimpleNamespace(native=lambda f: f, viper=lambda f: f)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "core"))
import species as sp, world as W
problems = []
HAWK, VOLE = sp.IDS["hawk"], sp.IDS["vole"]
touch = sp.RADIUS[HAWK] + sp.RADIUS[VOLE]
late = caught = 0
for seed in range(1, 21):
    random.seed(seed)
    w = W.World(720.0, 540.0, 10)
    w.reintroduce = lambda *a, **k: None
    p = w.pool
    v = w.spawn_at(VOLE, 300.0, 270.0)
    h = w.spawn_at(HAWK, 300.0 - 18.0 - seed * 0.37, 270.0 + (seed % 5 - 2) * 0.7)
    p.energy[h] = 40.0          # hungry
    p.vx[h], p.vy[h] = sp.MAX_SPEED[HAWK], 0.0
    for k in range(12 * 3):
        p.x[v], p.y[v], p.vx[v], p.vy[v] = 300.0, 270.0, 0.0, 0.0   # held still
        hx, hy = p.x[h], p.y[h]
        w.step(1 / 12.0)
        if not p.alive[v]:
            caught += 1
            break
        # Did the hawk's body pass over the vole's this step (and miss)?
        # (relative to the vole, which moves a little within the step)
        x0, y0 = hx - 300.0, hy - 270.0
        dx, dy = (p.x[h] - p.x[v]) - x0, (p.y[h] - p.y[v]) - y0
        L = dx * dx + dy * dy
        t = 0.0 if L < 1e-9 else max(0.0, min(1.0, -(x0 * dx + y0 * dy) / L))
        if math.hypot(x0 + dx * t, y0 + dy * t) <= touch * 0.95:
            late += 1
            break
print("hawk at full speed on a vole (20 runs): caught %d; ran over it without catching it %d" % (caught, late))
if late:
    problems.append("%d time(s) the hawk ran over the vole and caught it only later" % late)
if caught < 18:
    problems.append("the hawk caught the vole only %d times in 20" % caught)
# Starvation is recorded for the fade.
random.seed(1)
w = W.World(720.0, 540.0, 10)
w.reintroduce = lambda *a, **k: None
s = w.spawn_at(sp.IDS["sheep"], 200.0, 200.0)
w.pool.energy[s] = 0.01
for k in range(12):
    w.step(1 / 12.0)
if w.pool.alive[s] or not w.starved or w.starved[-1][2] != sp.IDS["sheep"]:
    problems.append("a starved sheep wasn't recorded for the fade (%r)" % (w.starved,))
for k in range(12 * 4):
    w.step(1 / 12.0)
if w.starved:
    problems.append("starvation records kept past STARVED_KEEP_MS")
for q in problems:
    print("FAIL", q)
print("catch: %s" % ("OK" if not problems else "%d problem(s)" % len(problems)))
sys.exit(1 if problems else 0)
