"""Ecosystem goals scorecard (see ECOSYSTEM.md).

Runs the simulation (no drawing) for several seeds, measures how the
ecosystem behaves, and checks it against the goals below. The Pi's world
(1360x768 screen: 62 x 35 squares) is the one tuned for; the badge's can
be checked too.

    python3 ecosystem_goals.py                    # Pi world, 6 seeds x 60 min
    python3 ecosystem_goals.py --world badge
    python3 ecosystem_goals.py --save v38.json    # keep the results...
    python3 ecosystem_goals.py --compare v37.json # ...and compare with them
    python3 ecosystem_goals.py --load v38.json    # re-score saved results
    python3 ecosystem_goals.py --set wolf.perception=60 --set PREY_HUNGRY=0.4
                                  # try settings without editing files
                                  # (each must be inside its range)

Thresholds are in GOALS: edit them there. Averages skip the first
WARMUP_MIN minutes (the starting populations settling down).
"""
import argparse, json, math, os, random, sys, types
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "..", "src", "core")

WARMUP_MIN = 5
# A grazer "crash": it falls from at least its typical (starting) number
# to CRASH_LOW of it or less. It ends in extinction if the species reaches
# zero before climbing back to its typical number.
CRASH_LOW = 0.5
MIGRATE_NEAR = 1.5     # grazers within this many squares of a square as it goes fallow...
MIGRATE_AFTER_S = 30   # ...are checked this long after...
MIGRATE_FAR = 3.0      # ...for having moved at least this many squares away

# The worlds: (width, height) in world units. The Pi's is what
# platforms/pi/main.py picks for a 1360x768 screen.
WORLDS = {"pi": (1488.0, 840.0), "badge": (720.0, 540.0)}
BADGE_AREA = 720.0 * 540.0

GRAZERS = ("sheep", "deer", "rabbit", "vole", "bison")
# Grazer size classes, for the ordering goals: small, medium, large.
SIZE_CLASS = {"vole": 0, "rabbit": 0, "sheep": 1, "deer": 1, "bison": 2}
SMALL = ("vole", "rabbit")
HUNTERS = ("fox", "hawk", "wolf", "cougar")
# Wolves may be away a good part of the time; what matters is that their
# visits succeed (goal: comebacks that last).
PRESENT_HUNTERS = ("fox", "hawk", "cougar")
APEX = ("bear",)

# Goal thresholds. Each goal is checked per species where that applies.
GOALS = {
    "present_grazer": 0.90,     # each grazer present at least this share of the time
    "present_hunter": 0.70,     # each hunter except wolves (judged by how long they last)
    "present_apex": 0.50,       # the bear
    "dieouts_grazer": 1.5,      # die-outs per hour, at most
    "dieouts_apex": 3.0,
    "at_cap": 0.10,             # share of the time a species sits at its cap, at most
    "migrate": 0.60,            # share of grazers moving off a newly fallow square's area
    "wolf_stay_secs": 240,      # wolf comebacks lasting at least this long...
    "wolf_stay_share": 0.50,    # ...at least this share of them
    "comeback": 0.50,           # reintroduced hunters reaching breeding condition, more than
    "comeback_min_episodes": 3, # ...judged only with at least this many comebacks
    "crash_extinct": 1.0 / 3,   # share of a grazer's crashes ending in its extinction,
                                # less than this (hunters should die off first)
    "crash_min_episodes": 3,    # ...judged only with at least this many crashes
    "return_first": 2.0 / 3,    # regrowing squares: share where the first grazer back
                                # is in a smaller size class than the next one, at least
    "boom": 2.0,                # each grazer's near-peak count (95th percentile)
                                # at least this many times its typical (start) number
    # Risk takers (RISK_TAKERS: deer) give up good grazing to look for
    # better, so their numbers swing more: they get looser die-out and
    # crash limits.
    "dieouts_risk_taker": 3.0,
    "crash_extinct_risk_taker": 2.0 / 3,
}
RISK_TAKERS = ("deer",)


