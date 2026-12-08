"""Plausible ranges for every BALANCE setting (core/species.py) and the
world-level ecosystem rules (core/world.py). Tuning stays inside these;
tests/test_species_rules.py checks the current values against them.

Ranges are deliberately generous but not silly: each one is meant to be
the span where the species still looks and acts like itself. Edit them
freely -- they're a design decision, not a measurement. Not copied to the
badge (only the tests and tuning tools use it).

Hunters' perception (how far they spot prey) has a wide range on
purpose: it's invisible until a hunt starts, so it's the "hidden
superpower" for keeping a hunter viable -- or the nerf for an
overpowered one. (Larger values cost speed: the spatial grid's cells are
as wide as the largest perception radius.)

Format: (low, high), inclusive. Cross-checks between settings (breeding
costs less than the energy needed to breed, and so on) are in RULES.
"""

# Per species. Same keys as species.BALANCE.
SPECIES = {
    "sheep": {
        "start": (4, 30), "cap": (12, 60), "return_after_ms": (15000, 90000),
        "threat_radius": (15.0, 40.0),
        "energy_start": (30.0, 90.0), "energy_max": (75.0, 150.0), "metabolism": (0.6, 2.0),
        # Sheep eat slowly but get a lot from it (v87: graze_rate 0.05,
        # a high eat_gain), so eat_gain goes higher than for the others.
        "eat_gain": (15.0, 100.0), "graze_rate": (0.03, 0.25), "graze_start": (0.05, 0.45), "graze_stop": (0.02, 0.3),
        "breed_at": (50.0, 150.0), "breed_cost": (20.0, 60.0), "breed_cooldown_ms": (5000, 40000),
    },
    "deer": {
        "start": (4, 25), "cap": (8, 50), "return_after_ms": (15000, 90000),
        "threat_radius": (20.0, 45.0),
        "energy_start": (30.0, 90.0), "energy_max": (75.0, 150.0), "metabolism": (0.8, 2.2),
        "eat_gain": (15.0, 60.0), "graze_rate": (0.05, 0.25), "graze_start": (0.05, 0.45), "graze_stop": (0.02, 0.3),
        "breed_at": (50.0, 150.0), "breed_cost": (20.0, 60.0), "breed_cooldown_ms": (7000, 40000),
    },
    "rabbit": {
        "start": (4, 30), "cap": (12, 80), "return_after_ms": (15000, 90000),
        "threat_radius": (15.0, 40.0),
        "energy_start": (30.0, 90.0), "energy_max": (60.0, 150.0), "metabolism": (1.0, 2.6),
        "eat_gain": (15.0, 60.0), "graze_rate": (0.04, 0.2), "graze_start": (0.05, 0.45), "graze_stop": (0.02, 0.3),
        "breed_at": (40.0, 120.0), "breed_cost": (15.0, 50.0), "breed_cooldown_ms": (3000, 20000),
    },
    "vole": {
        "start": (4, 40), "cap": (12, 100), "return_after_ms": (15000, 90000),
        "threat_radius": (10.0, 30.0),
        "energy_start": (30.0, 90.0), "energy_max": (60.0, 150.0), "metabolism": (0.8, 2.4),
        "eat_gain": (15.0, 60.0), "graze_rate": (0.03, 0.2), "graze_start": (0.05, 0.45), "graze_stop": (0.02, 0.3),
        "breed_at": (40.0, 120.0), "breed_cost": (15.0, 50.0), "breed_cooldown_ms": (2500, 15000),
    },
    "bison": {
        "start": (2, 12), "cap": (4, 30), "return_after_ms": (15000, 120000),
        "threat_radius": (15.0, 40.0),
        "energy_start": (50.0, 150.0), "energy_max": (120.0, 240.0), "metabolism": (0.8, 2.4),
        "eat_gain": (20.0, 80.0), "graze_rate": (0.08, 0.3), "graze_start": (0.05, 0.45), "graze_stop": (0.02, 0.3),
        "breed_at": (80.0, 220.0), "breed_cost": (30.0, 100.0), "breed_cooldown_ms": (12000, 75000),
    },
    "fox": {
        "start": (1, 4), "cap": (2, 10), "return_after_ms": (30000, 180000),
        "perception": (20.0, 100.0), "threat_radius": (20.0, 45.0),
        "energy_start": (40.0, 110.0), "energy_max": (90.0, 180.0), "metabolism": (0.6, 1.8),
        "eat_gain": (20.0, 80.0), "satiated": (80.0, 170.0),
        "breed_at": (70.0, 160.0), "breed_cost": (35.0, 100.0), "breed_cooldown_ms": (15000, 90000),
    },
    "hawk": {
        "start": (1, 4), "cap": (2, 8), "return_after_ms": (30000, 180000),
        "perception": (25.0, 140.0), "threat_radius": (20.0, 45.0),
        "energy_start": (40.0, 110.0), "energy_max": (90.0, 180.0), "metabolism": (0.8, 2.4),
        "eat_gain": (20.0, 80.0), "satiated": (80.0, 170.0),
        "breed_at": (70.0, 160.0), "breed_cost": (35.0, 100.0), "breed_cooldown_ms": (15000, 90000),
    },
    "wolf": {
        "start": (2, 6), "cap": (3, 12), "return_after_ms": (30000, 600000),
        "perception": (20.0, 110.0), "threat_radius": (20.0, 45.0),
        "energy_start": (40.0, 160.0), "energy_max": (90.0, 240.0), "metabolism": (0.6, 1.8),
        "eat_gain": (25.0, 100.0), "satiated": (80.0, 220.0),
        "breed_at": (70.0, 230.0), "breed_cost": (35.0, 100.0), "breed_cooldown_ms": (15000, 240000),
    },
    "cougar": {
        "start": (1, 3), "cap": (2, 6), "return_after_ms": (30000, 300000),
        "perception": (20.0, 110.0), "threat_radius": (20.0, 45.0),
        "energy_start": (40.0, 180.0), "energy_max": (90.0, 240.0), "metabolism": (0.4, 1.6),
        "eat_gain": (30.0, 140.0), "satiated": (80.0, 220.0),
        "breed_at": (70.0, 230.0), "breed_cost": (35.0, 120.0), "breed_cooldown_ms": (15000, 240000),
    },
    "bear": {
        "start": (1, 1), "return_after_ms": (120000, 600000),
        "perception": (20.0, 110.0), "threat_radius": (20.0, 45.0),
        "energy_start": (80.0, 200.0), "energy_max": (150.0, 300.0), "metabolism": (0.4, 1.4),
        "eat_gain": (35.0, 140.0), "satiated": (120.0, 280.0),
        "breed_at": (120.0, 290.0), "breed_cost": (50.0, 150.0), "breed_cooldown_ms": (60000, 300000),
    },
}

