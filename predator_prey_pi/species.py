"""Species configuration for the predator-prey simulation.

Behavior is data, not branching code: the simulation core only ever asks a
species "what do you eat" (diet) and "what eats you" (reverse diet, derived
below), both expressed as species ids. The steering and feeding logic in
world.py never mentions a species by name.

The food web (arrows point from eater to eaten):

    bear (apex) -> fox, wolf, cougar, bison
    fox         -> rabbit, vole
    hawk        -> vole, rabbit
    wolf        -> sheep, deer
    cougar      -> deer, bison, sheep
    grazers (sheep, deer, rabbit, vole, bison) -> vegetation

Two kinds of setting, kept apart (see ECOSYSTEM.md):

- LOOK: what you see a creature do -- speeds, body size, herding and
  hunting style, the food web. Tuned by eye, then locked:
  tests/test_species_rules.py fails if one changes, until the change is
  accepted on purpose. Each species is a template (grazer or hunter) plus
  its own differences, so it's easy to see what makes deer unlike sheep.
- BALANCE: numbers you can't see directly -- metabolism, breeding,
  population caps, how far hunters see prey -- that shape the ecosystem as
  a whole. Every species lists all of them explicitly in BALANCE, and
  tuning keeps each one inside its plausible range
  (src/tuning/balance_ranges.py).

Steering weights are all applied to unit-scale (0..1) direction vectors and
then multiplied by `max_force`, so weights are directly comparable with each
other: a weight of 2.0 pulls twice as hard as a weight of 1.0 regardless of
which behavior it belongs to.

Colours are plain (r, g, b) tuples; the renderer turns them into whatever
the display needs.
"""

FOOD = "vegetation"

RESOURCE = "resource"
MOBILE = "mobile"

# Trophic roles, used for reintroduction rules and drawing order.
GRAZER = "grazer"
HUNTER = "hunter"
APEX = "apex"


def _merge(base, over):
    out = dict(base)
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            out[key] = _merge(base[key], value)
        else:
            out[key] = value
    return out


# =========================================================================
# LOOK -- locked. How each species moves and behaves on screen.
# =========================================================================

GRAZER_LOOK = {
    "kind": MOBILE,
    "role": GRAZER,
    "radius": 1.6,
    "max_speed": 29.0,
    # Fraction of max_speed used while no threat is in sight (grazing or
    # looking for food). Full speed only while fleeing / recently alarmed.
    "safe_speed_factor": 0.25,
    # Fraction of max_speed while standing on a square and grazing; a
    # grazer also stays inside its square until the food runs low.
    "graze_speed_factor": 0.06,
    # Fraction of max_speed while hungry and looking for food -- when its
    # meadow has gone fallow, say. Brisker than the calm amble. Set per
    # species below, in size order (voles quickest), since whoever reaches
    # fresh grass first does best: it decides which grazers are common.
    "alert_ms": 1800,
    "max_force": 80.0,
    # How far a grazer sees herd-mates (and, x world.FOOD_SIGHT, food):
    # sets how loose or tight its herd looks.
    "perception_radius": 18.0,
    "separation_radius": 6.0,
    # Grazers of *other* species closer than this are mildly avoided.
    "avoid_radius": 12.0,
    "diet": [FOOD],
    "weights": {
        "separation": 1.6,
        "cohesion": 1.0,
        "alignment": 0.7,
        "hunt_food_source": 0.9,
        "flee_threat": 3.0,
        "wander": 0.3,
        "avoid_walls": 2.5,
        # Pull toward the nearest crowd of its own kind, used only when it
        # can see fewer than two others (it senses the herd from further
        # away than it can see individuals).
        "herd": 1.4,
        "avoid_grazers": 0.6,
    },
    "energy": {
        "eat_radius": 3.0,
    },
    "perturbed": {
        "duration_ms": 2500,
        "decay_ms": 1500,
        "weight_overrides": {
            "separation": 4.0,
            "hunt_food_source": 0.0,
            "flee_threat": 3.0,
            "wander": 1.5,
        },
        "speed_multiplier": 1.8,
    },
}

