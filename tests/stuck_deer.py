"""Diagnostic: long stretches with the whole deer population at 1-6 animals (Pi world, 12 seeds x 45 min): how spread out, how fed, births and starvations, food nearby. usage: stuck_deer.py"""
import os, sys, types, random, math
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ecosystem_goals as EG
LOW, MIN_SECS = 6, 300

def run(seed):
    sys.modules["micropython"] = types.SimpleNamespace(native=lambda f: f, viper=lambda f: f)
    sys.path.insert(0, EG.CORE)
    sp = EG.load_species({})
    import world as W
    ww, wh = EG.WORLDS["pi"]; scale = ww * wh / EG.BADGE_AREA
    sp.scale_populations(scale)
    random.seed(seed)
    w = W.World(ww, wh, int(140 * scale) + 10); w.populate(); pool = w.pool
    D = sp.IDS["deer"]; preds = set(sp.REVERSE_DIET_IDS[D])
    births = [0]; starved = [0]
    o_rep = W.World._reproduce
    def rep(self, parent, sid, econf, now, _o=o_rep):
        b = pool.counts[sid]; _o(self, parent, sid, econf, now)
        if sid == D and pool.counts[sid] > b: births[0] += 1
    W.World._reproduce = rep
    o_kill = W.CreaturePool.kill
    def kill(self, i, cause=0, _o=o_kill):
        if self.species[i] == D and cause == W.DIED_STARVED: starved[0] += 1
        return _o(self, i, cause)
    W.CreaturePool.kill = kill
    out = []; cur = None
    for k in range(45 * 60 * 12):
        w.step(1 / 12.0)
        if k % 12: continue
        n = pool.counts[D]
        if 0 < n <= LOW:
            if cur is None:
                cur = {"t0": w.now_ms, "b0": births[0], "s0": starved[0], "spread": [], "energy": [], "pred": 0, "samples": 0, "food": []}
            xs = [(pool.x[i], pool.y[i], pool.energy[i]) for i in range(pool.capacity) if pool.alive[i] and pool.species[i] == D]
            cur["spread"].append(max(math.hypot(a[0] - b[0], a[1] - b[1]) for a in xs for b in xs))
            cur["energy"].append(sum(e for _, _, e in xs) / len(xs) / sp.ENERGY[D]["max"])
            cur["pred"] += any(pool.counts[p] for p in preds); cur["samples"] += 1
            f = w.food; cx = sum(x for x, _, _ in xs) / len(xs); cy = sum(y for _, y, _ in xs) / len(xs)
            near = [f.amount[gy * f.cols + gx] for gy in range(f.rows) for gx in range(f.cols)
                    if math.hypot((gx + .5) * f.cell_size - cx, (gy + .5) * f.cell_size - cy) < 100]
            cur["food"].append(sum(near) / max(1, len(near)))
        elif cur is not None:
            cur["t1"] = w.now_ms; cur["end"] = "died out" if n == 0 else "recovered"
            out.append(cur); cur = None
    if cur is not None:
        cur["t1"] = w.now_ms; cur["end"] = "still stuck at end"; out.append(cur)
    res = []
    for c in out:
        secs = (c["t1"] - c["t0"]) / 1000.0
        if secs >= MIN_SECS:
            res.append((seed, secs, c["end"], sorted(c["spread"])[len(c["spread"]) // 2],
                        sum(c["energy"]) / len(c["energy"]), c["pred"] / float(c["samples"]),
                        births[0] - c["b0"], starved[0] - c["s0"], sum(c["food"]) / len(c["food"])))
    return res

if __name__ == "__main__":
    with Pool(4, maxtasksperchild=1) as p:
        allr = sum(p.map(run, range(1, 13)), [])
    print("deer stretches of %d+ min at 1-%d animals, 12 seeds x 45 min: %d" % (MIN_SECS // 60, LOW, len(allr)))
    for r in allr:
        print("seed %2d: %4.1f min, %-18s spread %3.0f units, energy %.0f%%, predators around %3.0f%% of it, born %d, starved %d, food nearby %.2f" % (
            r[0], r[1] / 60, r[2], r[3], 100 * r[4], 100 * r[5], r[6], r[7], r[8]))
