"""Deer seek fresh pasture (v70): a deer on thin grass, with reserves for
a trip, sets off for a rich meadow it can't see (~250 away) and gets
there; a sheep in the same spot stays and grazes. usage: test_deer_pasture.py"""
import os, sys, types, random, math
sys.modules["micropython"] = types.SimpleNamespace(native=lambda f: f, viper=lambda f: f)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "core"))
import species as sp, world as W


def trip(name):
    random.seed(3)
    w = W.World(720.0, 540.0, 10)
    f, p = w.food, w.pool
    for k in range(len(f.amount)):
        f.amount[k] = 0.0
        f.cap[k] = 0.0
    # A rich meadow ~250 to the east (two food blocks over).
    tx, ty = 550.0, 270.0
    for gy in range(int(ty // f.cell_size) - 1, int(ty // f.cell_size) + 2):
        for gx in range(int(tx // f.cell_size) - 1, int(tx // f.cell_size) + 2):
            f.amount[gy * f.cols + gx] = 1.0
            f.cap[gy * f.cols + gx] = 1.0
    # Thin grass round the start: enough to graze, poor (under
    # PASTURE_POOR) -- most grazers make do, deer go looking.
    sx, sy = 300.0, 270.0
    for gy in range(int(sy // f.cell_size) - 2, int(sy // f.cell_size) + 3):
        for gx in range(int(sx // f.cell_size) - 2, int(sx // f.cell_size) + 3):
            f.amount[gy * f.cols + gx] = 0.2
            f.cap[gy * f.cols + gx] = 0.0   # (no regrowth)
    w.step(1 / 12.0)
    i = w.spawn_at(sp.IDS[name], 300.0, 270.0)
    p.energy[i] = sp.ENERGY[sp.IDS[name]]["max"] * 0.75
    p.vx[i] = p.vy[i] = 0.0
    p.cooldown_until[i] = 10 ** 9   # no breeding (it would halve its reserves)
    w._reintroduce = lambda *a, **k: None
    best = 1e9
    for _ in range(12 * 40):
        w.step(1 / 12.0)
        if not p.alive[i]:
            break
        best = min(best, math.hypot(p.x[i] - tx, p.y[i] - ty))
    end = math.hypot(p.x[i] - tx, p.y[i] - ty) if p.alive[i] else 1e9
    return best, end


problems = []
(deer, deer_end), (sheep, _) = trip("deer"), trip("sheep")
print("closest to the far meadow in 40 s: deer %.0f, sheep %.0f (start 250); deer at the end %.0f" % (deer, sheep, deer_end))
if deer > 60:
    problems.append("the deer didn't reach the far meadow")
if deer_end > 60:
    problems.append("the deer left the meadow again (v74 walked back to its old food target)")
if sheep < 150:
    problems.append("the sheep went too -- the trait isn't deer-only")
for q in problems:
    print("FAIL", q)
print("deer pasture: %s" % ("OK" if not problems else "%d problem(s)" % len(problems)))
sys.exit(1 if problems else 0)