HUNTER_LOOK = {
    "kind": MOBILE,
    "role": HUNTER,
    "radius": 2.6,
    "max_speed": 32.0,
    "safe_speed_factor": 0.75,     # patrol a bit slower than a chase
    "alert_ms": 1200,
    "max_force": 70.0,
    # Solitary by default: push away from any of their own kind they can
    # see, so territories spread out instead of packs forming.
    "separation_radius": 30.0,
    "avoid_radius": 0.0,
    "weights": {
        "separation": 2.2,
        "cohesion": 0.0,
        "alignment": 0.0,
        "hunt_food_source": 1.8,
        "flee_threat": 2.5,        # from the apex predator
        "wander": 0.6,
        "avoid_walls": 2.5,
        # Hungry and no prey in sight: follow the scent of nearby herds.
        "herd": 0.4,
        "avoid_grazers": 0.0,
    },
    "energy": {
        "eat_radius": 4.0,         # how close a hunter has to get to catch
        "graze_rate": 0.0,
    },
    "perturbed": {
        "duration_ms": 2000,
        "decay_ms": 1000,
        "weight_overrides": {
            "hunt_food_source": 0.5,
            "separation": 3.0,
            "wander": 1.5,
        },
        "speed_multiplier": 1.4,
    },
}

# (name, look). Order is the species id order; FOOD must be first.
LOOK = [
    (FOOD, {"kind": RESOURCE, "role": None, "color": (60, 150, 70), "diet": []}),

    # --- grazers ---------------------------------------------------------
    # Sheep: one big tight flock, moves as a block, not very fast. Safety
    # in numbers (v85, world.FLOCK_*): alarmed, the flock closes up (mean
    # distance to flockmates 12 -> 7), and a hunter may lose a sheep in it;
    # stronger cohesion / herd pull (1.6 / 1.8 before) keep the flock
    # together: wolves eat ~40% fewer sheep, stragglers are the easy prey.
    # Calm, they graze at elbow length (v86: separation 9, weight 3.0 --
    # about half a body apart; 37% overlapping before), and alarmed that
    # shrinks to half (world.FLOCK_BUNCH_SEP): the flock halves its spacing.
    ("sheep", _merge(GRAZER_LOOK, {
        "color": (236, 236, 222),
        "radius": 1.8, "max_speed": 26.0, "separation_radius": 9.0,
        "forage_speed_factor": 0.338,         # 8.8 units/s
        "flock_defense": True,
        "weights": {"cohesion": 2.4, "alignment": 1.0, "separation": 3.0, "herd": 2.4},
    })),
    # Deer: solitary (v74), fastest runners; selective feeders (v71): they start only on rich squares and leave them early (BALANCE
    # graze_start / graze_stop), and with nothing rich in sight set off for
    # open pasture further away while they still have the reserves
    # (world.PASTURE_*) -- first to leave a patch, among the first to find
    # a fresh one. Other grazers stay put until a square's grazed out.
    ("deer", _merge(GRAZER_LOOK, {
        "gives_up_poor_patch": True, "seeks_fresh_pasture": True,
        "color": (214, 140, 64),
        # Solitary since v74: no herding, a square's room each (and
        # world.PASTURE_SOLO keeps grazing deer a square apart).
        "radius": 2.0, "max_speed": 34.0, "separation_radius": 18.0,
        "forage_speed_factor": 0.277,         # 9.4 units/s
        "weights": {"alignment": 0.3, "cohesion": 0.0, "herd": 0.0, "flee_threat": 3.5},
    })),
    # Rabbits: loose jittery clusters, no alignment.
    ("rabbit", _merge(GRAZER_LOOK, {
        "color": (232, 168, 196),
        "radius": 1.2, "max_speed": 31.0, "safe_speed_factor": 0.3,
        "forage_speed_factor": 0.345,         # 10.7 units/s
        "weights": {"cohesion": 0.4, "alignment": 0.0, "wander": 0.8, "herd": 0.8},
    })),
    # Voles: solitary, poor lookouts.
    ("vole", _merge(GRAZER_LOOK, {
        "color": (186, 166, 118),
        "radius": 1.0, "max_speed": 22.0, "perception_radius": 14.0,
        "separation_radius": 10.0,
        "forage_speed_factor": 0.545,         # 12.0 units/s: scurries
        # Grazes about where it comes into a square instead of settling
        # in the middle (world.FORAGE_AIM_*): solitary voles otherwise
        # end up one per square, a square apart, reading as a grid.
        "grazes_where_it_enters": True,
        "weights": {"cohesion": 0.0, "alignment": 0.0, "herd": 0.0, "separation": 1.8},
    })),
    # Bison: huge, slow, very tight herds that barely run from danger.
    ("bison", _merge(GRAZER_LOOK, {
        "color": (140, 172, 226),
        "radius": 3.0, "max_speed": 21.0, "safe_speed_factor": 0.2,
        # A herd at arm's length (v84): bison keep about a body apart --
        # separation out to 14 (they're 6 across), firm enough to hold
        # against the herd's pull (at 8 and the grazers' 1.6, a third of
        # the time a bison's nearest herd-mate overlapped it).
        "separation_radius": 14.0,
        "forage_speed_factor": 0.33,          # 6.9 units/s
        "weights": {"separation": 3.0, "cohesion": 1.4, "alignment": 0.8, "flee_threat": 1.2,
                    "herd": 1.6},
    })),

    # --- hunters ---------------------------------------------------------
    # Fox: small solitary hunter of small prey. Nimble: quick to stop,
    # start and turn (max_force), and it chases straight at its prey,
    # cancelling its drift ("nimble") -- where hawks swoop round in circles.
    ("fox", _merge(HUNTER_LOOK, {
        "nimble": True, "max_force": 140.0,
        "color": (255, 196, 0),
        "diet": ["rabbit", "vole"], "radius": 2.2, "max_speed": 33.0,
    })),
    # Hawk: very fast, eats small prey, too quick for the bear.
    ("hawk", _merge(HUNTER_LOOK, {
        "airborne": True,   # no body contact with others (world.CONTACT_*)
        "color": (80, 220, 232),
        "diet": ["vole", "rabbit"], "radius": 2.0, "max_speed": 40.0,
        "max_force": 90.0, "safe_speed_factor": 0.6,
    })),
    # Wolf: hunts in packs (cohesion + alignment with its own kind; a lone
    # wolf seeks the others by scent, world.PACK_SEEK_*); the pack can
    # share each kill (world.PACK_SHARE, currently off). Faster
    # than any of its prey; once full it roams off to find another flock
    # rather than finishing off this one (world.ROAM_DISTANCE).
    ("wolf", _merge(HUNTER_LOOK, {
        "pack": True, "roams_when_full": True,
        "color": (228, 48, 48),
        "diet": ["sheep", "deer"], "max_speed": 40.0, "separation_radius": 8.0,
        "weights": {"separation": 1.6, "cohesion": 0.8, "alignment": 0.6},
    })),
    # Cougar: solitary ambusher. It stalks: creeps up on prey it spots
    # (which notice it only close up) and sprints only from close range
    # (world.STALK_*, POUNCE_*); rests by its kill, then keeps a herd in
    # sight from a safe distance while full (world.REST_MS, SHADOW_*);
    # keeps its own territory, away from other cougars (TERRITORY_*;
    # full, it gives way to another: GIVE_WAY_MS, SHADOW_SPACE).
    ("cougar", _merge(HUNTER_LOOK, {
        "stalks": True, "rests_after_kill": True, "shadows_prey_when_full": True,
        "territorial": True,
        "color": (162, 96, 240),
        "diet": ["deer", "bison"], "radius": 2.8, "max_speed": 38.0,
        "safe_speed_factor": 0.4, "max_force": 90.0,
    })),

    # --- apex ------------------------------------------------------------
    # Bear: eats other hunters (and bison). Never more than one (its cap
    # is fixed at 1, not a balance setting).
    ("bear", _merge(HUNTER_LOOK, {
        "role": APEX,
        "color": (255, 60, 150),
        "diet": ["fox", "wolf", "cougar", "bison"], "radius": 3.6,
        "max_speed": 36.0, "max_force": 90.0, "safe_speed_factor": 0.6,
        "weights": {"flee_threat": 0.0},
    })),
]

