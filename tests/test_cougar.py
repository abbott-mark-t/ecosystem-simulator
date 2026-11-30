"""Cougars stalk, pounce, rest and watch a herd (v65): a hungry cougar
creeps up on a deer it spots without the deer noticing; it sprints from
close range; after a kill that fills it, it rests; then, still full, it
keeps the nearest prey in sight from a distance; prey near a resting
cougar get clear of it -- and, after a short panic, leave the area rather
than yo-yoing between it and the grass (v78); a full cougar doesn't settle
by another (v79). usage: test_cougar.py"""
import os, sys, types, random
sys.modules["micropython"] = types.SimpleNamespace(native=lambda f: f, viper=lambda f: f)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "core"))
import species as sp, world as W
problems = []
CG, DEER = sp.IDS["cougar"], sp.IDS["deer"]


def scene(dist, energy):
    random.seed(1)
    w = W.World(720.0, 540.0, 20)
    p = w.pool
    c = w.spawn_at(CG, 300.0, 270.0)
    d = w.spawn_at(DEER, 300.0 + dist, 270.0)
    p.energy[c] = energy
    for i in (c, d):
        p.vx[i] = p.vy[i] = 0.0
    w.reintroduce = lambda *a, **k: None
    return w, p, c, d


def steps(w, n):
    for _ in range(n):
        w.step(1 / 12.0)


# Spotted at 20 (inside its sight of 25, outside the pounce distance of
# 12): it stalks, slowly, and the deer doesn't notice (its threat radius
# is 22, but a stalking cougar is only seen within ~10).
w, p, c, d = scene(20.0, 100.0)
p.state[c] = W.ST_STALK   # as if it had been creeping in already (in a
                          # running world it starts at its sight's edge, 25)
steps(w, 4)
if p.state[c] != W.ST_STALK:
    problems.append("hungry cougar 20 away from a deer: state %s, not stalking" % W.STATE_NAMES[p.state[c]])
speed = (p.vx[c] ** 2 + p.vy[c] ** 2) ** 0.5
if speed > sp.MAX_SPEED[CG] * W.STALK_SPEED * 1.05:
    problems.append("stalking cougar moves at %.1f, faster than a creep" % speed)
if p.state[d] in (W.ST_FLEE, W.ST_ALARMED):
    problems.append("deer noticed a stalking cougar 20 away")
# Close enough: it pounces (sprints) and, being hungry, eats.
for _ in range(12 * 15):
    steps(w, 1)
    if not p.alive[d]:
        break
if p.alive[d]:
    problems.append("cougar never caught the deer")
elif p.kills[c] != 1:
    problems.append("deer died but not to the cougar")
# Full after the kill: it rests.
if p.energy[c] >= sp.SATIATED[CG]:
    steps(w, 6)
    if p.state[c] != W.ST_REST:
        problems.append("full cougar after a kill: state %s, not resting" % W.STATE_NAMES[p.state[c]])
else:
    problems.append("one kill didn't fill a cougar from 100 (eat_gain too small?)")
# Full, rest over, a deer 80 away: it closes in to watch, but no nearer
# than SHADOW_NEAR.
w, p, c, d = scene(80.0, 190.0)
steps(w, 12 * 12)
dist = abs(p.x[d] - p.x[c]) + 0.0
if p.state[c] != W.ST_SHADOW:
    problems.append("full cougar with a deer in range: state %s, not watching" % W.STATE_NAMES[p.state[c]])
import math
gap = math.hypot(p.x[d] - p.x[c], p.y[d] - p.y[c])
near, far = W.SHADOW_NEAR * sp.PERCEPTION_RADIUS[CG], W.SHADOW_FAR * sp.PERCEPTION_RADIUS[CG]
if not (near * 0.8 <= gap <= far * 1.2):
    problems.append("watching cougar keeps %.0f from the deer (want %.0f-%.0f)" % (gap, near, far))
# A cougar resting by its kill on a meadow, a hungry bison 10 away on rich
# grass: the bison gets clear and stays clear, rather than dashing back
# and forth between the cougar and the grass (v67).
w, p, c, d = scene(10.0, 190.0)
f = w.food
for k in range(len(f.amount)):
    f.amount[k] = 0.0          # bare everywhere...
