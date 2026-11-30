"""Lone wolves seek each other (v69): two wolves 120 apart -- out of sight
of each other -- in an empty world end up together within 40 s; with
pack seeking off (the badge's setting) they don't. usage: test_wolf_packs.py"""
import os, sys, types, random, math
sys.modules["micropython"] = types.SimpleNamespace(native=lambda f: f, viper=lambda f: f)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "core"))
import species as sp, world as W
WO = sp.IDS["wolf"]


def gap_after(weight, secs=40):
    W.PACK_SEEK_WEIGHT = weight
    random.seed(2)
    w = W.World(720.0, 540.0, 10)
    p = w.pool
    a = w.spawn_at(WO, 300.0, 270.0)
    b = w.spawn_at(WO, 420.0, 270.0)
    for i in (a, b):
        p.energy[i] = 150.0          # hungry enough not to roam, nothing to eat
        p.vx[i] = p.vy[i] = 0.0
    w._reintroduce = lambda *k, **kw: None
    best = 1e9
    for _ in range(int(secs * 12)):
        w.step(1 / 12.0)
        if p.alive[a] and p.alive[b]:
            best = min(best, math.hypot(p.x[a] - p.x[b], p.y[a] - p.y[b]))
    return best


problems = []
on, off = gap_after(1.2), gap_after(0.0)
print("closest the two wolves came in 40 s: pack seeking on %.0f, off %.0f (sight 25)" % (on, off))
if on > sp.PERCEPTION_RADIUS[WO]:
    problems.append("lone wolves didn't find each other")
if off <= on:
    problems.append("pack seeking made no difference")
for q in problems:
    print("FAIL", q)
print("wolf packs: %s" % ("OK" if not problems else "%d problem(s)" % len(problems)))
sys.exit(1 if problems else 0)