# =========================================================================
# BALANCE -- tunable, within src/tuning/balance_ranges.py.
# =========================================================================
#   start            starting head count (scaled with the world's area)
#   cap              most allowed at once (scaled likewise); a backstop --
#                    ideally food and predators keep numbers below it
#   return_after_ms  how long an extinct species stays away, at least
#   perception       hunters: how far they spot prey (grazers' sight is a
#                    LOOK setting: it shapes their herds)
#   threat_radius    how far they spot their own predators (at most the
#                    largest perception: the spatial grid's reach)
#   energy_start, energy_max     starting and full energy
#   metabolism       energy used per second
#   eat_gain         energy per unit of food (grazers) or per kill (hunters)
#   graze_rate       grazers: food units per second taken while grazing
#   graze_start, graze_stop   grazers: food a square needs before it starts
#                    grazing there (or walks to it), and how low it grazes
#                    it before moving on. Small grazers are choosy (rich
#                    squares, leave early); big ones live on thin grazing
#                    and the leftovers (the Jarman-Bell principle)
#   satiated         hunters: above this energy, a hunter stops hunting
#   breed_at, breed_cost, breed_cooldown_ms   breeding: energy needed,
#                    energy it costs, wait before breeding again
BALANCE = {
    # Starting numbers are each grazer's typical level (in size order):
    # a prey species counts as "populous" -- bringing its hunters back --
    # once it's above its start (world.PREY_POPULOUS).
    # Sheep (v85) are the close-croppers: the only grazer that starts on
    # stubble (graze_start 0.05: grass down to world.GRAZE_MIN), and they
    # get the most from it. They eat slowly (v87: graze_rate 0.05, half the
    # others') but get a lot from each bite (eat_gain 60), so a square lasts
    # a sheep ~7 s, not ~4: a flock moves on half as often (it hopped from
    # square to square every ~4 s). At 0.05 without much gain they settled on
    # stubble that didn't feed them: ~8 sheep.
    "sheep":  {"start": 4, "cap": 22, "return_after_ms": 30000, "threat_radius": 22.0,
               "energy_start": 55.0, "energy_max": 100.0, "metabolism": 1.7,
               "eat_gain": 60.0, "graze_rate": 0.05,
               "graze_start": 0.05, "graze_stop": 0.03,
               # Sheep breed only when well fed (v91: breed_at 90 of 100, cost
               # 50; was 80 / 40): a flock stops multiplying sooner as grass
               # runs short, so it overshoots and crashes less (Pi die-outs
               # ~2.7 -> ~1.8 an hour). The cooldown never bound: a sheep
               # takes ~30 s to regain a birth's energy.
               "breed_at": 90.0, "breed_cost": 50.0, "breed_cooldown_ms": 10000},
    # Deer (v73) skim the top of rich squares -- start at 0.35, leave at
    # 0.3, eating fast (0.2/s) -- so they thrive and breed on fresh
    # pasture (world.PASTURE_BREEDING), leave plenty for other grazers, and
    # keep moving on; a high upkeep (2.2) means they fade where it's
    # crowded. A boom species: their cap (24) is a backstop, not a limit.
    "deer":   {"start": 4, "cap": 24, "return_after_ms": 30000, "threat_radius": 22.0,
               "energy_start": 55.0, "energy_max": 100.0, "metabolism": 2.2,
               "eat_gain": 30.0, "graze_rate": 0.2,
               "graze_start": 0.35, "graze_stop": 0.3,
               "breed_at": 80.0, "breed_cost": 40.0, "breed_cooldown_ms": 14000},
    # Rabbits and voles breed fast (voles fastest of all).
    "rabbit": {"start": 6, "cap": 22, "return_after_ms": 30000, "threat_radius": 22.0,
               "energy_start": 55.0, "energy_max": 100.0, "metabolism": 1.8,
               "eat_gain": 30.0, "graze_rate": 0.1,
               "graze_start": 0.22, "graze_stop": 0.08,
               "breed_at": 70.0, "breed_cost": 30.0, "breed_cooldown_ms": 6000},
    "vole":   {"start": 8, "cap": 40, "return_after_ms": 30000, "threat_radius": 20.0,
               "energy_start": 55.0, "energy_max": 100.0, "metabolism": 1.6,
               "eat_gain": 30.0, "graze_rate": 0.1,
               "graze_start": 0.2, "graze_stop": 0.1,
               "breed_at": 70.0, "breed_cost": 30.0, "breed_cooldown_ms": 5000},
    # Grazing thresholds follow the Jarman-Bell principle: small grazers
    # are choosy (voles start only on rich squares and leave early), big
    # ones live on thin grazing and the leftovers (bison start on almost
    # anything) -- so each has food the others don't compete for.
    # Bison: big eaters, slow breeders.
    "bison":  {"start": 2, "cap": 8, "return_after_ms": 30000, "threat_radius": 22.0,
               # 2.0 since v84: spaced out at arm's length they share grass
               # less and fed better (Pi bison ~19 -> ~25); back to ~19.
               "energy_start": 90.0, "energy_max": 160.0, "metabolism": 2.0,
               "eat_gain": 40.0, "graze_rate": 0.15,
               "graze_start": 0.06, "graze_stop": 0.03,
               "breed_at": 130.0, "breed_cost": 60.0, "breed_cooldown_ms": 25000},
    # Foxes chase straight since v68 ("nimble"), so they catch far more
    # voles: they burn energy faster (1.2 -> 1.5) and voles slower (1.8 ->
    # 1.6) to keep voles the most common grazer.
    # Hunters: when their prey get scarce they starve and die out, at
    # least locally, before the prey do -- and come back once a prey
    # species is populous and hungry again (world.World._reintroduce), not
    # before return_after_ms. Slow breeding. Sight (perception) is their
    # tunable "hidden superpower"; keener sight lets them hunt down the
    # last few of a species, so it's kept modest.
    "fox":    {"start": 2, "cap": 4, "return_after_ms": 60000,
               "perception": 20.0, "threat_radius": 30.0,
               "energy_start": 75.0, "energy_max": 120.0, "metabolism": 1.5,
               "eat_gain": 40.0, "satiated": 105.0,
               "breed_at": 100.0, "breed_cost": 70.0, "breed_cooldown_ms": 30000},
    "hawk":   {"start": 2, "cap": 3, "return_after_ms": 60000,
               "perception": 28.0, "threat_radius": 30.0,
               "energy_start": 75.0, "energy_max": 120.0, "metabolism": 1.6,
               "eat_gain": 40.0, "satiated": 105.0,
               "breed_at": 100.0, "breed_cost": 70.0, "breed_cooldown_ms": 30000},
    # Wolves are built for distance, like the bear: deep reserves and slow
    # metabolism (over 3 minutes from full), big meals, slow breeding
    # (so they rarely wipe out a flock); after dying out they stay away 3
    # minutes. Since v69 they breed only near full and at most every 4
    # minutes: fewer wolves (Pi ~5 -> ~3.5) without leaning on the cap,
    # in packs (lone wolves seek each other: world.PACK_SEEK_*). Since v72
    # they start fewer (2; the Pi's 10 were 0.42 per sheep and deer for
    # the first minutes) and need more meals (metabolism 0.8 -> 1.0): ~0.08
    # wolves per prey, the most of any hunter but not twice the rest
    # (was 0.15); sheep burn more (1.5 -> 1.7) so they don't boom instead.
    "wolf":   {"start": 2, "cap": 6, "return_after_ms": 180000,
               "perception": 25.0, "threat_radius": 30.0,
               "energy_start": 120.0, "energy_max": 200.0, "metabolism": 1.0,
               "eat_gain": 80.0, "satiated": 160.0,
               "breed_at": 195.0, "breed_cost": 80.0, "breed_cooldown_ms": 240000},
    # Cougars live long and steady (v65): deep reserves (3 minutes
    # from full) and big meals, so a kill fills one for a while -- resting,
    # then watching a herd -- before it stalks again; slow breeding (at
    # most every 4 minutes, and only near full), and young that start with
    # enough to find a first meal. They hunt deer and bison, not sheep
    # (left to the wolves): with sheep too they thinned both flocks.
    "cougar": {"start": 1, "cap": 2, "return_after_ms": 120000,
               "perception": 25.0, "threat_radius": 30.0,
               "energy_start": 150.0, "energy_max": 200.0, "metabolism": 1.1,
               "eat_gain": 80.0, "satiated": 150.0,
               "breed_at": 195.0, "breed_cost": 100.0, "breed_cooldown_ms": 240000},
    # Bear: very rare; when it dies out it only returns after several
    # minutes. (Its cap of 1 isn't tunable.)
    "bear":   {"start": 1, "return_after_ms": 240000,
               "perception": 35.0, "threat_radius": 30.0,
               "energy_start": 140.0, "energy_max": 200.0, "metabolism": 0.8,
               "eat_gain": 70.0, "satiated": 170.0,
               "breed_at": 190.0, "breed_cost": 100.0, "breed_cooldown_ms": 120000},
}

