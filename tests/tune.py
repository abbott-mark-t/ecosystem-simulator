"""Automatic balance tuner: coordinate search over BALANCE settings and
world rules, inside their ranges (src/tuning/balance_ranges.py), to bring
the ecosystem closer to its goals (ecosystem_goals.py).

Each candidate is scored on the same seeds (so differences come from the
settings, not luck) by how far it misses each goal -- a smooth version of
the scorecard: 0 means every goal met. One setting is tried at a time,
nudged up and down by STEP; a nudge is kept only if it clearly helps.

    python3 tune.py --log tune.jsonl                       # default parameters
    python3 tune.py --start best.json --passes 2           # continue a search
    python3 tune.py --params vole.metabolism,rabbit.metabolism

Results: every evaluation goes to the --log file; the best settings so
far to --best (JSON list of NAME=VALUE, for ecosystem_goals.py --set).
"""
import argparse, json, os, sys, time
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "src", "tuning"))
import ecosystem_goals as EG
import balance_ranges as R

# The settings searched by default: the ones most tied to the current
# gaps. Order matters a little (earlier ones are tried first).
DEFAULT_PARAMS = [
    "vole.metabolism", "vole.graze_start", "rabbit.metabolism", "rabbit.graze_start",
    "rabbit.threat_radius", "sheep.metabolism", "deer.metabolism",
    "bison.metabolism", "bison.graze_start", "bison.eat_gain",
    "fox.perception", "hawk.perception", "wolf.perception", "cougar.perception",
    "wolf.metabolism", "bear.perception", "bear.metabolism",
]
# On the badge's small world herds are small and die out to predation
# far more often, and hunters sit at their caps: start there.
BADGE_PARAMS = [
    "sheep.start", "deer.start", "bison.start",
    "fox.cap", "hawk.cap", "cougar.cap",
    "fox.perception", "hawk.perception", "cougar.perception", "wolf.perception",
    "sheep.threat_radius", "deer.threat_radius", "bison.threat_radius",
    "fox.return_after_ms", "hawk.return_after_ms", "cougar.return_after_ms",
    "PREY_POPULOUS",
    "sheep.metabolism", "deer.metabolism", "bison.metabolism",
    "fox.metabolism", "hawk.metabolism", "cougar.metabolism",
    "MEADOWS.per",
]
# The badge has this many creature slots (its PROFILE "capacity").
BADGE_CAPACITY = 140
STEP = 1.25          # multiplicative nudge
# A nudge must cut the loss by this fraction to be kept. Measured noise:
# the same settings score within about +/-12% on different seed sets
# (6 seeds x 30 min), so smaller "gains" are mostly luck.
MIN_GAIN = 0.10


def loss(agg):
    """How far from the goals: 0 = all met. Each goal contributes its
    relative shortfall, so they're comparable."""
    G = EG.GOALS
    parts = {}
    def add(key, v):
        parts[key] = parts.get(key, 0.0) + v
    for names, thr in ((EG.GRAZERS, G["present_grazer"]), (EG.PRESENT_HUNTERS, G["present_hunter"]),
                       (EG.APEX, G["present_apex"])):
        for n in names:
            add("present", max(0.0, thr - agg["present"][n]) / thr)
    for n in EG.GRAZERS + EG.APEX:
        thr = G["dieouts_apex"] if n in EG.APEX else EG.dieout_limit(n)
        add("dieouts", min(3.0, max(0.0, agg["dieouts_per_hour"][n] - thr) / thr))
    for n in EG.GRAZERS + EG.HUNTERS:
        add("at_cap", max(0.0, agg["at_cap"][n] - G["at_cap"]) / G["at_cap"])
    add("migrate", max(0.0, G["migrate"] - agg["migrate"]) / G["migrate"])
    m = agg["mean"]
    def order(big, small):    # want big > small (by 10%)
        return max(0.0, (1.1 * small - big) / max(1.0, small))
    add("sizes", sum(order(m[a], m[b]) for a, b, _ in EG.size_pairs(m)))
    if "patch" in agg:
        for key, thr in (("returns", G["return_first"]),):
            ok, n = agg["patch"][key]
            if n:
                add("order", max(0.0, thr - ok / float(n)) / thr)
    if "peak" in agg:
        for n in EG.GRAZERS:
            boom = agg["peak"][n] / float(max(1, agg["starts"][n]))
            add("boom", max(0.0, G["boom"] - boom) / G["boom"])
    if "stays" in agg:
        judged = [secs for secs, ended in agg["stays"].get("wolf", [])
                  if ended or secs >= G["wolf_stay_secs"]]
        if judged:
            share = sum(1 for x in judged if x >= G["wolf_stay_secs"]) / float(len(judged))
            add("wolves", max(0.0, G["wolf_stay_share"] - share) / G["wolf_stay_share"])
    for n in EG.GRAZERS:
        crashes, extinct = agg.get("crashes", {}).get(n, (0, 0))
        if crashes >= G["crash_min_episodes"]:
            lim = EG.crash_limit(n)
            add("crashes", max(0.0, extinct / float(crashes) - lim + 0.05) / lim)
    for n in EG.HUNTERS + EG.APEX:
        ok, done = agg["comebacks"].get(n, (0, 0))
        if done >= G["comeback_min_episodes"]:
            add("comeback", max(0.0, G["comeback"] + 0.05 - ok / float(done)) / G["comeback"])
    return sum(parts.values()), parts


def evaluate(settings, args, pool):
    bal, world = EG.parse_sets(settings)
    jobs = [(args.world, seed, args.minutes, bal, world) for seed in range(args.first_seed, args.first_seed + args.seeds)]
    runs = pool.map(EG.run_one, jobs, chunksize=1)
    agg = EG.aggregate(runs)
    total, parts = loss(agg)
    return total, parts, agg


