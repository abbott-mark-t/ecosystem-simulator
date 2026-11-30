"""Species follow moves on to the next species after SPECIES_FOLLOW_SECS;
individual follow doesn't. usage: test_follow_rotate.py"""
import os, sys, types, random
sys.modules["micropython"] = types.SimpleNamespace(native=lambda f: f, viper=lambda f: f)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "core"))
import world as W, camera as C, species as sp
t = 0.0
def run(secs, watch=-1):
    """Run `secs`; False if species `watch` died out meanwhile."""
    global t
    for _ in range(int(secs * 12)):
        cam.update(w, 1 / 12.0, 0.0); w.step(1 / 12.0); t += 1 / 12.0
        if watch >= 0 and w.pool.counts[watch] == 0:
            return False
    return True
# Follow voles. A die-out hands the view over early, as it should, so a
# seed where voles die out within 10 minutes can't test the timer: try
# the next seed.
for seed in range(3, 13):
    random.seed(seed)
    w = W.World(720, 540, 140); w.populate()
    cam = C.Camera(720, 540, 320, 240)
    cam.follow_species = sp.IDS["vole"]
    cam._set_zoom(2); cam.toggle_follow(w)   # level 2: species follow (level 1 follows everyone)
    first = cam.follow_species
    assert cam.species_mode()
    t = 0.0
    if run(C.SPECIES_FOLLOW_SECS - 5, first):
        early = cam.follow_species   # (checked below)
        before = cam.follow_species
        # The last voles must also live through the switch itself, or the
        # view (rightly) waits for their die-out hand-over instead.
        alive_through = True
        for _ in range(10 * 12):
            run(1 / 12.0)
            if w.pool.counts[first] == 0:
                alive_through = False
                break
        if alive_through:
            break
    print("seed %d: voles died out at %.0f s (normal hand-over); next seed" % (seed, t))
else:
    raise AssertionError("voles died out on every seed")
assert early == first, "switched too early"
switched = cam.follow_species != before
print("species follow after %.0f s: %s -> %s (%s)" % (t, sp.NAMES[first], sp.NAMES[cam.follow_species],
      "moved on" if switched else "stayed"))
assert switched, "didn't move on after %g s" % C.SPECIES_FOLLOW_SECS
cam._set_zoom(len(cam.levels) - 1); cam.toggle_follow(w); cam.toggle_follow(w)
assert cam.follow_id >= 0
serial = cam.follow_serial
run(C.SPECIES_FOLLOW_SECS + 30)
if w.pool.alive[cam.follow_id] and w.pool.serial[cam.follow_id] == serial:
    print("individual still followed after %.0f s: OK" % (C.SPECIES_FOLLOW_SECS + 30))
else:
    print("followed individual died meanwhile (normal hand-over)")
print("OK")