# (Wolves' energy and breeding ranges are wider since v51, and cougars'
# since v65: they're built for distance, like the bear.)

# World-level ecosystem rules (core/world.py module constants). Grazers'
# forage speeds aren't here: how fast they visibly walk is a LOOK setting.
WORLD = {
    "FALLOW_SECS": (0.0, 120.0),
    "RECOVERED": (0.1, 0.8),
    "HUNGRY": (0.25, 0.75),
    "FOOD_SIGHT": (1.0, 3.0),
    "HUNT_SCENT_REACH": (1, 5),
    "HERD_CONSPICUOUS": (2, 8),
    "PACK_SHARE": (0.0, 1.0),
    "PACK_SHARE_RADIUS": (10.0, 60.0),
    "PACK_SEEK_REACH": (0, 5),
    "PASTURE_RICH": (0.3, 0.8),
    "PASTURE_MIN_ENERGY": (0.3, 0.9),
    "PASTURE_BREED_FULL": (0.3, 0.95),
    "PASTURE_TRIP_SPEED": (0.2, 1.0),
    "PASTURE_ARRIVE_ENERGY": (0.0, 0.7),
    "PANIC_MS": (0, 10000),
    "PANIC_GAP_MS": (2000, 20000),
    "FLEE_LEAVE": (1.5, 5.0),
    "AVOID_MS": (0, 30000),
    "GIVE_WAY_MS": (0, 30000),
    "SHADOW_SPACE": (0.0, 150.0),
    "CATCH_PASS": (0.0, 1.0),
    "SPECIES_CAPS": (0, 1),
    "PANIC_WATCHING": (0, 1),
    "FLOCK_BUNCH": (1.0, 5.0),
    "CONTACT_REACH": (1.0, 2.0),
    "CONTACT_WEIGHT": (0.0, 8.0),
    "CONTACT_BODY": (0.0, 1.2),
    "STARVING": (0.0, 0.4),
    "FLOCK_BUNCH_SEP": (0.2, 1.0),
    "FLOCK_CONFUSE_RADIUS": (0.0, 30.0),
    "FLOCK_CONFUSE_PER": (0.0, 0.5),
    "FLOCK_DODGE_MS": (0, 3000),
    "PACK_SEEK_WEIGHT": (0.0, 3.0),
    "ROAM_DISTANCE": (50.0, 400.0),
    "GIVE_UP_SECS": (0.0, 90.0),
    "GIVE_UP_WINDOW": (10.0, 120.0),
    "GIVE_UP_MOVED": (24.0, 120.0),
    "GIVE_UP_REACH": (2, 8),
    "RETARGET_MIN": (0.0, 2.0),
    "RETARGET_MAX": (0.0, 4.0),
    "ROAM_WEIGHT": (0.5, 3.0),
    "GRAZE_START": (0.08, 0.3),
    "GRAZE_STOP": (0.01, 0.08),
    "PREY_POPULOUS": (0.5, 2.0),
    "PREY_HUNGRY": (0.3, 0.8),
    "RETURN_NEAR_PREY": (0, 1),
    "RETURN_AWAY_FROM_PREDATORS": (0, 1),
    "BASE_GROWTH": None,      # tuples: their fields are in WORLD_FIELDS
    "MEADOWS": None,
    "LUSH_PATCHES": None,
}

