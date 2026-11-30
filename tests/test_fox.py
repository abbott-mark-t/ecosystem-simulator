"""Foxes chase straight at their prey (v68): in a 6-minute Pi run, a
chasing fox heads away from its prey under a quarter of the time (v67:
32% -- it circled, like a hawk still does). usage: test_fox.py"""
import os, sys, types, random, math
sys.modules["micropython"] = types.SimpleNamespace(native=lambda f: f, viper=lambda f: f)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ecosystem_goals as EG
EG.PLATFORM_KIND = "pi"; EG.CORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "core"); EG.use_platform("pi")
look = {}
for a in []:
    k, v = a.split("="); n, key = k.split(".", 1); look[(n, key)] = float(v)
sys.path.insert(0, EG.CORE); sp = EG.load_species({}, look); import world as W
scale = 1488 * 840 / 388800.0; sp.scale_populations(scale)
from collections import defaultdict
st = {n: defaultdict(float) for n in ("fox", "hawk")}
for seed in (1,):
    random.seed(seed)
    w = W.World(1488.0, 840.0, int(140 * scale) + 10); w.populate(); p = w.pool
    chase = {}
    for k in range(12 * 60 * 6):
        kb = {i: p.kills[i] for i in range(p.capacity) if p.alive[i]}
        w.step(1 / 12.0)
        for i in range(p.capacity):
            if not p.alive[i]: continue
            n = sp.NAMES[p.species[i]]
            if n not in st: continue
            s = st[n]; s["life"] += 1 / 12.0
            key = (i, p.serial[i])
            if p.kills[i] > kb.get(i, p.kills[i]): s["kills"] += 1
            if p.state[i] == W.ST_CHASE:
                # nearest diet member = its target (as the hunt code picks)
                best = 1e18; t = -1
                for j in range(p.capacity):
                    if p.alive[j] and p.species[j] in sp.DIET_IDS[p.species[i]]:
                        d2 = (p.x[j] - p.x[i]) ** 2 + (p.y[j] - p.y[i]) ** 2
                        if d2 < best: best, t = d2, j
                if t >= 0:
                    dx, dy = p.x[t] - p.x[i], p.y[t] - p.y[i]
                    v = math.hypot(p.vx[i], p.vy[i]); d = math.sqrt(best) or 1
                    if v > 1:
                        c = (p.vx[i] * dx + p.vy[i] * dy) / (v * d)
                        s["chase_t"] += 1 / 12.0
                        if c < 0.5: s["off_t"] += 1 / 12.0     # heading > 60 deg off
                        if c < 0.0: s["away_t"] += 1 / 12.0    # heading away
                chase[key] = chase.get(key, 0) + 1 / 12.0
            elif key in chase:
                s["chases"] += 1; s["chase_len"] += chase.pop(key)
s = st["fox"]
away = s["away_t"] / max(1e-9, s["chase_t"])
print("fox chases: heading away from the prey %.0f%% of %.0f s of chasing (v67: 32%%)" % (100 * away, s["chase_t"]))
ok = s["chase_t"] > 20 and away < 0.26
print("fox: %s" % ("OK" if ok else "FAIL"))
sys.exit(0 if ok else 1)