gx0, gy0 = int(p.x[c] // f.cell_size), int(p.y[c] // f.cell_size)
f.amount[gy0 * f.cols + gx0] = 1.0       # ...but the square of the kill
p.species[d] = sp.IDS["bison"]
w.pool.counts[DEER] -= 1
w.pool.counts[sp.IDS["bison"]] += 1
p.energy[d] = sp.ENERGY[sp.IDS["bison"]]["max"] * 0.3     # hungry
p.rest_until[c] = w.now_ms + 60000
p.state[c] = W.ST_REST
close = 0.0
for k in range(12 * 15):
    steps(w, 1)
    gap = math.hypot(p.x[d] - p.x[c], p.y[d] - p.y[c])
    if k > 12 * 3 and gap < 20:
        close += 1 / 12.0
if p.state[c] != W.ST_REST:
    problems.append("resting test: the cougar stopped resting (%s)" % W.STATE_NAMES[p.state[c]])
if close > 3.0:
    problems.append("hungry bison spent %.1f s within 20 of a resting cougar after the first 3 s" % close)
# Panic, then leave (PANIC_MS): a bison kept beside a resting cougar on a
# rich meadow for 3 s, then let go, leaves the area -- runs to FLEE_LEAVE
# times its threat_radius from it and stays out -- rather than stopping
# just out of sight, where it can still see the meadow, and coming back
# (v77: a herd yo-yoed round a resting cougar for its whole rest).
w, p, c, d = scene(10.0, 190.0)
f = w.food
for k in range(len(f.amount)):
    f.amount[k] = 0.0
for gy in range(gy0 - 2, gy0 + 3):
    for gx in range(gx0 - 2, gx0 + 3):
        f.amount[gy * f.cols + gx] = 1.0
BI = sp.IDS["bison"]
p.species[d] = BI
w.pool.counts[DEER] -= 1
w.pool.counts[BI] += 1
p.energy[d] = sp.ENERGY[BI]["max"] * 0.5
p.rest_until[c] = w.now_ms + 60000
p.state[c] = W.ST_REST
x0, y0 = p.x[d], p.y[d]
for k in range(12 * 3):             # held there: it keeps seeing the cougar
    p.x[d], p.y[d], p.vx[d], p.vy[d] = x0, y0, 0.0, 0.0
    steps(w, 1)
leave = sp.THREAT_RADIUS[BI] * W.FLEE_LEAVE
nearest = 1e9
for k in range(12 * 15):
    steps(w, 1)
    gap = math.hypot(p.x[d] - p.x[c], p.y[d] - p.y[c])
    if k > 12 * 6:
        nearest = min(nearest, gap)
print("bison let go after a 3 s panic by a resting cougar: nearest %.0f from 6 to 15 s (leave at %.0f)" % (nearest, leave))
if nearest < leave * 0.9:
    problems.append("panicked bison came back to %.0f of a resting cougar (should leave to %.0f)" % (nearest, leave))
# Two full cougars by one deer herd: they don't both settle to watch it
# side by side -- the second gives way and roams off (v79).
random.seed(3)
w = W.World(720.0, 540.0, 30)
p = w.pool
w.reintroduce = lambda *a, **k: None
c1 = w.spawn_at(CG, 300.0, 270.0)
c2 = w.spawn_at(CG, 310.0, 280.0)
for k in range(5):
    dd = w.spawn_at(DEER, 320.0 + 3 * k, 270.0)
    p.vx[dd] = p.vy[dd] = 0.0
for c_ in (c1, c2):
    p.energy[c_] = 190.0
    p.vx[c_] = p.vy[c_] = 0.0
steps(w, 12 * 15)
gap = math.hypot(p.x[c1] - p.x[c2], p.y[c1] - p.y[c2])
print("two full cougars by one herd: %.0f apart after 15 s" % gap)
if gap < sp.PERCEPTION_RADIUS[CG]:
    problems.append("two full cougars still %.0f apart after 15 s (settled together)" % gap)
for q in problems:
    print("FAIL", q)
print("cougar: %s" % ("OK" if not problems else "%d problem(s)" % len(problems)))
sys.exit(1 if problems else 0)
