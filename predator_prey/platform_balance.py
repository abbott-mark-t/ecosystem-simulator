"""The badge's own balance: the settings where it differs from the
shared ones in species.py / world.py (which are tuned for the Pi's much
bigger world). Tuned with tests/tune.py --world badge; ranges and rules
in src/tuning/balance_ranges.py apply here too.

On the badge's small world herds are small (a few sheep) and were
dying out to predation 5-10 times an hour. These cut that roughly in
half (v55 tuning: loss 19.6 -> 13.0 on unseen seeds)."""

# {species: {BALANCE key: value}}
BALANCE = {
    # Sheep notice hunters sooner (shared: 22).
    # (v85) and they get less from close-cropping (eat_gain 50; shared 60):
    # at the shared value the badge's sheep outgrow its rabbits and voles,
    # which graze the same short grass.
    "sheep": {"threat_radius": 27.5, "eat_gain": 50.0},
    # Cougars spot prey from less far (shared: 25), and up to 4 may live
    # at once (shared cap: 2 -- too tight for the badge's few; with less
    # reach they rarely fill it). Checked again with v65's stalking,
    # long-lived cougars: still the better choice here.
    # (v66) and keep the slower metabolism of v65 (shared: 1.1, which
    # suits the Pi's world but thins the badge's few cougars).
    "cougar": {"perception": 20.0, "cap": 4, "metabolism": 1.0},
    # Voles graze where they come into a square since v56, which makes
    # them better foragers; the shared nerf (metabolism 1.6 since v68,
    # 1.8 before) is a bit much for the badge's few voles.
    # (v68) Nimble foxes find the badge's few voles too easily: voles here
    # spot hunters from further away (shared threat_radius: 20).
    "vole": {"metabolism": 1.7, "threat_radius": 26.0},
    # (v71) Bison get deer's leftovers; on the Pi they burn energy faster to
    # compensate (2.0 since v84), which thins the badge's few too much: the
    # badge has 1.8 (1.7 before v84's arm's-length spacing let bison feed
    # better). (Its deer use the shared values since v73.)
    "bison": {"metabolism": 1.8},
}

# {world.py constant: value} (a food-patch tuple is given whole)
WORLD = {
    # (v69) Lone wolves don't seek each other here: the badge's two or
    # three wolves, together, wiped out its small flocks (sheep die-outs
    # 1.4 -> 3 an hour).
    "PACK_SEEK_WEIGHT": 0.0,
    # Hunters come back only once a prey species is 1.25x its starting
    # number (shared: 1.0), so a recovering herd gets a head start.
    "PREY_POPULOUS": 1.25,
    # (v82) Grazers that saw a resting or watching cougar keep away from
    # the spot for 10 s (shared: 20 s, a cougar's rest): the badge's few,
    # slow bison, kept off rich ground that long, died out ~3x as often
    # (bison die-outs 4.9 -> 1.6 an hour with 10 s).
    "AVOID_MS": 10000,
    # (v91) No physical bumping between species here (shared: 0.9): it made
    # the simulation ~50% more expensive per creature, and the badge's
    # frame rate fell to ~8 at x2. Steering round each other (CONTACT_REACH,
    # CONTACT_WEIGHT) stays; only fast hunters may cross others again.
    "CONTACT_BODY": 0.0,
}
