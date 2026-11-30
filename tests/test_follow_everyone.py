"""Follow at the first level in follows everyone (v62): it keeps following
when the focus species dies out (no wait), puts more creatures on screen
than a still camera, and zooming in / out switches between everyone and
the focus species. usage: test_follow_everyone.py"""
import os, sys, types, random
sys.modules["micropython"] = types.SimpleNamespace(native=lambda f: f, viper=lambda f: f)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "core"))
import species as sp, world as W, camera as C
scale = 1488 * 840 / 388800.0
sp.scale_populations(scale)
problems = []


def on_screen(w, cam):
    x0, y0, x1, y1 = cam.view_bounds()
    p = w.pool
    return sum(1 for i in range(p.capacity) if p.alive[i] and x0 <= p.x[i] <= x1 and y0 <= p.y[i] <= y1)


def run(w, cam, secs):
    acc = 0.0
    for _ in range(int(secs * 30)):
        acc += 1 / 30.0
        while acc >= 1 / 12.0:
            w.step(1 / 12.0)
            acc -= 1 / 12.0
        cam.update(w, 1 / 30.0, 0.0)


totals = {"still": 0.0, "everyone": 0.0}
for seed, label, follow in [(sd, lb, fl) for sd in (5, 6, 7) for lb, fl in (("still", False), ("everyone", True))]:
    random.seed(seed)
    w = W.World(1488.0, 840.0, int(140 * scale) + 10)
    w.populate()
    cam = C.Camera(1488.0, 840.0, 1360, 768, zoom_levels=(2, 4, 6), relative=True)
    cam._set_zoom(1)
    if follow:
        cam.toggle_follow(w)
        assert cam.everyone_mode(), "x2 should follow everyone"
    run(w, cam, 120)
    n = 0
    for _ in range(40):
        run(w, cam, 10)
        n += on_screen(w, cam)
    totals[label] += n / 40.0 / 3
    if follow and seed == 7:
        # The focus species dying out changes nothing here.
        p = w.pool
        sid = cam.follow_species
        for i in range(p.capacity):
            if p.alive[i] and p.species[i] == sid:
                p.kill(i, 0)
        run(w, cam, 2)
        if cam.waiting() or not cam.everyone_mode():
            problems.append("focus species died out: everyone follow stopped or started waiting")
        # No focus species at x2 (or in the All view): LEFT / RIGHT do nothing.
        before = cam.follow_species
        if cam.step_species(w, 1) or cam.follow_species != before:
            problems.append("x2: LEFT / RIGHT changed the focus species")
        cam._set_zoom(0)
        if cam.step_species(w, 1) or cam.follow_species != before or cam.focus_matters():
            problems.append("All view: LEFT / RIGHT changed the focus species")
        cam._set_zoom(1)
        # In to x4: the focus species (or a wait for the next one); out again: everyone.
        cam.zoom_in(w)
        if not cam.step_species(w, 1):
            problems.append("x4: LEFT / RIGHT did nothing")
        if cam.everyone_mode():
            problems.append("x4 still follows everyone")
        cam.zoom_out(w)
        run(w, cam, 1)
        if not cam.everyone_mode():
            problems.append("back at x2 it doesn't follow everyone")
print("creatures on screen at x2, average of 3 seeds: still %.0f, following everyone %.0f" % (totals["still"], totals["everyone"]))
if totals["everyone"] < totals["still"] * 1.1:
    problems.append("following everyone doesn't show clearly more creatures")
# Fewer than three zoomed levels: the first one follows a species, as before.
cam = C.Camera(1488.0, 840.0, 1360, 768, zoom_levels=(2, 6), relative=True)
cam._set_zoom(1)
if cam.everyone_level():
    problems.append("with two zoomed levels, x2 shouldn't be the everyone level")
for p in problems:
    print("FAIL", p)
print("follow everyone: %s" % ("OK" if not problems else "%d problem(s)" % len(problems)))
sys.exit(1 if problems else 0)