def current_value(name, settings):
    for s in settings:
        k, _, v = s.partition("=")
        if k == name:
            return float(v)
    sys.path.insert(0, EG.CORE)
    import types
    sys.modules.setdefault("micropython", types.SimpleNamespace(native=lambda f: f, viper=lambda f: f))
    pb = EG.use_platform(EG.PLATFORM_KIND)     # the device's own values count as current
    if "." in name and name not in R.WORLD_FIELDS:
        sp = EG.load_species({})
        n, key = name.split(".", 1)
        return float(sp.BALANCE[n][key])
    import world as W
    if "." in name:            # a food-patch tuple field
        tup, field = name.split(".")
        t = pb.WORLD.get(tup, getattr(W, tup))
        return float(t[R.WORLD_FIELDS[name][0]])
    return float(pb.WORLD.get(name, getattr(W, name)))


def with_value(settings, name, value):
    out = [s for s in settings if s.partition("=")[0] != name]
    out.append("%s=%s" % (name, ("%d" % value) if value == int(value) and abs(value) >= 100 else ("%.4g" % value)))
    return sorted(out)


def problems(settings):
    """Rule violations for a candidate (balance_ranges.RULES, plus the
    spatial grid's reach: no threat radius beyond the largest perception)."""
    bal, _ = EG.parse_sets(settings)
    sp = EG.load_species(bal)
    out = []
    for name, b in sp.BALANCE.items():
        out += ["%s: %s" % (name, p) for p in R.RULES(b)]
    if EG.PLATFORM_KIND == "badge":
        slots = sum(b.get("cap", 1) for b in sp.BALANCE.values())
        if slots > BADGE_CAPACITY:
            out.append("caps add up to %d, more than the badge's %d slots" % (slots, BADGE_CAPACITY))
    reach = sp.MAX_PERCEPTION_RADIUS
    for name, b in sp.BALANCE.items():
        if b.get("threat_radius", 0) > reach:
            out.append("%s.threat_radius beyond the grid's reach (%g)" % (name, reach))
    return out


def nudges(name, value):
    if name in R.WORLD_FIELDS:
        rng = R.WORLD_FIELDS[name][1]
    else:
        rng = R.SPECIES[name.split(".")[0]][name.split(".")[1]] if "." in name else R.WORLD[name]
    lo, hi = rng
    out = []
    for f in (STEP, 1.0 / STEP):
        v = min(hi, max(lo, value * f))
        if isinstance(lo, int) and isinstance(hi, int):
            v = int(round(v))
            if v == value:         # small counts: move by at least one
                v = min(hi, max(lo, int(value) + (1 if f > 1.0 else -1)))
        if abs(v - value) > 1e-9:
            out.append(v)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--world", default="pi")
    ap.add_argument("--seeds", type=int, default=12)
    ap.add_argument("--minutes", type=float, default=45)
    ap.add_argument("--first-seed", type=int, default=1)
    ap.add_argument("--passes", type=int, default=1)
    ap.add_argument("--params", help="comma-separated settings to search (default: a built-in list)")
    ap.add_argument("--start", help="JSON list of NAME=VALUE to start from")
    ap.add_argument("--log", default="tune_log.jsonl")
    ap.add_argument("--best", default="tune_best.json")
    args = ap.parse_args()
    EG.PLATFORM_KIND = args.world   # tune on top of that device's own balance
    params = (args.params.split(",") if args.params
              else BADGE_PARAMS if args.world == "badge" else DEFAULT_PARAMS)
    best = json.load(open(args.start)) if args.start else []
    log = open(args.log, "a")
    t0 = time.time()
    with Pool(os.cpu_count() or 2, maxtasksperchild=1) as pool:
        best_loss, parts, _ = evaluate(best, args, pool)
        print("start: loss %.3f %s" % (best_loss, _fmt(parts)), flush=True)
        log.write(json.dumps({"settings": best, "loss": best_loss, "parts": parts}) + "\n")
        for p in range(args.passes):
            improved = False
            for name in params:
                value = current_value(name, best)
                for v in nudges(name, value):
                    cand = with_value(best, name, v)
                    bad = problems(cand)
                    if bad and name.endswith(".threat_radius"):
                        # Cap it at the grid's reach instead.
                        reach = EG.load_species(EG.parse_sets(cand)[0]).MAX_PERCEPTION_RADIUS
                        v = min(v, reach)
                        if abs(v - value) < 1e-9:
                            continue
                        cand = with_value(best, name, v)
                        bad = problems(cand)
                    if bad:
                        print("        %-26s %8.4g -> %-8.4g skipped: %s" % (name, value, v, bad[0]), flush=True)
                        continue
                    l, parts, agg = evaluate(cand, args, pool)
                    log.write(json.dumps({"settings": cand, "loss": l, "parts": parts}) + "\n")
                    log.flush()
                    kept = l < best_loss * (1.0 - MIN_GAIN)
                    print("[%4.0fm] %-26s %8.4g -> %-8.4g loss %.3f %s%s" % (
                        (time.time() - t0) / 60, name, value, v, l, _fmt(parts), "  KEPT" if kept else ""),
                        flush=True)
                    if kept:
                        best, best_loss, improved = cand, l, True
                        json.dump(best, open(args.best, "w"), indent=1)
                        break
            print("pass %d done: loss %.3f, settings %s" % (p + 1, best_loss, best), flush=True)
            if not improved:
                break
    json.dump(best, open(args.best, "w"), indent=1)


def _fmt(parts):
    return " ".join("%s %.2f" % (k[:5], v) for k, v in sorted(parts.items()) if v > 0.005)


if __name__ == "__main__":
    main()
