def run(job):
    seed, bal, wset, look = job
    sys.modules["micropython"] = types.SimpleNamespace(native=lambda f: f, viper=lambda f: f)
    sys.path.insert(0, EG.CORE)
    sp = EG.load_species(bal, look)
    import world as W
    for k, v in wset.items():
        setattr(W, k, v)
    ww, wh = EG.WORLDS["pi"]; scale = ww * wh / EG.BADGE_AREA
    sp.scale_populations(scale)
    random.seed(seed)
    w = W.World(ww, wh, int(140 * scale) + 10)
    pool = w.pool
    births = {}
    orig = W.World._reproduce
    def rep(self, parent, sid, econf, now, _o=orig):
        before = pool.counts[sid]
        _o(self, parent, sid, econf, now)
        if pool.counts[sid] > before:
            births[sid] = births.get(sid, 0) + 1
    W.World._reproduce = rep
    last_cause = {}
    ok = W.CreaturePool.kill
    def kill(self, i, cause=0, _o=ok):
        last_cause[self.species[i]] = cause
        return _o(self, i, cause)
    W.CreaturePool.kill = kill
    w.populate()
    hunters = [sp.IDS[n] for n in ("fox", "hawk", "wolf", "cougar")]
    def prey_level(h):
        have = sum(pool.counts[p] for p in sp.DIET_IDS[h])
        typ = sum(sp.START_POPULATION[p] for p in sp.DIET_IDS[h])
        return have / float(typ)
    ep = {}; done = []; seen = None
    for k in range(int(45 * 60 * 12)):
        w.step(1 / 12.0)
        if w.last_return is not seen:
            seen = w.last_return
            h = seen[0]
            if h in hunters:
                ep[h] = {"start": w.now_ms, "prey0": prey_level(h), "peak": pool.counts[h], "births0": births.get(h, 0)}
        for h in list(ep):
            e = ep[h]
            e["peak"] = max(e["peak"], pool.counts[h])
            if pool.counts[h] == 0:
                pass
            if pool.counts[h] == 0:
                done.append({"sp": sp.NAMES[h], "secs": (w.now_ms - e["start"]) / 1000.0, "peak": e["peak"],
                             "births": births.get(h, 0) - e["births0"], "prey0": e["prey0"],
                             "prey1": prey_level(h), "eaten": last_cause.get(h) == W.DIED_EATEN})
                del ep[h]
    return done

if __name__ == "__main__":
    with Pool(4, maxtasksperchild=1) as p:
        bal, wset = EG.parse_sets([a for a in sys.argv[1:] if not a.startswith("look:")])
        look = EG.parse_look([a[5:] for a in sys.argv[1:] if a.startswith("look:")])
        eps = sum(p.map(run, [(s, bal, wset, look) for s in range(1, 9)]), [])
    for name in ("fox", "hawk", "wolf", "cougar"):
        es = [e for e in eps if e["sp"] == name]
        if not es: print(name, "no finished comebacks"); continue
        n = len(es); med = lambda xs: sorted(xs)[len(xs) // 2]
        bred = [e for e in es if e["births"] > 0]
        print("%-6s comebacks %3d | lasted median %4.0fs | peak median %d, max %d | bred in %3.0f%% (median %d births) | "
              "last one eaten by bear %3.0f%% | prey at return %.1fx typical, at die-out %.1fx" % (
              name, n, med([e["secs"] for e in es]), med([e["peak"] for e in es]), max(e["peak"] for e in es),
              100.0 * len(bred) / n, med([e["births"] for e in es]), 100.0 * sum(e["eaten"] for e in es) / n,
              med([e["prey0"] for e in es]), med([e["prey1"] for e in es])))
        # classify
        scarce = sum(1 for e in es if e["prey0"] < 1.0)
        depleted = sum(1 for e in es if e["prey0"] >= 1.0 and e["prey1"] < 0.6 * e["prey0"])
        plenty = sum(1 for e in es if e["prey1"] >= 1.0)
        boom = sum(1 for e in es if e["peak"] >= 5)
        print("        prey already below typical at return %3.0f%% | prey fell by 40%%+ during the stay %3.0f%% | "
              "prey still at/above typical when they died out %3.0f%% | peaked at 5+ hunters %3.0f%%" % (
              100.0 * scarce / n, 100.0 * depleted / n, 100.0 * plenty / n, 100.0 * boom / n))