# A device can tune its own balance: its platform folder may hold a
# platform_balance.py whose BALANCE = {species: {key: value}} overrides
# the values above (the shared ones are tuned for the Pi's big world).
try:
    import platform_balance as _pb
    for _name, _over in _pb.BALANCE.items():
        BALANCE[_name].update(_over)
except ImportError:
    pass

# BALANCE key -> where it goes in a species' config ("energy" sub-dict
# for the ones marked so).
_BALANCE_KEYS = {
    "start": ("start",), "cap": ("max_population",),
    "return_after_ms": ("return_after_ms",), "perception": ("perception_radius",),
    "threat_radius": ("threat_radius",),
    "energy_start": ("energy", "start"), "energy_max": ("energy", "max"),
    "metabolism": ("energy", "metabolism_per_sec"), "eat_gain": ("energy", "eat_gain"),
    "graze_rate": ("energy", "graze_rate"), "satiated": ("energy", "satiated"),
    "graze_start": ("graze_start",), "graze_stop": ("graze_stop",),
    "breed_at": ("energy", "reproduce_threshold"), "breed_cost": ("energy", "reproduce_cost"),
    "breed_cooldown_ms": ("energy", "reproduce_cooldown_ms"),
}


def _with_balance(name, look):
    cfg = _merge(look, {})
    if name == FOOD:
        return cfg
    cfg["energy"] = dict(cfg.get("energy", {}))
    for key, value in BALANCE[name].items():
        path = _BALANCE_KEYS[key]
        if len(path) == 1:
            cfg[path[0]] = value
        else:
            cfg[path[0]][path[1]] = value
    if cfg["role"] == APEX:
        cfg["max_population"] = 1
    return cfg