# Fields of the food-patch tuples in core/world.py, by position:
# (regrowth per second, cap, one patch per N squares, radius lo, radius hi).
# More productive meadows (rate, cap) leave the landscape as sparse as it
# looks now; more meadows (per) make it greener.
WORLD_FIELDS = {
    "MEADOWS.rate": (0, (0.015, 0.09)),
    "MEADOWS.cap": (1, (0.4, 1.0)),
    "MEADOWS.per": (2, (20, 90)),
    "LUSH_PATCHES.rate": (0, (0.035, 0.15)),
    "LUSH_PATCHES.per": (2, (80, 340)),
}


def RULES(b):
    """Cross-checks for one species' BALANCE dict `b`: a list of problems."""
    out = []
    if b["breed_cost"] >= b["breed_at"]:
        out.append("breed_cost must be below breed_at")
    if b["breed_at"] > b["energy_max"]:
        out.append("breed_at above energy_max: it could never breed")
    if b["energy_start"] > b["energy_max"]:
        out.append("energy_start above energy_max")
    if "satiated" in b and min(b["satiated"] + b["eat_gain"], b["energy_max"]) < b["breed_at"]:
        # A hunter stops hunting at `satiated`, but its last kill (made
        # just below it) still adds eat_gain.
        out.append("satiated + eat_gain below breed_at: it would stop hunting "
                   "before it could breed")
    if "graze_stop" in b and b["graze_stop"] >= b["graze_start"]:
        out.append("graze_stop must be below graze_start")
    if "cap" in b and b["start"] > b["cap"]:
        out.append("start above cap")
    return out
