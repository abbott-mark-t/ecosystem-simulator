"""The Pi's own balance: the settings where it differs from the shared
ones in species.py / world.py. Tuned with tests/tune.py --world pi;
ranges and rules in src/tuning/balance_ranges.py apply here too.

(v81) No species caps: on the Pi's big world, food and predators keep
numbers in check by themselves -- herds boom past the old caps (deer and
rabbits to ~150 for a few minutes), then crash; averages hardly change.
The bear keeps its cap of one."""

# {species: {BALANCE key: value}}
BALANCE = {
}

# {world.py constant: value} (a food-patch tuple is given whole)
WORLD = {
    "SPECIES_CAPS": 0,
}