SPECIES_LIST = [(name, _with_balance(name, look)) for name, look in LOOK]

NAMES = [name for name, _ in SPECIES_LIST]
SPECIES = dict(SPECIES_LIST)
IDS = {name: i for i, name in enumerate(NAMES)}
COUNT = len(NAMES)

FOOD_ID = IDS[FOOD]

MOBILE_IDS = [IDS[name] for name in NAMES if SPECIES[name]["kind"] == MOBILE]
RESOURCE_IDS = [IDS[name] for name in NAMES if SPECIES[name]["kind"] == RESOURCE]
GRAZER_IDS = [IDS[n] for n in NAMES if SPECIES[n]["role"] == GRAZER]
HUNTER_IDS = [IDS[n] for n in NAMES if SPECIES[n]["role"] == HUNTER]
APEX_IDS = [IDS[n] for n in NAMES if SPECIES[n]["role"] == APEX]

KIND_BY_ID = [SPECIES[name]["kind"] for name in NAMES]
ROLE_BY_ID = [SPECIES[name]["role"] for name in NAMES]
_IRREGULAR_PLURALS = {"sheep": "sheep", "deer": "deer", "bison": "bison",
                      "fox": "foxes", "wolf": "wolves"}
PLURAL_BY_ID = [_IRREGULAR_PLURALS.get(name, name + "s") for name in NAMES]
COLOR_BY_ID = [SPECIES[name]["color"] for name in NAMES]