def dieout_limit(name):
    return GOALS["dieouts_risk_taker"] if name in RISK_TAKERS else GOALS["dieouts_grazer"]


def crash_limit(name):
    return GOALS["crash_extinct_risk_taker"] if name in RISK_TAKERS else GOALS["crash_extinct"]


# --------------------------------------------------------------------------
# One run (in its own process, so per-run setup never leaks between runs)
# --------------------------------------------------------------------------

# Which device's own balance (src/platforms/<kind>/platform_balance.py)
# load_species applies; run_one sets it from the world being run.
PLATFORM_KIND = "pi"


def use_platform(kind, bal=None, world=None):
    """Make `import platform_balance` give device `kind`'s overrides with
    these {(species, key): v} / {CONSTANT: v} settings on top (so --set
    wins). A device without the file gets the shared values."""
    path = os.path.join(HERE, "..", "src", "platforms", kind, "platform_balance.py")
    mod = types.ModuleType("platform_balance")
    mod.BALANCE, mod.WORLD = {}, {}
    if os.path.exists(path):
        exec(compile(open(path).read(), path, "exec"), mod.__dict__)
    mod.BALANCE = dict((n, dict(o)) for n, o in mod.BALANCE.items())
    mod.WORLD = dict(mod.WORLD)
    for (name, key), value in (bal or {}).items():
        mod.BALANCE.setdefault(name, {})[key] = value
    for name, value in (world or {}).items():
        if "." not in name:      # tuple fields are applied by run_one
            mod.WORLD[name] = value
    sys.modules["platform_balance"] = mod
    return mod


def load_species(overrides, look=None):
    """Import core/species.py with BALANCE overrides {(species, key): value}
    -- and, for look experiments, LOOK overrides {(species, key): value} --
    applied before anything is derived from it, on top of the device's own
    balance (PLATFORM_KIND)."""
    if "platform_balance" not in sys.modules or overrides:
        use_platform(PLATFORM_KIND, overrides)
    src = open(os.path.join(CORE, "species.py")).read()
    cut = src.index("\n_BALANCE_KEYS = {")
    mod = types.ModuleType("species")
    mod.__file__ = os.path.join(CORE, "species.py")
    exec(compile(src[:cut], mod.__file__, "exec"), mod.__dict__)
    for (name, key), value in overrides.items():
        mod.BALANCE[name][key] = value
    for (name, key), value in (look or {}).items():
        cfg = dict(mod.LOOK)[name]
        if "." in key:          # e.g. weights.cohesion
            group, sub = key.split(".", 1)
            cfg[group] = dict(cfg[group])
            cfg[group][sub] = value
        else:
            cfg[key] = value
    exec(compile(src[cut:], mod.__file__, "exec"), mod.__dict__)
    sys.modules["species"] = mod
    return mod


def parse_sets(items):
    """--set values -> ({(species, key): v}, {WORLD_CONSTANT: v}), checked
    against tuning/balance_ranges.py."""
    sys.path.insert(0, os.path.join(HERE, "..", "src", "tuning"))
    import balance_ranges as R
    bal, world = {}, {}
    for item in items or ():
        name, _, text = item.partition("=")
        value = float(text)
        if "." in name and name not in R.WORLD_FIELDS:
            sp_name, key = name.split(".", 1)
            rng = R.SPECIES.get(sp_name, {}).get(key)
            if rng is None:
                raise SystemExit("--set %s: not a balance setting" % name)
            if value == int(value) and isinstance(rng[0], int):
                value = int(value)
            bal[(sp_name, key)] = value
        elif name in R.WORLD_FIELDS:
            rng = R.WORLD_FIELDS[name][1]
            world[name] = value
        else:
            rng = R.WORLD.get(name)
            if rng is None:
                raise SystemExit("--set %s: not a tunable world rule" % name)
            if isinstance(rng[0], int) and isinstance(rng[1], int) and value == int(value):
                value = int(value)
            world[name] = value
        if not rng[0] <= value <= rng[1]:
            raise SystemExit("--set %s=%g is outside its range %g..%g" % (name, value, rng[0], rng[1]))
    return bal, world


