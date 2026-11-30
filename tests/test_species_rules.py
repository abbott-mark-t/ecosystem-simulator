"""Species rules (see ECOSYSTEM.md):

- LOOK settings are locked: they must match tests/look_snapshot.json.
  After changing one on purpose (and checking it on screen), accept it:
      python3 test_species_rules.py --accept
- BALANCE settings must all be present, inside their ranges
  (src/tuning/balance_ranges.py) and pass the cross-checks; so must the
  world-level ecosystem rules.

- A device's own balance (src/platforms/<device>/platform_balance.py)
  is checked the same way, on top of the shared values.

usage: test_species_rules.py [--accept]"""
import json, os, sys, types
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "src")
sys.modules.setdefault("micropython", types.SimpleNamespace(native=lambda f: f, viper=lambda f: f))
sys.path[:0] = [os.path.join(SRC, "core"), os.path.join(SRC, "tuning")]
# PLATFORM=<name>: check that device's own balance (its platform folder's
# platform_balance.py) on top of the shared one. Run for each device below.
PLATFORM = os.environ.get("PLATFORM")
if PLATFORM:
    sys.path.insert(0, os.path.join(SRC, "platforms", PLATFORM))
import species as sp, world as W, balance_ranges as R

SNAPSHOT = os.path.join(HERE, "look_snapshot.json")
problems = []

# --- LOOK: locked ---------------------------------------------------------
look = json.loads(json.dumps({name: cfg for name, cfg in sp.LOOK}, sort_keys=True))
if PLATFORM:
    import platform_balance as PB
    for name, over in sorted(PB.BALANCE.items()):
        for k in sorted(over):
            if k not in R.SPECIES.get(name, {}):
                problems.append("%s.%s: not a balance setting" % (name, k))
    for k in sorted(PB.WORLD):
        if k not in R.WORLD:
            problems.append("world.%s: not a tunable world rule" % k)
    if PLATFORM == "badge":
        slots = sum(b.get("cap", 1) for b in sp.BALANCE.values())
        if slots > 140:
            problems.append("caps add up to %d, more than the badge's 140 slots" % slots)
elif "--accept" in sys.argv:
    json.dump(look, open(SNAPSHOT, "w"), indent=1, sort_keys=True)
    print("look settings accepted ->", SNAPSHOT)
else:
    locked = json.load(open(SNAPSHOT))
    def walk(path, a, b):
        if isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(set(a) | set(b)):
                walk(path + [k], a.get(k), b.get(k))
        elif a != b:
            problems.append("LOOK changed: %s: %r -> %r (accept with --accept once checked on screen)"
                            % (".".join(map(str, path)), a, b))
    walk([], locked, look)

# --- BALANCE: complete, in range, consistent ------------------------------
common = {"start", "return_after_ms", "threat_radius", "energy_start", "energy_max",
          "metabolism", "eat_gain", "breed_at", "breed_cost", "breed_cooldown_ms"}
for name, _ in sp.LOOK[1:]:
    role = sp.SPECIES[name]["role"]
    need = set(common)
    need |= ({"cap", "graze_rate", "graze_start", "graze_stop"} if role == sp.GRAZER
             else {"perception", "satiated"})
    if role == sp.HUNTER:
        need.add("cap")
    b = sp.BALANCE[name]
    for k in sorted(need - set(b)):
        problems.append("%s: BALANCE is missing %s" % (name, k))
    for k in sorted(set(b) - need):
        problems.append("%s: %s isn't a balance setting for a %s" % (name, k, role))
    ranges = R.SPECIES.get(name, {})
    for k, v in sorted(b.items()):
        if k not in ranges:
            problems.append("%s.%s: no range in balance_ranges.py" % (name, k))
            continue
        lo, hi = ranges[k]
        if not lo <= v <= hi:
            problems.append("%s.%s = %r is outside its range %r..%r" % (name, k, v, lo, hi))
    problems += ["%s: %s" % (name, p) for p in R.RULES(b)]
if max(sp.THREAT_RADIUS[i] for i in sp.MOBILE_IDS) > sp.MAX_PERCEPTION_RADIUS:
    problems.append("a threat_radius exceeds the largest perception radius "
                    "(%.0f): the spatial grid wouldn't cover it" % sp.MAX_PERCEPTION_RADIUS)
for k, rng in sorted(R.WORLD.items()):
    if rng is None:
        continue
    v = getattr(W, k)
    if not rng[0] <= v <= rng[1]:
        problems.append("world.%s = %r is outside its range %r..%r" % (k, v, rng[0], rng[1]))

if "--accept" not in sys.argv:
    label = "species rules" + (" (%s's own balance)" % PLATFORM if PLATFORM else "")
    for p in problems:
        print("FAIL", p)
    print("%s: %s" % (label, "OK" if not problems else "%d problem(s)" % len(problems)))
    failed = bool(problems)
    if not PLATFORM:
        import subprocess
        for dev in sorted(os.listdir(os.path.join(SRC, "platforms"))):
            if os.path.exists(os.path.join(SRC, "platforms", dev, "platform_balance.py")):
                env = dict(os.environ, PLATFORM=dev)
                failed |= subprocess.call([sys.executable, os.path.abspath(__file__)], env=env) != 0
    sys.exit(1 if failed else 0)