# Order of the per-species weight tuple used by the hot loop.
WEIGHT_KEYS = ("separation", "cohesion", "alignment", "hunt_food_source",
               "flee_threat", "wander", "avoid_walls", "herd", "avoid_grazers")

# Precomputed per-species lookups, indexed by integer species id, so the hot
# loop never does a dict or string lookup.
DIET_IDS = [[] for _ in NAMES]
REVERSE_DIET_IDS = [[] for _ in NAMES]
DIET_MASK = [0] * COUNT        # bit j set: eats species j
THREAT_MASK = [0] * COUNT      # bit j set: eaten by species j
GRAZER_MASK = 0                # bit j set: species j is a grazer
WEIGHTS = [() for _ in NAMES]
PERTURBED_WEIGHTS = [() for _ in NAMES]
ENERGY = [{} for _ in NAMES]
PERTURBED = [{} for _ in NAMES]
MAX_SPEED = [0.0] * COUNT
SAFE_SPEED_FACTOR = [1.0] * COUNT
GRAZE_SPEED_FACTOR = [1.0] * COUNT
FORAGE_SPEED_FACTOR = [1.0] * COUNT
PACK = [False] * COUNT          # shares kills with packmates (world.PACK_SHARE)
ROAMS = [False] * COUNT         # moves on once full (world.ROAM_DISTANCE)
GIVES_UP = [False] * COUNT      # leaves a poor patch (world.GIVE_UP_SECS)
ENTRY_GRAZE = [False] * COUNT   # grazes where it enters a square, not mid-square
STALKS = [False] * COUNT        # creeps up on prey, pounces close (world.STALK_*)
RESTS = [False] * COUNT         # rests by its kill (world.REST_MS)
SHADOWS = [False] * COUNT       # keeps prey in sight while full (world.SHADOW_*)
TERRITORIAL = [False] * COUNT   # keeps away from its own kind (world.TERRITORY_*)
NIMBLE = [False] * COUNT        # chases straight at prey, cancelling drift
SEEKS_PASTURE = [False] * COUNT # hungry on poor ground: heads for far, rich food
FLOCK_DEFENSE = [False] * COUNT # bunches up when alarmed; a flock confuses hunters (world.FLOCK_*)
AIRBORNE = [False] * COUNT      # flies: no body contact with other species (world.CONTACT_*)
GRAZE_START = [0.0] * COUNT
GRAZE_STOP = [0.0] * COUNT
METABOLISM = [0.0] * COUNT
ALERT_MS = [0] * COUNT
MAX_FORCE = [0.0] * COUNT
PERCEPTION_RADIUS = [0.0] * COUNT
THREAT_RADIUS = [0.0] * COUNT
SEPARATION_RADIUS = [0.0] * COUNT
AVOID_RADIUS = [0.0] * COUNT
RADIUS = [0.0] * COUNT
EATS_FOOD = [False] * COUNT
SATIATED = [0.0] * COUNT
MAX_POPULATION = [0] * COUNT
START_POPULATION = [0] * COUNT
RETURN_AFTER_MS = [0] * COUNT