def parse_look(items):
    """--look values -> {(species, key): value}."""
    out = {}
    for item in items or ():
        name, _, text = item.partition("=")
        sp_name, key = name.split(".", 1)
        out[(sp_name, key)] = float(text)
    return out


def run_one(job):
    world_kind, seed, minutes, bal_sets, world_sets = job[:5]
    forage = job[5] if len(job) > 5 else {}
    look_sets = job[6] if len(job) > 6 else {}
    sys.modules["micropython"] = types.SimpleNamespace(native=lambda f: f, viper=lambda f: f)
    sys.path.insert(0, CORE)
    global PLATFORM_KIND
    PLATFORM_KIND = world_kind
    # Fresh modules: a worker forked from a process that already imported
    # world.py (the tuner does) would otherwise reuse that world module,
    # still bound to whatever species settings were loaded back then.
    for m in ("species", "world"):
        sys.modules.pop(m, None)
    use_platform(world_kind, bal_sets, world_sets)
    sp = load_species(bal_sets, look_sets)
    import world as W
    for name, value in world_sets.items():
        if "." in name:       # one field of a food-patch tuple
            tup, field = name.split(".")
            pos = {"rate": 0, "cap": 1, "per": 2}[field]
            t = list(getattr(W, tup))
            t[pos] = int(value) if pos == 2 else value
            setattr(W, tup, tuple(t))
        else:
            setattr(W, name, value)
    if forage:    # LOOK experiment: hungry grazers' walking speed
        orig_init = W.World.__init__
        def init(self, *a, **k):
            orig_init(self, *a, **k)
            for name, speed in forage.items():
                self.forage_cap[sp.IDS[name]] = speed
        W.World.__init__ = init
    ww, wh = WORLDS[world_kind]
    scale = ww * wh / BADGE_AREA
    if scale != 1.0:
        sp.scale_populations(scale)
    random.seed(seed)
    # Creature slots as the device's app has them (the Pi's without caps:
    # room for its booms, so a full pool never acts as a cap).
    w = W.World(ww, wh, int(140 * scale * (1.0 if W.SPECIES_CAPS else 1.5)) + 10)
    pool, food = w.pool, w.food

    # Breeding condition: World._reproduce is called whenever a creature
    # has enough energy to breed (whether or not a child fits under the cap).
    bred = {}
    orig = W.World._reproduce
    def reproduce(self, parent, sid, econf, now, _orig=orig):
        bred[sid] = now
        return _orig(self, parent, sid, econf, now)
    W.World._reproduce = reproduce
    deaths = {}
    orig_kill = W.CreaturePool.kill
    def kill(self, i, cause=0, _orig=orig_kill):
        key = "%s:%d" % (sp.NAMES[self.species[i]], cause)
        deaths[key] = deaths.get(key, 0) + 1
        if self.counts[self.species[i]] <= 3:      # one of the last few
            fresh = returned.get(self.species[i], -10 ** 9)
            if now_box[0] - fresh < 60000:          # ...of a herd that just returned
                deaths["fresh:" + key] = deaths.get("fresh:" + key, 0) + 1
            key = "last:" + key
            deaths[key] = deaths.get(key, 0) + 1
        return _orig(self, i, cause)
    W.CreaturePool.kill = kill
    # Who grazes each square: who finishes it off (makes it go fallow), and
    # in what order species come back to graze it once it regrows.
    patch = {"finished": [0, 0], "returns": [0, 0]}   # [small finisher, total]; [smaller first, total]
    grazed_by = {}       # square -> set of species grazing it since it was last fresh
    regrowing = {}       # square -> [fallow end time, [species in order of return]]
    orig_consume = W.FoodGrid.consume
    def consume(self, idx, amount, sid=-1, _orig=orig_consume):
        before = self.rest_until[idx]
        taken = _orig(self, idx, amount, sid)
        if sid < 0:
            return taken
        name = sp.NAMES[sid]
        reg = regrowing.get(idx)
        if reg is not None and self.time >= reg[0]:
            if name not in reg[1]:
                reg[1].append(name)
            if len(reg[1]) >= 2:
                a, b = SIZE_CLASS[reg[1][0]], SIZE_CLASS[reg[1][1]]
                if a != b and measuring_box[0]:
                    patch["returns"][1] += 1
                    patch["returns"][0] += a < b
                del regrowing[idx]
        grazed_by.setdefault(idx, set()).add(name)
        if self.rest_until[idx] > before:       # this bite made it go fallow
            present = grazed_by.pop(idx, set())
            if present & set(SMALL) and measuring_box[0]:
                patch["finished"][1] += 1
                patch["finished"][0] += name in SMALL
            regrowing[idx] = [self.rest_until[idx], []]
        return taken
    W.FoodGrid.consume = consume
    measuring_box = [False]
    returned = {}       # species id -> sim time of its latest return
    now_box = [0]

    w.populate()
    ids = sp.MOBILE_IDS
    names = {s: sp.NAMES[s] for s in ids}
    steps = int(minutes * 60 * 12)
    warm = WARMUP_MIN * 60 * 12
    total = {s: 0 for s in ids}; absent = {s: 0 for s in ids}; at_cap = {s: 0 for s in ids}
    capped = {s: bool(W.SPECIES_CAPS) or sp.ROLE_BY_ID[s] == sp.APEX for s in ids}
    history = {s: [] for s in ids}
    # Crashes, per grazer: armed once at or above typical; in a crash once
    # down to CRASH_LOW of typical; counted when it recovers or dies out.
    armed = {s: False for s in sp.GRAZER_IDS}
    crashing = {s: False for s in sp.GRAZER_IDS}
    crashes = {s: [0, 0] for s in sp.GRAZER_IDS}    # [crashes, ending extinct]
    biggest = {s: 0 for s in ids}
    dieouts = {s: 0 for s in ids}
    samples = 0
    prev = list(pool.counts)
    episodes = []           # [sid, start_ms, success, finished]
    seen_return = None
    rest_prev = list(food.rest_until)
    pending = []            # (check_at_ms, cx, cy, [(slot, serial)])
    moved = stayed = 0
    fallow_sum = 0.0; fallow_n = 0
    fertile = sum(1 for c in food.cap if c >= W.GRAZE_START) or 1
    size = food.cell_size
    grazer_set = set(sp.GRAZER_IDS)

    for k in range(steps):
        w.step(1 / 12.0)
        c = pool.counts
        now = w.now_ms
        # Comebacks.
        now_box[0] = now
        if w.last_return is not seen_return:
            seen_return = w.last_return
            sid = seen_return[0]
            returned[sid] = seen_return[1]
            if sp.ROLE_BY_ID[sid] != sp.GRAZER:
                episodes.append([sid, seen_return[1], False, False, None])
        for ep in episodes:
            if ep[3]:
                continue
            if not ep[2] and bred.get(ep[0], -1) >= ep[1]:
                ep[2] = True
            if c[ep[0]] == 0:
                ep[3] = True
                ep[4] = now
        measuring = k >= warm
        measuring_box[0] = measuring
        for s in sp.GRAZER_IDS:
            typical = sp.START_POPULATION[s]
            n = c[s]
            if crashing[s]:
                if n == 0:
                    crashes[s][0] += 1
                    crashes[s][1] += 1
                    crashing[s] = armed[s] = False
                elif n >= typical:
                    crashes[s][0] += 1
                    crashing[s] = False
                    armed[s] = True
            elif n >= typical:
                armed[s] = True
            elif armed[s] and n <= CRASH_LOW * typical:
                armed[s] = False
                crashing[s] = measuring
        for s in ids:
            if prev[s] and not c[s] and measuring:
                dieouts[s] += 1
            if c[s] > biggest[s]:
                biggest[s] = c[s]
        prev = list(c)
        if k % 12:
            continue
        # Once a second: averages, and moving off fallow squares.
        if measuring:
            samples += 1
            for s in ids:
                total[s] += c[s]
                history[s].append(c[s])
                absent[s] += c[s] == 0
                at_cap[s] += c[s] >= sp.MAX_POPULATION[s] and capped[s]
            if k % 120 == 0:
                fallow_sum += food.fallow_count() / float(fertile); fallow_n += 1
        rest = food.rest_until
        for idx in range(len(rest)):
            if rest[idx] > rest_prev[idx]:
                if measuring:
                    cx = (idx % food.cols + 0.5) * size
                    cy = (idx // food.cols + 0.5) * size
                    near = []
                    r2 = (MIGRATE_NEAR * size) ** 2
                    for i in range(pool.capacity):
                        if pool.alive[i] and pool.species[i] in grazer_set:
                            if (pool.x[i] - cx) ** 2 + (pool.y[i] - cy) ** 2 <= r2:
                                near.append((i, pool.serial[i]))
                    if near:
                        pending.append((now + MIGRATE_AFTER_S * 1000, cx, cy, near))
                rest_prev[idx] = rest[idx]
        while pending and pending[0][0] <= now:
            _, cx, cy, near = pending.pop(0)
            far2 = (MIGRATE_FAR * size) ** 2
            for i, serial in near:
                if pool.alive[i] and pool.serial[i] == serial:
                    if (pool.x[i] - cx) ** 2 + (pool.y[i] - cy) ** 2 >= far2:
                        moved += 1
                    else:
                        stayed += 1

    hours = (steps - warm) / 12.0 / 3600.0
    return {
        "seed": seed,
        "mean": {names[s]: total[s] / float(samples) for s in ids},
        "peak": {names[s]: sorted(history[s])[int(0.95 * (len(history[s]) - 1))] for s in ids},
        "starts": {names[s]: sp.START_POPULATION[s] for s in ids},
        "present": {names[s]: 1.0 - absent[s] / float(samples) for s in ids},
        "at_cap": {names[s]: at_cap[s] / float(samples) for s in ids},
        "dieouts_per_hour": {names[s]: dieouts[s] / hours for s in ids},
        "biggest": {names[s]: biggest[s] for s in ids},
        "caps": {names[s]: sp.MAX_POPULATION[s] for s in ids},
        "comebacks": [[names[e[0]], e[2], e[3]] for e in episodes],
        # How long each comeback lasted (seconds), and whether it had ended.
        "stays": [[names[e[0]], ((e[4] if e[3] else w.now_ms) - e[1]) / 1000.0, e[3]] for e in episodes],
        "crashes": {names[s]: crashes[s] for s in sp.GRAZER_IDS},
        "patch": patch,
        "migrate": [moved, stayed],
        "fallow": fallow_sum / max(1, fallow_n),
        "deaths": deaths,
    }


# --------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------

def aggregate(runs):
    n = float(len(runs))
    agg = {}
    for key in ("mean", "present", "at_cap", "dieouts_per_hour", "peak"):
        agg[key] = {sp: sum(r[key][sp] for r in runs) / n for sp in runs[0][key]}
    agg["biggest"] = {sp: max(r["biggest"][sp] for r in runs) for sp in runs[0]["biggest"]}
    agg["starts"] = runs[0]["starts"]
    cb = {}
    for r in runs:
        for name, success, finished in r["comebacks"]:
            ok, done = cb.get(name, (0, 0))
            # A comeback still running at the end counts only if it has
            # already succeeded (otherwise we can't tell yet).
            if finished or success:
                cb[name] = (ok + success, done + 1)
    agg["comebacks"] = cb
    stays = {}
    for r in runs:
        for name, secs, ended in r.get("stays", []):
            stays.setdefault(name, []).append([secs, ended])
    agg["stays"] = stays
    if "patch" in runs[0]:
        agg["patch"] = {k: [sum(r["patch"][k][0] for r in runs), sum(r["patch"][k][1] for r in runs)]
                        for k in runs[0]["patch"]}
    agg["crashes"] = dict((n, [sum(r["crashes"][n][0] for r in runs), sum(r["crashes"][n][1] for r in runs)])
                          for n in runs[0].get("crashes", {}))
    m = [sum(r["migrate"][0] for r in runs), sum(r["migrate"][1] for r in runs)]
    agg["migrate"] = m[0] / float(max(1, m[0] + m[1]))
    agg["migrate_n"] = m[0] + m[1]
    agg["fallow"] = sum(r["fallow"] for r in runs) / n
    agg["seeds"] = len(runs)
    return agg


def score(agg):
    """[(goal, passed, detail)]. passed is True/False, or None when there
    isn't enough data to judge."""
    G = GOALS
    out = []

    def each(goal, names, values, test, fmt, show=lambda v: v):
        bad = [n for n in names if not test(values[n])]
        detail = "  ".join(fmt % (n, show(values[n])) for n in names)
        out.append((goal, not bad, detail))

    pct = lambda v: 100 * v
    pres = agg["present"]
    each("Every grazer present >= %.0f%% of the time" % pct(G["present_grazer"]), GRAZERS,
         pres, lambda v: v >= G["present_grazer"], "%s %.0f%%", pct)
    each("Every hunter but wolves present >= %.0f%% of the time" % pct(G["present_hunter"]), PRESENT_HUNTERS,
         pres, lambda v: v >= G["present_hunter"], "%s %.0f%%", pct)
    each("The bear present >= %.0f%% of the time" % pct(G["present_apex"]), APEX,
         pres, lambda v: v >= G["present_apex"], "%s %.0f%%", pct)
    rate = agg["dieouts_per_hour"]
    bad = [n for n in GRAZERS if rate[n] > dieout_limit(n)]
    out.append(("Grazer die-outs <= %g per hour each (deer, risk takers: %g)"
                % (G["dieouts_grazer"], G["dieouts_risk_taker"]), not bad,
                "  ".join("%s %.1f" % (n, rate[n]) for n in GRAZERS)))
    each("Bear die-outs <= %g per hour" % G["dieouts_apex"], APEX,
         rate, lambda v: v <= G["dieouts_apex"], "%s %.1f")
    each("Caps rarely binding: at cap <= %.0f%% of the time" % pct(G["at_cap"]),
         GRAZERS + HUNTERS, agg["at_cap"], lambda v: v <= G["at_cap"], "%s %.0f%%", pct)
    out.append(("Grazers move off overgrazed land: >= %.0f%% leave within %ds"
                % (pct(G["migrate"]), MIGRATE_AFTER_S), agg["migrate"] >= G["migrate"],
                "%.0f%% of %d grazers near a square as it went fallow were %g+ squares away %ds later"
                % (pct(agg["migrate"]), agg["migrate_n"], MIGRATE_FAR, MIGRATE_AFTER_S)))
    if "peak" in agg:
        boom = dict((n, agg["peak"][n] / float(max(1, agg["starts"][n]))) for n in GRAZERS)
        each("Herds boom: near-peak count >= %gx typical, each grazer" % G["boom"], GRAZERS,
             boom, lambda v: v >= G["boom"], "%s %.1fx")
    m = agg["mean"]
    pairs = size_pairs(m)
    held = [p for p in pairs if p[2]]
    out.append(("Grazer numbers follow size class: voles, rabbits > sheep, deer > bison",
                len(held) == len(pairs),
                "%d of %d hold: " % (len(held), len(pairs))
                + "  ".join("%s %s %s" % (a, ">" if ok else "NOT >", b) for a, b, ok in pairs)
                + "   (vole %.1f  rabbit %.1f  sheep %.1f  deer %.1f  bison %.1f)"
                % (m["vole"], m["rabbit"], m["sheep"], m["deer"], m["bison"])))
    cb = agg["comebacks"]
    parts = []
    verdicts = []
    for name in HUNTERS + APEX:
        ok, done = cb.get(name, (0, 0))
        if done < G["comeback_min_episodes"]:
            parts.append("%s %d/%d (too few)" % (name, ok, done))
            continue
        verdicts.append(ok / float(done) > G["comeback"])
        parts.append("%s %d/%d" % (name, ok, done))
    out.append(("Returning hunters usually (> %.0f%%) eat enough to breed before dying out"
                % pct(G["comeback"]), all(verdicts) if verdicts else None, "  ".join(parts)))
    if "patch" in agg:
        ok, n = agg["patch"]["returns"]
        out.append(("Smaller grazers return first to regrowing squares: >= %.0f%%" % pct(G["return_first"]),
                    (ok / float(n) >= G["return_first"]) if n else None,
                    "%d of %d regrowing squares: the first grazer back was in a smaller size class "
                    "than the next (%.0f%%)" % (ok, n, pct(ok / float(n)) if n else 0)))
    if "crashes" in agg:
        parts = []
        verdicts = []
        for name in GRAZERS:
            n, extinct = agg["crashes"].get(name, (0, 0))
            if n < G["crash_min_episodes"]:
                parts.append("%s %d/%d (too few)" % (name, extinct, n))
                continue
            verdicts.append(extinct / float(n) < crash_limit(name))
            parts.append("%s %d/%d" % (name, extinct, n))
        out.append(("Crashes rarely end in extinction: < %.0f%% of a grazer's crashes (deer: < %.0f%%)"
                    % (pct(G["crash_extinct"]), pct(G["crash_extinct_risk_taker"])),
                    all(verdicts) if verdicts else None,
                    "  ".join(parts) + "  (died out / crashes)"))
    if "stays" in agg:
        long_enough = G["wolf_stay_secs"]
        # A comeback still going at the end counts once it has lasted long
        # enough (before that, we can't tell how it would have gone).
        judged = [secs for secs, ended in agg["stays"].get("wolf", [])
                  if ended or secs >= long_enough]
        ok = sum(1 for secs in judged if secs >= long_enough)
        med = sorted(judged)[len(judged) // 2] if judged else 0
        out.append(("Wolf comebacks last: >= %.0f%% stay %d+ minutes"
                    % (pct(G["wolf_stay_share"]), long_enough // 60),
                    (ok / float(len(judged)) >= G["wolf_stay_share"]) if judged else None,
                    "%d of %d wolf comebacks lasted %d+ minutes (median %.1f min)"
                    % (ok, len(judged), long_enough // 60, med / 60.0)))
    out.append(("The bear stays rare: never more than one", agg["biggest"]["bear"] <= 1,
                "most bears at once: %d" % agg["biggest"]["bear"]))
    return out


def size_pairs(m):
    """The six 'outnumbers' checks: (bigger-numbered, smaller-numbered, holds)."""
    pairs = []
    for a, b in (("vole", "sheep"), ("vole", "deer"), ("rabbit", "sheep"), ("rabbit", "deer"),
                 ("sheep", "bison"), ("deer", "bison")):
        pairs.append((a, b, m[a] > m[b]))
    return pairs


def report(agg, title, base=None):
    print("\n%s  (%d seeds x %g min)" % (title, agg["seeds"], agg.get("minutes", 0)))
    print("-" * len(title))
    rows = score(agg)
    brows = None
    if base:
        # Match rows by goal (thresholds aside), so scorecards saved before
        # a goal was added still compare.
        key = lambda g: g.split(">")[0].split("<")[0].split(":")[0].strip()
        try:
            old = dict((key(g), (g, p, d)) for g, p, d in score(base))
        except KeyError:
            old = {}
        brows = [old.get(key(g), (g, "new", "")) for g, _, _ in rows]
    passed = sum(1 for _, p, _ in rows if p)
    judged = sum(1 for _, p, _ in rows if p is not None)
    mark = lambda p: "new goal" if p == "new" else ("PASS" if p else ("----" if p is None else "FAIL"))
    for k, (goal, p, detail) in enumerate(rows):
        was = "  (was %s)" % mark(brows[k][1]) if brows else ""
        print("%s  %s%s" % (mark(p), goal, was))
        print("        %s" % detail)
        if brows and brows[k][2] and brows[k][2] != detail:
            print("   was  %s" % brows[k][2])
    print("\n%d of %d goals met" % (passed, judged))
    print("\n%-8s %8s %6s %6s %5s %8s %7s %10s" % ("species", "average", "peak", "start", "cap", "present", "at cap", "die-outs/h"))
    for n in agg["mean"]:
        print("%-8s %8.1f %6s %6s %5s %7.0f%% %6.0f%% %10.1f" % (
            n, agg["mean"][n], "%.0f" % agg["peak"][n] if "peak" in agg else "-",
            agg.get("starts", {}).get(n, "-"), agg.get("caps", {}).get(n, "?"), 100 * agg["present"][n],
            100 * agg["at_cap"][n], agg["dieouts_per_hour"][n]))
    print("meadow land lying fallow: %.0f%%" % (100 * agg["fallow"]))
    d = agg.get("deaths", {})
    if any(k.startswith("last:") for k in d):
        print("deaths among a grazer's last 3: " + "  ".join(
            "%s eaten %d starved %d" % (n, d.get("last:%s:1" % n, 0), d.get("last:%s:2" % n, 0))
            for n in GRAZERS))
        print("...of those, within a minute of a return: " + "  ".join(
            "%s eaten %d starved %d" % (n, d.get("fresh:%s:1" % n, 0), d.get("fresh:%s:2" % n, 0))
            for n in GRAZERS))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--world", choices=sorted(WORLDS), default="pi")
    ap.add_argument("--seeds", type=int, default=6)
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--first-seed", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--save", help="save the results (JSON) here")
    ap.add_argument("--load", help="score saved results instead of running")
    ap.add_argument("--compare", help="saved results to compare against")
    ap.add_argument("--forage", action="append", metavar="SPECIES=SPEED",
                    help="LOOK experiment: a grazer's walking speed (world units/s) "
                         "when hungry and looking for food")
    ap.add_argument("--look", action="append", metavar="SPECIES.KEY=VALUE",
                    help="LOOK experiment, e.g. wolf.max_speed=38 or wolf.weights.cohesion=1.2 "
                         "(test runs only; the look lock is unchanged)")
    ap.add_argument("--set", action="append", metavar="NAME=VALUE",
                    help="species.key=value (BALANCE) or WORLD_RULE=value, for this run only")
    args = ap.parse_args()
    bal_sets, world_sets = parse_sets(args.set)
    if args.load:
        agg = json.load(open(args.load))
    else:
        forage = dict((k, float(v)) for k, _, v in (f.partition("=") for f in args.forage or ()))
        look_sets = parse_look(args.look)
        jobs = [(args.world, seed, args.minutes, bal_sets, world_sets, forage, look_sets)
                for seed in range(args.first_seed, args.first_seed + args.seeds)]
        with Pool(min(args.jobs, len(jobs)), maxtasksperchild=1) as p:
            runs = p.map(run_one, jobs, chunksize=1)
        agg = aggregate(runs)
        agg["caps"] = runs[0]["caps"]
        agg["world"] = args.world
        agg["minutes"] = args.minutes
        agg["settings"] = (sorted(args.set or []) + ["forage " + f for f in args.forage or ()]
                           + ["look " + f for f in args.look or ()])
        agg["deaths"] = {}
        for r in runs:
            for k, v in r["deaths"].items():
                agg["deaths"][k] = agg["deaths"].get(k, 0) + v
        if args.save:
            json.dump(agg, open(args.save, "w"), indent=1, sort_keys=True)
    base = json.load(open(args.compare)) if args.compare else None
    title = "Ecosystem goals, %s world" % agg.get("world", args.world)
    own = use_platform(agg.get("world", args.world))
    n_own = sum(len(o) for o in own.BALANCE.values()) + len(own.WORLD)
    if n_own:
        title += " (with its own balance: %d settings)" % n_own
    if agg.get("settings"):
        title += " [%s]" % ", ".join(agg["settings"])
    report(agg, title, base)


if __name__ == "__main__":
    main()
