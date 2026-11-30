"""Camera steadiness while following a species (Pi world): acceleration, jerk, turning, how often the species is out of view, and how often the camera moves away from its aim (swinging). usage: camera_motion.py CORE_DIR LABEL LEVEL [GLIDE] -- GLIDE as in camera.SPECIES_GLIDE, comma-separated. v58 level 1: sheep accel p99 0.056, turn p95 22 deg/s; wolves out of view 15%."""
import sys, types, random, math
sys.modules["micropython"] = types.SimpleNamespace(native=lambda f: f, viper=lambda f: f)
sys.path.insert(0, sys.argv[1])
import species as sp, world as W, camera as C
label, level = sys.argv[2], int(sys.argv[3])
if len(sys.argv) > 4: C.SPECIES_GLIDE = {level: tuple(float(v) for v in sys.argv[4].split(","))}
scale = 1488 * 840 / 388800.0; sp.scale_populations(scale)
def pct(v, q): v = sorted(v); return v[min(len(v) - 1, int(q * len(v)))]
for name in ("sheep", "vole", "wolf"):
    acc, jerk, turn, spd, lost, dist = [], [], [], [], 0, []
    away = [0, 0]
    frames = 0
    for seed in (1, 2, 3):
        random.seed(seed)
        w = W.World(1488.0, 840.0, int(140 * scale) + 10); w.populate()
        cam = C.Camera(1488.0, 840.0, 1360, 768)
        cam.follow_species = sp.IDS[name]
        cam._set_zoom(level); cam.toggle_follow(w)
        sw = cam.screen_width / cam.zoom   # world units per screen width
        acc_t = 0.0; prev = None; pv = None; pa = None
        dt = 1 / 30.0
        for f in range(30 * 60 * 6):
            acc_t += dt
            while acc_t >= 1 / 12.0:
                w.step(1 / 12.0); acc_t -= 1 / 12.0
            cam.update(w, dt, 0.0)
            if cam.follow_species != sp.IDS[name] or w.pool.counts[sp.IDS[name]] == 0:
                cam.follow_species = sp.IDS[name]; prev = pv = pa = None
                if w.pool.counts[sp.IDS[name]] == 0: continue
                cam._follow_species(sp.IDS[name])
            p = (cam.pan_x / sw, cam.pan_y / sw)
            if prev is not None:
                v = ((p[0] - prev[0]) / dt, (p[1] - prev[1]) / dt)
                spd.append(math.hypot(*v))
                if pv is not None:
                    a = ((v[0] - pv[0]) / dt, (v[1] - pv[1]) / dt)
                    acc.append(math.hypot(*a))
                    if pa is not None: jerk.append(math.hypot(a[0] - pa[0], a[1] - pa[1]) / dt)
                    pa = a
                    s0, s1 = math.hypot(*pv), math.hypot(*v)
                    if s0 > 0.03 and s1 > 0.03:
                        d = math.atan2(v[1], v[0]) - math.atan2(pv[1], pv[0])
                        d = (d + math.pi) % (2 * math.pi) - math.pi
                        turn.append(abs(math.degrees(d)) / dt)
                pv = v
                if math.hypot(*v) > 0.03:
                    tx, ty = cam._aim_x / sw - p[0], cam._aim_y / sw - p[1]
                    away[1] += 1
                    if v[0] * tx + v[1] * ty < 0: away[0] += 1
            prev = p
            if f % 15 == 0 and f > 30 * 30:
                frames += 1
                pool = w.pool; sid = sp.IDS[name]
                hw, hh = cam.screen_width / 2.0 / cam.zoom, cam.screen_height / 2.0 / cam.zoom
                best = 9.0; seen = False
                for i in range(pool.capacity):
                    if pool.alive[i] and pool.species[i] == sid:
                        dx, dy = pool.x[i] - cam.pan_x, pool.y[i] - cam.pan_y
                        if abs(dx) < hw and abs(dy) < hh: seen = True
                        best = min(best, math.hypot(dx, dy) / sw)
                lost += not seen; dist.append(best)
    print("%-6s %-6s accel p50 %.3f p99 %.3f | jerk p99 %.2f | turn (moving) p95 %4.0f deg/s | speed p99 %.2f | none on screen %3.0f%%, nearest member median %.2f screen widths | moving away from its aim %.0f%%" % (
        label, name, pct(acc, .5), pct(acc, .99), pct(jerk, .99), pct(turn, .95), pct(spd, .99), 100.0 * lost / frames, pct(dist, .5), 100.0 * away[0] / max(1, away[1])), flush=True)