for name in NAMES:
    sid = IDS[name]
    cfg = SPECIES[name]
    DIET_IDS[sid] = [IDS[target] for target in cfg["diet"]]
    for target_id in DIET_IDS[sid]:
        DIET_MASK[sid] |= 1 << target_id
        REVERSE_DIET_IDS[target_id].append(sid)
        THREAT_MASK[target_id] |= 1 << sid
    EATS_FOOD[sid] = FOOD in cfg["diet"]
    if cfg["kind"] == MOBILE:
        if cfg["role"] == GRAZER:
            GRAZER_MASK |= 1 << sid
        w = cfg["weights"]
        WEIGHTS[sid] = tuple(w.get(k, 0.0) for k in WEIGHT_KEYS)
        over = cfg["perturbed"]["weight_overrides"]
        PERTURBED_WEIGHTS[sid] = tuple(over.get(k, w.get(k, 0.0)) for k in WEIGHT_KEYS)
        ENERGY[sid] = cfg["energy"]
        MAX_POPULATION[sid] = cfg.get("max_population", 1000)
        START_POPULATION[sid] = cfg.get("start", 0)
        RETURN_AFTER_MS[sid] = cfg.get("return_after_ms", 60000)
        SATIATED[sid] = cfg["energy"].get("satiated", cfg["energy"]["max"] + 1.0)
        PERTURBED[sid] = cfg["perturbed"]
        MAX_SPEED[sid] = cfg["max_speed"]
        SAFE_SPEED_FACTOR[sid] = cfg.get("safe_speed_factor", 1.0)
        GRAZE_SPEED_FACTOR[sid] = cfg.get("graze_speed_factor", SAFE_SPEED_FACTOR[sid])
        FORAGE_SPEED_FACTOR[sid] = cfg.get("forage_speed_factor", SAFE_SPEED_FACTOR[sid])
        PACK[sid] = cfg.get("pack", False)
        ROAMS[sid] = cfg.get("roams_when_full", False)
        GIVES_UP[sid] = cfg.get("gives_up_poor_patch", False)
        ENTRY_GRAZE[sid] = cfg.get("grazes_where_it_enters", False)
        STALKS[sid] = cfg.get("stalks", False)
        RESTS[sid] = cfg.get("rests_after_kill", False)
        SHADOWS[sid] = cfg.get("shadows_prey_when_full", False)
        TERRITORIAL[sid] = cfg.get("territorial", False)
        NIMBLE[sid] = cfg.get("nimble", False)
        SEEKS_PASTURE[sid] = cfg.get("seeks_fresh_pasture", False)
        FLOCK_DEFENSE[sid] = cfg.get("flock_defense", False)
        AIRBORNE[sid] = cfg.get("airborne", False)
        GRAZE_START[sid] = cfg.get("graze_start", 0.0)
        GRAZE_STOP[sid] = cfg.get("graze_stop", 0.0)
        METABOLISM[sid] = cfg["energy"]["metabolism_per_sec"]
        ALERT_MS[sid] = cfg.get("alert_ms", 1000)
        MAX_FORCE[sid] = cfg["max_force"]
        PERCEPTION_RADIUS[sid] = cfg["perception_radius"]
        THREAT_RADIUS[sid] = cfg.get("threat_radius", cfg["perception_radius"])
        SEPARATION_RADIUS[sid] = cfg["separation_radius"]
        AVOID_RADIUS[sid] = cfg.get("avoid_radius", 0.0)
        RADIUS[sid] = cfg["radius"]

MAX_PERCEPTION_RADIUS = max([PERCEPTION_RADIUS[i] for i in MOBILE_IDS] or [16.0])

# Drawing order: small grazers first, apex last, so big hunters sit on top;
# and what flies ("airborne": hawks) over everything on the ground (v94).
DRAW_ORDER = sorted(MOBILE_IDS, key=lambda i: (AIRBORNE[i], ROLE_BY_ID[i] != GRAZER,
                                               ROLE_BY_ID[i] == APEX, RADIUS[i]))


def scale_populations(factor):
    """Scale every species' starting population and cap (for a bigger
    world / screen). The apex keeps its cap of one; nothing drops below
    one. Call before the world is populated."""
    for sid in MOBILE_IDS:
        if ROLE_BY_ID[sid] == APEX:
            continue
        MAX_POPULATION[sid] = max(1, int(MAX_POPULATION[sid] * factor + 0.5))
        START_POPULATION[sid] = max(1, int(START_POPULATION[sid] * factor + 0.5))
