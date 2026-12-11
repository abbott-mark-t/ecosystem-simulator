# Ecosystem design

How the simulation is tuned: what's fixed, what can move, and what we're
aiming for.

## Two levels

1. **Does each species look right?** How it moves and behaves on screen,
   alone and in its herd or pack. These are **LOOK** settings, tuned by
   eye and then locked.
2. **Does the ecosystem behave the way we want?** Populations, cycles,
   migrations, comebacks. These are reached by adjusting **BALANCE**
   settings, which you can't see directly, within ranges where each
   species still acts like itself. A few **world rules** shape the
   ecosystem as a whole.

One set of values is shared by the badge and the Pi. Tuning is judged in
the Pi's world (62 x 35 squares at 1360x768); if something then looks odd
on the badge, we adjust.

## Where things live

| What | Where | Changed how |
|---|---|---|
| LOOK: speeds, body size, herding and hunting weights, separation, grazers' sight, food web, colours, catch distance, hungry walking pace (`forage_speed_factor`) | `core/species.py` (`GRAZER_LOOK`, `HUNTER_LOOK`, `LOOK`) | By eye, on screen; then accepted (below) |
| BALANCE: start count, cap, return delay, hunters' sight, threat sight, energy, metabolism, food value, graze rate, satiation, breeding | `core/species.py` (`BALANCE`: every value, per species, nothing inherited) | Within `tuning/balance_ranges.py` |
| World rules: fallow, recovery, hunger, food sight, grazing thresholds, reintroduction (`PREY_POPULOUS`, `PREY_HUNGRY`) | `core/world.py` constants | Within `tuning/balance_ranges.py` (`WORLD`), sparingly: they move every species at once |
| A device's own balance (the badge) | `platforms/<device>/platform_balance.py`: only the BALANCE values and world rules where it differs from the shared ones | Same ranges and rules; tuned with `tune.py --world badge` |
| Ranges and cross-checks | `tuning/balance_ranges.py` | A design decision: edit freely |
| Goals and their thresholds | `tests/ecosystem_goals.py` (`GOALS`) | A design decision: edit freely |

Grazers' sight (`perception_radius`) is a LOOK setting because it sets
how far apart a herd holds together. Hunters' sight (`perception` in
BALANCE) only changes how soon they spot prey, so it's tunable -- over a
wide range on purpose: it's the "hidden superpower" for keeping a hunter
viable, or the nerf for an overpowered one.

Reintroduction: an extinct hunter comes back when one of its prey
species is *populous and hungry* -- at least `PREY_POPULOUS` times its
starting number (which is scaled to the world, so the rule works the
same in any world) with average energy at most `PREY_HUNGRY` of its
maximum. A prey species in that state is easy pickings, so a returning
hunter should be able to get established (goal 6).

The bear's cap of 1 is fixed: it's part of what the bear is.

Per-device balance (v55): the shared values are tuned for the Pi's big
world. The badge's world is about a third the size, so its herds are
small (4 sheep at the start) and a few kills end a species; it has its
own overrides in `platforms/badge/platform_balance.py`, which species.py
and world.py apply if the file is there (the build copies it in). The
scorecard and tuner apply a device's file when run with `--world` set
to it, with `--set` on top. `test_species_rules.py` checks each
device's values too, and that the badge's caps fit its 140 slots.

## Checks

- `tests/test_species_rules.py`: LOOK settings must match
  `tests/look_snapshot.json`; every BALANCE value must be present, in
  range, and pass the cross-checks (for example, breeding must cost less
  than the energy it needs; a hunter must be able to reach breeding
  energy before it stops hunting). After changing a LOOK setting on
  purpose and checking it on screen: `python3 test_species_rules.py
  --accept`.
- `tests/ecosystem_goals.py`: the scorecard. Runs 6 seeds x 60 simulated
  minutes (about 1.5 minutes on 4 cores for the Pi world) and checks the
  goals. `--save` / `--compare` give a before-and-after for any change;
  `--set wolf.perception=60` tries a setting without editing anything
  (inside its range only); saved scorecards are in `tests/scorecards/`.
- `tests/tune.py`: automatic tuner. Nudges one setting at a time (x1.25
  up or down, inside its range) and keeps a nudge only if it brings the
  ecosystem clearly closer to the goals, scoring every candidate on the
  same seeds. Its suggestions are proposals: they go through the full
  scorecard, and get looked at on screen, before being adopted.

A rebalancing proposal comes with its scorecard compared against the
current one.

## Goals

Thresholds are in `GOALS` in `tests/ecosystem_goals.py`; the scorecard
prints each goal with its threshold.

1. **Every species present most of the time:** grazers at least 90% of
   the time, foxes, hawks and cougars 70%, the bear 50%. (Wolves may be
   away much of the time -- goal 12 judges their visits instead.)
2. **Few die-outs:** at most 1.5 per hour for each grazer (deer, the risk
   takers, 3 -- since v72: they give up good grazing to look for better,
   so their numbers swing more), 3 for the bear
   (softened in v49: as the only apex, it can't help dying out now and
   then). Hunters dying out is part of the cycle (prey boom -> hunters
   return -> prey knocked back -> hunters die off -> repeat), so they're
   judged by goals 6 and 8 instead.
3. **Caps rarely binding:** no species at its cap more than 10% of the
   time. Food and predators should set the numbers; caps are a backstop.
4. **Grazers move off overgrazed land:** of the grazers near a square
   as it goes fallow, at least 60% are 3+ squares away 30 seconds later.
5. **Grazer numbers follow body size:** on average, voles > rabbits >
   deer and sheep > bison.
6. **Returning hunters get established:** a hunter species brought back
   after dying out usually (more than 50% of the time) eats enough to
   reach breeding condition before dying out again. Judged per species,
   once there are at least 3 comebacks to go on. For the bear, which can't
   actually add a cub (cap 1), reaching breeding condition still counts.
7. **The bear stays rare:** never more than one (guaranteed by its cap).
8. **Crashes rarely end in extinction:** when a grazer crashes -- falls
   from at least its typical (starting) number to half of it or less --
   its hunters should die off before it does. Fewer than 1/3 of each
   grazer's crashes (deer, since v72: 2/3) may end in its extinction (reaching zero before
   climbing back to typical); judged once there are at least 3 crashes.
9. **Herds boom:** each grazer's near-peak count (the level it reaches or
   exceeds 5% of the time) is at least twice its typical number.
10. *(Dropped in v52: "small grazers finish off overgrazed squares".
    Real small grazers crop short grass to bare; here big grazers do,
    because grass has only a quantity, not a quality -- see Findings.)*
11. **Smaller grazers return first to regrowing squares:** at least 2/3
    of the time, the first species back on a regrowing square is in a
    smaller size class than the next.
12. **Wolf visits last:** at least half of wolf comebacks last 4+
    minutes. (A comeback still going at the end of a run counts once it
    has passed 4 minutes.)

Goals softened in v52: grazer presence 95% -> 90%, hunter presence
80% -> 70%, grazer die-outs 1 -> 1.5 an hour.

Goal 5 (sizes) is three classes since v47: voles and rabbits each
outnumber sheep and deer, which each outnumber bison -- six comparisons.

Judged by eye (no number yet): herds look like herds; hunts look like
hunts; booms and busts happen but the screen never empties.

## Findings so far

- **The scorecard is noisy.** The ecosystem is chaotic: the same
  settings score within about +/-12% on different seed sets (6 seeds x
  30 min). A tuning change has to beat that to mean anything, so the
  tuner uses 12 seeds x 45 min and keeps only changes that cut the loss
  by 10%+. A first tuner pass (6 x 30, 3% bar) mostly chased noise.
- **Breeding cooldowns don't matter at present:** changing them changes
  nothing, because grazers rarely have the energy to breed sooner.
- **Which grazers win is decided by who reaches fresh meadows first**
  when one goes fallow -- the forage speed (hungry walking pace). Voles
  are second slowest and see food least far, which is why they're scarce.
  Raising only the vole's forage speed (8.3 -> 15 units/s) took voles
  from 10 to 35 on average, and brought foxes and hawks back (present
  ~60%, up from ~2%). Rabbits then crashed (12 -> 4): they share their
  predators with the booming voles. Forage speed is a LOOK setting, so
  this is a design decision, not tuning. **Adopted in v40, adjusted on screen in v41:** forage
  speeds in size order -- vole 12, rabbit 10.7, deer 9.4, sheep 8.8, bison
  6.9 units/s.

- **Starting numbers are typical numbers** (v41): set to each species'
  usual level, in size order (badge scale: voles 8, rabbits 6, deer 4,
  sheep 4, bison 2). "Populous", for bringing hunters back, means above
  that. (The old starts were left over from when caps held populations
  up, so prey never got "populous" and wolves never returned.)
- **Returning hunters arrive near their prey** (v41, `RETURN_NEAR_PREY`):
  from the map edge nearest a member of the prey species that brought
  them back. From a random edge, in the Pi's big world, most starved
  before finding it (wolves established in 35 of 128 comebacks; now 27
  of 43, cougars 51 of 53).
- **Hunters boom and bust** -- established hunters eat their prey down,
  then starve. Slower metabolism and deeper energy reserves (v41) soften
  it; hunter die-outs are still 7-10 an hour.
- **Grazers are scarce** (v41: about 42 in the Pi world, against ~100 in
  v33): fallow land, faster-moving voles and more successful hunters
  together. With only 6-12 of a species, chance die-outs are common, and
  hunters have little to live on. Likely next step: more food (a world
  rule), so the land supports bigger populations.

- **More food alone feeds the predators** (v42 experiments): faster
  meadow regrowth mostly raised hunter numbers and grazer die-outs (the
  "paradox of enrichment"). It helps once predators can't outlast their
  prey: v42 has regrowth x1.5 (`MEADOWS`, `LUSH_PATCHES` rates).
- **Hunters must starve before their prey are gone** (v42): the desired
  cycle is prey boom -> hunters return -> prey knocked back -> hunters
  die off (at least locally) -> repeat. v41's tougher hunters (slow
  metabolism, big reserves, sight 50) outlasted their prey and hunted
  grazers out; v42 restores their original endurance and keeps their
  sight modest (35). Hunter die-outs are part of this cycle, so v43
  replaced the "hunter die-outs <= 3 an hour" goal with goal 8.
- **Returning grazers arrive away from their predators** (v42,
  `RETURN_AWAY_FROM_PREDATORS`): at the farthest of several edge points
  from any of their hunters. A small returning herd arriving next to its
  predators was often eaten at once -- another die-out.
- **Threat sight is capped by the spatial grid:** no species can spot
  predators farther than the largest hunter sight (35 in v42); the rules
  test enforces it.

- **Crashes ending in extinction had two causes** (v43 diagnostics:
  what kills a species' last 3): sheep were hunted out (wolves,
  cougars); deer, rabbits and bison mostly starved, outcompeted for grass.
  Weaker predators alone just let the strongest grazer take over.
- **Jarman-Bell grazing** (v44): each grazer has its own `graze_start` /
  `graze_stop` (BALANCE). Small grazers are choosy -- voles start only on
  squares with 0.25 food and leave at 0.1 -- while big ones live on thin
  grazing and the leftovers (bison start at 0.06, everyone stops at 0.03
  but voles and rabbits). Each species gets food the others pass over.
  The vegetation itself didn't need changing: partly grazed and regrowing
  meadow squares are the thin grazing.
- **Shorter hunter sight** (v44: wolves and cougars 25, foxes and hawks
  28): makes the last few of a prey species hard to find, so hunters die
  off first.

- **Two kinds of "poor" grazing** (v47): Jarman-Bell says big grazers
  cope with poor *quality* (plenty of tough, fibrous grass); on poor
  *quantity* (short, sparse grass -- an overgrazed patch) small grazers
  do better and big ones leave first. Vegetation here has one number, a
  quantity, but v44's thresholds gave big grazers the low amounts -- so
  on screen bison finish patches and voles leave first, the reverse of
  real grazers (goal 10: 0%).
- **Flipping the thresholds to the quantity version** (small grazers
  crop to 0.02, bison need 0.3 and leave at 0.12) fixes the patch order
  (goal 10: 98%) but breaks the ecosystem: bare-cropped squares go
  fallow, food runs short and small grazers starve. A tuner pass from
  there got no closer than loss 15 (v46: ~3). Not adopted. Goal 11 also
  fails then: well-fed grazers skip squares that haven't recovered to
  RECOVERED of full growth -- which holds back voles (start 0.1) but not
  bison (start 0.3, above it).

- **"Rabbit lawns" don't rescue the flipped thresholds** (v48
  experiments): making overgrazing about pressure (each bare-grazing adds
  stress that fades with a half-life; fallow at a stress limit) lets
  small grazers keep a square cropped short. With the quantity-version
  thresholds, small grazers then finish 90-94% of overgrazed squares
  (goal 10) -- but voles take over (70-88 on average) and deer and bison
  mostly starve after crashes (55-65% of crashes end in extinction).
  That's what grazing on quantity alone predicts: small grazers crop
  everything short and big ones can't get enough. Real big grazers
  survive on tall, tough grass small ones don't use -- a quality
  dimension the vegetation doesn't have. Not adopted; v46's balance and
  overgrazing rule stay. (Kept: only the bite that crosses the bare line
  counts as grazing a square bare -- unchanged behaviour with v46's
  thresholds, but a grazer that grazes on below the line no longer sends
  a square straight to fallow.)

- **Hunters were starving among plenty** (v48 diagnostics,
  `tests/hunter_churn.py`): wolves, cougars and foxes died out after
  1.5-2 minutes with their prey still at 1.5-1.7x typical -- not prey
  scarcity, not eating their prey out, not boom and bust. Prey spotted
  them first (prey threat sight 30-35 against hunter sight 20-28), and
  for wolves a kill didn't cover their upkeep (1.1 kills a minute x 50
  energy < 1.2 x 60 burned).
- **Herds are conspicuous** (v49, `HUNT_SCENT_REACH`, `HERD_CONSPICUOUS`):
  a hungry hunter senses herds of 3+ of its prey up to 3 scent cells
  (~180 units) away; lone prey and pairs only close by. Easy to find a
  herd, hard to hunt down a scattered, scarce species. On its own it
  helped grazers (die-outs <= 0.6/h) more than hunters.
- **Prey spot hunters at 22** (v49: sheep, deer, rabbits, bison; voles
  20), about hunter sight, instead of 30-35. Foxes and hawks now last
  4-5 minutes per comeback and are present 86-92% of the time.
- **Wolves and cougars still churn** (comebacks ~2 minutes). Cheaper
  upkeep or bigger meals (tried: metabolism 0.9-1.0, meals 70-100, more
  reserves) helped cougars somewhat but mostly meant more sheep eaten
  (sheep crashes ending in extinction up to 13/24); not adopted.

- **Wolves' life cycle** (v50): breeding cost a wolf 70 of the 100
  energy it needed, leaving it ~25 s from starving and the pup with 35 --
  successful packs bred, then parents and pups starved together. Now a
  pup costs 50 (cooldown 60 s), and extinct wolves stay away 3 minutes
  (prey recover; wolves appear less often but the rest of the ecosystem
  is healthier). Wolf visits still mostly last ~2 minutes, though: wolves
  starve (456 starved vs 21 eaten) with prey still plentiful. Tried, not
  adopted: spotting prey first (sight 32), faster wolves (38), pack kill
  sharing (`PACK_SHARE` 0.5 / 1.0), cheaper upkeep or bigger meals --
  wolves barely changed, sheep paid. Next suspect: which prey wolves can
  actually catch (deer run as fast as wolves).

- **Wolf overhaul** (v51): wolves were starving within ~2 minutes of
  coming back -- too slow to catch deer (both 34), small reserves, and
  breeding that left parents and pups near starving. Now they're built
  like the bear: faster than any prey (40; deer 34, sheep 26), deep
  reserves and slow metabolism (200 energy at 0.8/s: ~4 minutes from
  full), big meals (80), slow breeding (at 180, cost 80, every 2
  minutes), and once full they roam off (`roams_when_full`;
  `ROAM_DISTANCE` 200) to find another flock instead of finishing this
  one. Result: wolf visits last a median 14 minutes (was 2.2); wolves
  present 83%, dying out ~2 times an hour. Sheep and deer settle lower
  (13 and 16, from 18 and 22).

- **Deer stuck at 1-6 on a poor patch** (v53 investigation): seen on the
  Pi and in the simulation -- a few deer at ~40% energy for 5-25
  minutes, breeding and starving in turn, never numerous enough to bring
  wolves back. Not a fawn-starvation trap (only ~19% of deer starve under
  30 s old). Tried a "giving up" rule (marginal value theorem: a hungry
  grazer that stays put and still loses energy over 30 s heads for the
  richest food block it can sense further away; `GIVE_UP_SECS` etc.,
  per-species `gives_up_poor_patch`): for all grazers it hurt sheep, and
  for deer alone it didn't shorten the stuck spells -- food near stuck
  deer is scarce everywhere within reach (0.05-0.18). Left off. Likely
  cause: competition -- voles (~70) and rabbits (~30) forage fastest and
  crop regrowth first, so a crashed deer population can't rebuild.

- **On-screen naturalness** (v53, v54): grazers looking for food keep
  their target for a random 0-1.5 s (`RETARGET_MIN`, `RETARGET_MAX`)
  before looking again, so a herd doesn't all turn at the moment food
  changes. (Before v53 they looked again every think step, ~0.17 s.)
  Voles forming a grid while grazing (v56): measured as pairs of
  grazing voles by offset, voles sat exactly a square apart (across,
  down or diagonally) 4-6x as often as chance, and a third sat within 4
  units of a square's middle (even: 11%). Cause: a hungry grazer headed
  for the middle of the square it picked and, grazing, was pulled to the
  middle; solitary voles had nothing else pulling them. Fix, voles only
  (LOOK `grazes_where_it_enters`): they aim just inside the near side of
  the square (`FORAGE_AIM_*`) and graze about where they came in. Now
  1.5-1.7x a square apart, 6% mid-square. Applied to every grazer it
  cost the badge's herds (more deer/sheep die-outs), so it stays a vole
  trait. It also made voles better foragers (less walking between
  squares), so they got a stronger nerf: metabolism 1.625 -> 1.8 (Pi:
  average 73 -> 64; rabbits and deer gain); the badge keeps 1.7.

- **Cougars as ambushers** (v65). Before: about 80% of their time
  ambling, every chase a ~1 s lunge (both sides spotted each other at
  ~22 units), mostly on bison; a kill (60) every ~88 s against a burn of
  1.1/s, so most starved -- median life 68 s, half never killed,
  newborns started with 35 energy; ~80 new cougars an hour for ~1.8
  alive, 16 die-outs an hour. Now (LOOK `stalks`, `rests_after_kill`,
  `shadows_prey_when_full`; world `STALK_*`, `POUNCE_*`, `REST_*`,
  `SHADOW_*`): a hungry cougar that spots prey creeps in at a quarter of
  its top speed, unnoticed until ~10 units (prey see a lying-low cougar
  at 0.45 of their threat_radius), and sprints from 12; after a kill
  that fills it, it rests by it (20 s), then keeps the nearest prey 28-42
  units away while full, and hunts again from there. Balance: deep
  reserves and big meals (max 200, metabolism 1.0, 80 a kill, full at
  150), breeding only near full and at most every 4 minutes, cap 2.
  First try (metabolism 0.6, 100 a kill, cap 3, breeding every 2 min):
  cougars thrived to ~7.7 on the Pi and thinned sheep and deer to half,
  rabbits boomed (tuner loss 16 vs 0.86); a slower cap/breeding helped
  but they still sat at their cap. Dropping sheep from their diet (left
  to wolves) did most: loss 3.0, then 1.84 with metabolism 1.0 and 80 a
  kill. Pi: ~2.7 cougars, median life ~4 min, ~2 die-outs an hour; 17%
  of their time resting, 17% watching a herd, 3% stalking, 4% sprinting;
  39% of sprints kill; prey deer and bison. The badge keeps its own
  cougar sight 20 and cap 4 (shared values there: loss 18 vs 12). Cost:
  deer are fewer (Pi ~14 vs ~22) and die out more on the badge.

- **Cougar fixes** (v66), measured on the Pi (3 seeds x 20 min):
  watching a herd bounced at the band's edges (all-or-nothing steering
  toward / away, aimed at a second-old position): 46 toward/away
  reversals a minute -> 4.4 now that it stands still inside the band
  and walks back in proportionally, tracking the live prey (the gain
  closes 40% of the speed gap per think; more overshot and jittered).
  The band is now 60-85% of its own sight (prey notice a lying-low
  cougar at ~10) instead of 28-42 units -- beyond its sight, so a cougar
  that got hungry while watching had to sniff its way back ("tracking
  prey": 58 of 75 times); now it stalks straight from there (42 of 50).
  Resting is a full stop (was 1.9 units/s). "Alarmed" after a chase was
  a label bug -- a hunter's sprint uses the same alert timer -- now
  "alarmed" means it saw a threat. Territory (LOOK `territorial`,
  `TERRITORY_*`): nearest other cougar, closest 10%, 50 -> 160 units.
  Stalking from the watch spot made them better deer hunters (Pi deer
  14 -> 11, below bison), so metabolism 1.0 -> 1.1 (deer 16); the
  badge keeps 1.0 (1.1 there: loss 12.5 vs 9.8).

- **Prey round a resting cougar** (v67): survivors of a kill dashed in
  tight circles near the resting cougar. Measured (Pi, prey within 40
  as it starts resting): within 12 units they ran fast 62% of the time,
  turning ~150 deg/s; 56 stayed within 25 for 10+ s -- mostly bison.
  Not the herd and not the map edge: hungry grazers kept heading for the
  best grass -- the meadow of the kill -- while fleeing, so flee and food
  pulled them out and back at full speed (and a resting cougar was
  stealthy, noticed only within ~10). Now a resting cougar is in plain
  view, and near one a fleeing grazer doesn't seek food and keeps running
  from where it last saw it (FLEE_MEMORY_MS, FLEE_SAFE x its
  threat_radius); herd-mates alarmed second-hand run from the same spot.
  Stuck 10+ s: 56 -> 11; time within 12 units: 8% -> 0.6% of samples.
  Applied to every hunter it starved prey that see hunters often (Pi
  voles ~60 -> 18, loss 11): so only for a resting hunter. Weakening
  herd cohesion while fleeing was tried too, and didn't help.

- **Nimble foxes** (v68): foxes and hawks circled their prey -- pure
  "steer toward it" with limited acceleration (fox 70 units/s^2 at 33
  units/s: a turning radius of ~15) carries a hunter past a dodging
  vole. Pi: in a chase, foxes headed away from their prey 32% of the
  time (hawks 24%). Now foxes (LOOK `nimble`, `max_force` 140) steer for
  the velocity they want -- straight at the prey, flat out -- which
  cancels their drift: away 13%, >60 deg off 57% -> 20%; hawks keep
  swooping. The circling had been a handicap that kept voles plentiful:
  straight-chasing foxes took Pi voles from ~60 to ~20 and hawks starved.
  Rebalanced: fox metabolism 1.2 -> 1.5, vole metabolism 1.8 -> 1.6 (Pi
  voles ~35, still the most common; tuner loss 1.44 vs 2.16). The badge
  keeps voles at 1.7 and lets them spot hunters from 26 (shared 20):
  loss ~12.9 vs 12.0 before (badge voles ~7, were ~13).

- **Sheep and wolves** (v69). Measured (v68, Pi): all grazers live
  hungry (55-73% of the time below half energy; sheep 65%) -- the world is
  food-limited; wolves cause 45% of sheep deaths (the rest starve). Wolves
  were plentiful for their prey (0.16 per sheep/deer vs fox 0.08, hawk
  0.04), long-lived (median 250 s vs fox 77) on few kills (40 per
  wolf-hour vs fox 171), 2.4 chases a kill, 43% of their time wandering
  -- and nearly solitary: no packmate in sight 74% of the time, groups of
  1.2. Pack cohesion only reached wolves already in sight. Now a wolf with
  no packmate in sight follows its own kind's scent (PACK_SEEK_*): alone
  24% of the time, groups of ~1.9 -- but packs hunted deer down (~16 ->
  4) and wolves rose to 6.3. Slower breeding (only near full, 195, at
  most every 4 min) then gave ~3.3 wolves, deer ~12, sheep ~16 (minutes
  10-40; the first 10 still carry the 10 starting wolves). Pi tuner loss
  1.98 vs 1.44 (deer below bison). Badge: breeding changed nothing (its
  ~2.4 wolves rarely breed) and pack seeking let them wipe out small
  flocks (loss 14.8 vs 12.9), so the badge has it off (13.0).

- **Deer roam to fresh pasture** (v70). Measured (v69, Pi, minutes
  5-30): ~35% of all grass sits in well-grown blocks (>=50% of their
  potential) with no grazer within 100 units; the nearest is a median
  137 units from a deer (90%: 191). A deer from half energy can walk
  ~260 units at its hungry pace, so it's within range. Deer (LOOK
  `seeks_fresh_pasture`, world `PASTURE_*`): when the best grass in
  sight is poor (< 0.3) or missing and it has >= half its energy, it
  sets off for the richest food block 2-3 blocks away (the old give-up
  rule's trip: rich squares only on the way). Setting off only when
  hungry backfired (deer 12.7 -> 7.5: they starved on the way); with
  reserves, deer ~16 vs ~13 (Pi tuner run; 22.8 in a 30-min run),
  above bison again; badge level (13.3 vs 13.0). Letting them pick
  next-door blocks too, or arrive closer, made trips too frequent
  (deer back to ~13, bison at cap 33%) -- dropped.

- **Deer as selective feeders** (v71). Goal: deer prefer rich food,
  are the first to abandon a patch and the first to arrive at one.
  Measured (Pi, 4 seeds x 25 min): in v70 deer were first to arrive
  (1.6x their population share) but left a patch at ~28% full (rabbits
  ~55%, voles ~45%: Jarman-Bell) and grazed no richer than sheep. Their
  trips mostly went to grazed blocks (71% had a grazer within 100 when
  chosen -- the target was simply the richest block), and with stricter
  thresholds alone the "poor grass ahead" trigger hardly fired (trips
  16.9 -> 9.5 per deer-hour; arrivals 1.0x). Now: deer graze_start 0.25
  / graze_stop 0.15 (were 0.12 / 0.03); trips start when nothing rich
  (PASTURE_RICH 0.5) is in sight; and the target is open pasture -- grass
  discounted by the grazers already there (PASTURE_CROWD). Result: deer
  leave at ~66% full (first), arrive first 1.4x (sheep 1.6x), and half
  their trips (49% vs 44%) reach a patch with no resident grazer. Cost:
  selective deer left more grass to bison and boomed (deer 26, bison at
  cap 35%, wolves 8; tuner loss 5.7); metabolism deer 1.8 -> 1.95, bison
  1.7 -> 1.85 gives deer ~18, bison ~17 (loss 4.0 vs v70's 2.3 -- deer
  crashes now usually end in extinction). The badge keeps 1.8 / 1.7.

- **Wolves per prey, and deer as risk takers** (v72). Measured (v71, Pi,
  4 seeds x 40 min): wolves per sheep/deer 0.42 in the first 10 minutes
  (10 starting wolves) and 0.15 after, against 0.06-0.07 for foxes, hawks
  and cougars; but a wolf needs only 0.6 meals a minute (0.8/s, 80 a
  kill) to a fox's or hawk's 2.25-2.4, so prey can carry many. Now wolves
  start 2 (Pi 6) and burn 1.0/s (0.75 meals a minute): ~0.08 per prey,
  ~1.2x the next hunter. With fewer wolves sheep boomed (~33, past
  rabbits) -- sheep metabolism 1.5 -> 1.7. (Wolf metabolism 0.9 kept
  the ecosystem score but left wolves at 0.15 per prey; 1.2 made them no
  different from the rest.) Goals: deer, the risk takers who leave good
  grazing to look for better, may die out 3 times an hour (others 1.5)
  and have up to 2/3 of their crashes end in extinction (others 1/3) --
  on its own that took v71's Pi loss from 4.0 to 2.2.

- **Deer island-hop** (v73). Wanted: deer arrive in an open area,
  multiply, eat it down below their liking (but not other grazers'), and
  move on -- without crowding others out. Measured (v72, Pi): deer in an
  open, well-grown block mostly passed through (a single deer, ~10 s,
  leaving it 100% full); births barely favoured open areas (1.1x) --
  even on rich grass a deer gained ~1 energy/s (0.1 x 30 - 1.95), so it
  rarely reached breeding condition (80; median energy there ~50).
  Shorter breeding cooldowns, easier breeding, or just faster eating
  either starved the young or boomed deer into the other grazers' food
  (sheep 19 -> 11-15). What worked: deer skim the top of rich squares
  (graze 0.35 -> 0.3, at 0.2/s), so they feed fast while the grass is
  lush and leave the rest for sheep, rabbits and voles; high upkeep
  (2.2) so they fade where it's crowded; breeding only while grazing
  (PASTURE_BREEDING); cap 16 -> 24 (a boom species; at 16 they sat at
  it 30% of the time); trips only from 0.7 energy (at 0.5, 30% of trips
  ended in death; now 2%, 58% reach the target). Result (Pi, minutes
  5-30): deer breed ~2x as often per head (0.41-0.48 vs 0.20-0.23
  births per deer-minute), other grazers keep their numbers (sheep ~20,
  rabbits ~24, voles ~42). Not achieved: births favour open areas only
  1.2x, and deer spread less (7% of grass-bearing blocks vs 13%) and
  share areas more (31% of their time in open areas vs 62%) -- skimming
  lets them coexist. Pi tuner loss 1.74 (v72 2.28); badge 10.6 (12.3).

- **Solitary deer, three bands** (v74). In v73 deer were in the "trap" --
  too hungry to travel (< 0.7), not starving (> 0.4) -- 48% of the time,
  had another deer within 24 units 87% of the time (two deer skimming
  the same squares keep moving on), and bred about as much in shared
  areas as in open ones (1.2x). Now: deer breed only grazing in a food
  block at least PASTURE_BREED_FULL (0.75) of its full growth; one with
  the reserves to travel (0.7) shuns shared ground -- stops grazing when
  it sees another grazer species, and won't start a square with another
  deer within PASTURE_SOLO (18: their sight; at 24 they couldn't see the
  deer they were meant to space from); below 0.7 it grazes wherever it
  can (shunning shared ground from half energy trapped them at ~50: 69%
  of the time in the trap). LOOK: no cohesion or herd pull, alignment
  0.3 (was 1.8), separation 18. Result (Pi, minutes 5-30): births favour
  open areas 1.6x, in the trap 40%, another deer within 24 64%, trips 4x
  as many (63-66% reach the target, 3-6% die); deer ~19-34, other grazers
  keep their numbers. Breeding at 0.6 full boomed deer (~47); at 0.85
  births were too rare. Pi tuner loss 2.53 (v73 1.74: rabbits and hawks
  at cap more); badge 10.5 (10.6).

- **Deer commit to trips** (v75). Measured (v74, Pi): only 1% of trips
  turned back mid-way (fleeing), but 19% ran out of time ~3/4 of the
  way (a fixed 30 s; ~250-unit trips at an 8.5 units/s amble), and
  foraging deer reversed direction on 13% of their moving steps --
  re-picking the best square every second, skimming deer zigzagged.
  Fixes, each measured: trips get 1.5x the expected walk (no more
  timeouts); deer trot on trips (PASTURE_TRIP_SPEED 0.5 of top speed)
  and set off only if they'd arrive with 40% (PASTURE_ARRIVE_ENERGY) --
  walking at 2.2/s upkeep they arrived at a median 29% and 16% starved
  on the way; now 57%, none starve; they don't trip straight back to
  where they came from (PASTURE_NO_RETURN_MS); while foraging they keep
  the square they picked while it's still worth it, and prefer squares
  ahead (FORAGE_AHEAD 0.4). A bug that commitment exposed: a deer kept
  its pre-trip food target and walked back to it on arrival (26-29% of
  trips headed back) -- now cleared when a trip starts, and only targets
  within sight are kept: 7%. Trips: 76% arrive, 4% die (eaten).
  Foraging reversals stay ~13-15% (skimming small meadows). Pi tuner
  loss 2.12 (v74 2.53), badge 10.7 (10.5).

- **Panic, then leave** (v78). Herds still yo-yoed round a cougar resting
  on rich ground: a grazer stopped running at FLEE_SAFE (1.5 x its
  threat_radius of 22 = 33), where it could still see the food by the
  cougar (FOOD_SIGHT: 36), walked back, saw the cougar, ran. Measured
  (Pi, 8 seeds x 22 min): of the prey near a resting cougar, 21% came
  back into its sight 3+ times in one rest; 8 comebacks per rest. Now a
  grazer still panicking after PANIC_MS (2 s; sightings less than
  PANIC_GAP_MS apart are one panic) leaves the area: runs to FLEE_LEAVE
  (2.2) x its threat_radius from the cougar and, for AVOID_MS (10 s)
  after it last saw it, won't pick food or wander that close (herd-mates
  it alarms leave with it). 3+ comebacks: 1%; ~3 per rest. Leaving after
  5 s left fast deer 3-4 loops (1.5-2.5 s each). Avoiding for 20 s and
  leaving to 3x tipped some runs into crashes (Pi tuner loss 2.9 over 5
  seed sets, v77 2.2); this is 2.3 -- within v77's own spread. Deer
  avoid ~0.7% of the time, bison ~2%.

- **Cougars give way** (v79). Separation (30) and the territory push
  (TERRITORY_*) were both switched off exactly when a cougar is full:
  resting zeroes its steering, and watching a herd replaced it with "stay
  in the band round the nearest prey" -- so two full cougars watching one
  herd settled side by side (in a test, 1 unit apart). On the badge 30%
  of the time two cougars were within 40 both were full (resting +
  watching 21%, both watching 9%). Now a full cougar that sees another
  gives way: stops watching and roams, pushed away from it, for
  GIVE_WAY_MS (8 s); it watches only prey at least SHADOW_SPACE (60) from
  any other cougar; and while watching, separation and territory still
  apply. A resting cougar stays put (the other gives way). Pairs within
  40: badge 1.2% -> 0.8% of the time, no both-full parking left; Pi 0.4%
  (rare already: mostly two hunting one herd). Tuner loss Pi 2.5 (v78
  2.4), badge 10.5 (10.2) -- within each one's spread; cougars ~2.8 (Pi),
  ~1.5 (badge) as before.

- **Catches on contact; stubble; starvation fade** (v80). A hunter
  checked for a catch only when it re-planned (every THINK_GROUPS steps,
  6 a second): a hawk covers ~7 units between, its eat radius is 4, so it
  ran over its prey on screen and caught it up to 0.17 s later (in a
  test, 12 of 20 runs). Now between re-plans it also catches its prey if
  their bodies touch as they pass (sum of radii, at most eat_radius;
  CATCH_PASS scales it, 0 = v79). Not display-only: a pass that used to
  end in a miss can now be a catch. Counting every pass within the full
  eat radius raised hawk / wolf kill rates 7-13% and the badge tuner loss
  to 13.3 (v79 10.5); touching bodies keeps kill rates within ~8% of v79
  (loss badge 10.9, Pi 3.0 over 5 seed sets, v79 2.6 -- within the
  spread). Drawing only (render.py): grass under 1/8 full but at least
  GRAZE_MIN shows as STUBBLE, not bare soil (it held 0.8% of the land but
  12.6% of the grazing -- rabbits and voles graze to 0.08-0.1), and a
  creature that starves fades into the ground over STARVE_FADE_MS.

- **No species caps on the Pi** (v81). Measured first (6 seeds x 60
  min): without caps the Pi's populations stay in check -- averages
  hardly change (deer 37 -> 37, rabbits 27 -> 34, bison 14 -> 19, voles
  43 -> 29) -- but booms go higher for a few minutes, then crash (peaks:
  deer 145, rabbits 151, bison 64, hawks 26, wolves 35, cougars 13);
  hunters swing harder (fox / hawk die-outs ~9-10 an hour). At most ~300
  creatures at once (265 with caps); sim step 2.4 ms (1.7). So:
  SPECIES_CAPS (world.py) switches caps off -- 0 in the Pi's new
  platform_balance.py; the badge keeps them, for its frame rate; the
  apex keeps its cap of one -- and the Pi's pool has 1.5x the slots, so a
  full pool never acts as a cap. Retuned on the Pi (tune.py, one pass
  over 18 settings): only rabbit.graze_start 0.22 -> 0.176 helped on the
  tuning seeds (1.33 -> 0.99) and it was worse on three fresh seed sets
  (3.8 vs 2.6 on average), so none kept: the shared values stand. Pi
  tuner loss without caps 2.3 over 4 seed sets (with caps 3.0 over 5 --
  partly the at-cap term, which no longer applies).

- **Leave a parked cougar at once; steady grass shades** (v82). Deer
  still looped round parked cougars. Measured (Pi, 8 seeds x 22 min) by
  the cougar's state: resting by a kill, few prey came back 3+ times (2%)
  but 63% made the one loop the 2 s panic allowed -- 11.5 comebacks per
  resting-cougar-minute; watching a herd (lying low 15-21 off, noticed
  only within ~10), nothing stopped the loop: 10% of nearby prey came
  back 3+ times. Now PANIC_MS 0 (leave on first sight), PANIC_WATCHING 1
  (the same for a watching cougar, once noticed) and AVOID_MS 20 s (a
  rest): comebacks per cougar-minute 3.2 resting, 1.1 watching; 3+: 0%.
  Tuner loss Pi 2.7 (v81 2.4), badge 11.0 (11.0) -- within the spread.
  The badge keeps AVOID_MS 10 s (its own balance): 20 s kept its few,
  slow bison off rich ground too long (die-outs 4.9 vs 1.6 an hour).
  Drawing only: a square's shade changes only once its food is a quarter
  step past the boundary (FOOD_HYSTERESIS; render.py) -- a square being
  grazed is eaten and regrows at once, and half of all shade changes
  flipped straight back within 2 s; now 95% fewer flips.

- **Bison at arm's length** (v84). Bison bunched right on top of each
  other: a bison's nearest herd-mate overlapped it (closer than 6, their
  width) 31% of the time grazing, 33% moving -- separation reached only 8
  and at the grazers' weight 1.6 couldn't hold against the herd's pull,
  nor against the grazing pull to the middle of the square. LOOK:
  separation_radius 14, separation weight 3.0: overlapping 3% / 2%, most
  within 6-24 of a herd-mate, the herd still together (mean distance to
  herd-mates within 40: 15.4 -> 18.8). Spread out, bison share grass less
  and fed better (Pi ~19 -> ~25; tuner loss 2.7 -> 3.6, bison outnumbering
  sheep). Rebalanced: bison metabolism 1.85 -> 2.0 (Pi bison ~19 again;
  loss 2.5 over 5 seed sets, v83 2.3 -- within the spread; 2.1 / 2.3 made
  bison die out more, eat_gain 34 was worse); the badge's own 1.7 -> 1.8
  (badge loss 10.6, v83 11.4).

- **Sheep: close-croppers, safety in numbers** (v85). Sheep sat below
  bison (Pi ~17 vs ~19-25) and died out 1-3 times an hour; measured, 64%
  of sheep deaths were starvation, 36% wolves -- they competed with bison
  for the same short grass (both crop to 0.03; bison start at 0.06,
  sheep waited for 0.15) -- and a third of the time a sheep had no
  flockmate within 20. Now (1) sheep are the only grazer that starts on
  stubble (graze_start 0.05) and get the most from it (eat_gain 45): Pi
  sheep ~25, bison ~14. At 0.05 without the gain they settled on stubble
  that didn't feed them (~8); bison stopping at 0.07 to leave the stubble
  made them explode (~190: grass left at 0.07 regrows fast, and never
  goes fallow). (2) LOOK flock_defense (world.FLOCK_*): alarmed, a sheep
  pulls in to its flock 3x as hard (mean distance to flockmates 12 -> 7),
  and a catch succeeds with chance 1 / (1 + 0.15 x flockmates within 12),
  a dodger safe for 1 s; cohesion / herd 2.4 (1.6 / 1.8). Wolves eat ~40%
  fewer sheep; sheep alone 32% -> 8% of the time. Pi tuner loss 2.5 (v84
  1.9 on the same seeds, within the spread). On the badge sheep outgrew
  its rabbits and voles, which graze the same short grass: its own
  eat_gain 41 keeps sheep ~6-9, above bison (~5); badge loss 12.2 (v84
  10.6; 38: 12.4, sheep die-outs 4 an hour) -- the tighter flock costs
  there too (no grazing niche, flock only: 13.3).

- **Sheep at elbow length** (v86). Calm sheep were bunched too: 37% of
  the time a sheep's nearest flockmate overlapped it (closer than 3.6,
  their width) -- the v85 cohesion of 2.4 overpowered separation 5. Now
  calm sheep keep about half a body apart (separation 9, weight 3.0;
  bison keep a body), and alarmed their separation shrinks to half
  (FLOCK_BUNCH_SEP 0.5), so the flock still packs tight: overlapping 3%
  calm, nearest flockmate mostly 6-10; spacing to flockmates calm 15.8 vs
  alarmed 8.3 (v85 12.2 / 7.2). As with bison, spread out they fed better
  (Pi ~27, rabbits down): eat_gain 45 -> 40 (Pi loss 2.7, v85 2.5); the
  badge's 41 -> 35 (badge 11.9, v85 12.2).

- **Slow-eating sheep** (v87). Measured per grazer (Pi, 8 seeds x 22
  min): a lone grazer empties a square in ~4-5 s (sheep 0.42 -> 0.02 in
  5.1 s; deer skim one in ~1.3 s), groups of 4+ in 2-3 s, and grazers move
  to a new square every 2-6 s; a meadow square regrows only 0.045/s (~13
  s from bare). Sheep crowd squares most (4+ on a square 8% of their
  grazing time; others 0-3%), so a tight flock grazing a square bare and
  moving on together looked frantic. Now sheep eat at half the rate
  (graze_rate 0.1 -> 0.05) and get more per bite (eat_gain 40 -> 60): a
  square lasts a sheep ~7.5 s (4.4), they move on 6.5-8 times a grazing
  minute (14.5). Energy per bite 50 / 55 / 70 left sheep too few / about
  even with bison / booming; Pi loss 3.7 (v86 2.7 -- sheep and wolves
  swing more; causes of sheep deaths unchanged: 56% starved). The badge's
  own eat_gain 35 -> 50 (badge loss 12.7, v86 11.9).

- **Body contact between species** (v88). Animals ran over each other.
  Measured (Pi): ~2.7 overlapping pairs at any moment of ~175 animals,
  2.0 of them within a species (sheep + sheep 1.1: alarmed sheep pile up,
  as intended) and 0.7 across species, nearly all grazer + grazer; hunters
  over animals they don't eat almost never. Now animals of different
  species step aside within CONTACT_REACH (1.2) x the sum of their radii,
  each in proportion to the other's size (radius squared: a vole does
  ~93% of the moving round the bear, deer and sheep about half each); one
  on the move goes round one that's grazing in full. Not between a hunter
  and what it eats, not for "airborne" hawks, not within a species.
  Cross-species overlaps: deep (centres under half the touching distance)
  0.14 -> 0.05 at any moment, halfway 0.28 -> 0.15; brushing contact
  stays (~0.27: grazers barely move, so a mover often brushes past). A
  heavier push (weight 8) or an earlier one (reach 1.6) did no better.
  Tuner loss Pi 3.3 (v87 3.7), badge 13.2 (12.7) -- within the spread.

- **Bodies bump** (v89). v88's steering wasn't enough for fast hunters:
  a wolf covers ~7 units between thinks, more than the touching distance,
  so it still ran over rabbits and voles, the bear over deer. Measured as
  passes over animals they don't eat (swept along each step), per
  hunter-minute: wolf 0.71 (v87) -> 0.67 (v88), bear 1.13 -> 0.78, fox
  0.92 -> 0.63, cougar 0.79 -> 0.54. Now physical: after each move, a
  pair of different species whose paths came within CONTACT_BODY (0.9) x
  touching distance is put back at that distance -- sliding past, not
  through -- and loses its closing speed, split as the steering is (by
  size; all to one on the move round one that's grazing), with the same
  exemptions. Passes: wolf 0.09, bear 0.07, fox 0.21, cougar 0.13; deep
  cross-species overlaps 0.01 at any moment (v87 0.14). Costs ~20% of a
  sim step (native on the badge). Tuner loss Pi 2.7 (v88 3.3), badge 12.8
  (13.2).

- **Bumps split by size** (v90). In v89 one on the move took a whole
  bump when it met one that was grazing, so a running wolf that hit a
  grazing vole or rabbit lost all its closing speed -- stopped dead, as at
  a wall: running hunters stopped by a bump 0.40 per hunter-minute (wolf
  into grazing vole / rabbit most). Bumps now always split by size
  (radius squared; steering still goes round grazers): a wolf keeps ~80%
  of its speed and knocks the rabbit aside. Stopped: 0.09 per
  hunter-minute, mostly hunters into animals their size or bigger (fox
  into deer / bison). Tuner loss Pi 2.7 (v89 2.7), badge 14.2 over 5 seed
  sets (v89 13.7 on the same -- within the spread).

- **Steadier sheep; no bumping on the badge** (v91). Sheep boomed and
  crashed (Pi die-outs ~2.7 an hour). A longer breeding cooldown did
  nothing -- 15 or 20 s gave results identical to 10 s: after a birth a
  sheep needs ~30 s of grazing to regain the energy, so the cooldown never
  bound. Costlier births helped a little (cost 60: die-outs ~2.0);
  breeding only when well fed helped most: breed_at 90 of 100, cost 50
  (80 / 40) -- die-outs Pi ~1.8, badge ~1.6 (1.7); sheep ~20-30, above
  bison. Tuner loss Pi 3.0 (v90 2.7), badge 13.4 (13.2), within the
  spread. And the badge's frame rate fell to ~8 at x2: profiled, v89's
  bump made the simulation ~50% more expensive per creature (15.2 vs 10.4
  us per creature-step; off 10.6) -- the badge's own CONTACT_BODY 0 (its
  animals still steer round each other, v88).

- **Badge x2 frame rate** (v92; drawing only). The badge ran x2 at ~9
  fps, its other zoom levels acceptably. Counting drawing calls per frame
  (badge settings, on the host): x2 made ~389 rectangles and ~376 colour
  changes, x5 ~74 and ~93 -- pebbles were ~320 of each at x2 (x2 shows the
  most bare squares, 1-3 pebbles each, a colour change per pebble). Now
  pebbles are drawn light ones first, then dark ones (two colour changes
  a frame; same picture, but for a dozen pixels where two overlap), and
  the badge shows them only from x5 (its __init__.py sets
  render.LANDMARK_MIN_ZOOM 2.0): x2 ~65 rectangles, ~52 colour changes --
  no more than x5.

- **Starving grazers stop and eat** (v93). Seeing a hunter, or being
  alarmed by a herd-mate, kept a grazer from grazing until the alarm wore
  off; measured (Pi, 8 seeds x 22 min), 16% of deer, 21% of rabbit and 16%
  of vole starvations came while alarmed on grass they could have eaten.
  Now one below STARVING (15%) of its max energy grazes the grass it's on
  (at least its graze_stop) alarmed or not, at grazing speed and without
  the flee push. Those starvations: ~0; all starvations deer 938 -> 458,
  rabbits 880 -> 490, voles 450 -> 268 -- though more are eaten (rabbits
  1449 -> 2034, voles 1923 -> 2234): eating with a hunter about is a
  gamble. (Hunters already blend fleeing the bear with chasing prey, in
  one steering sum, and eat whatever they reach.) Tuner loss Pi 3.0 (v92
  3.0), badge 14.1 (13.4), within the spread.

- **Hawks on top** (v94; drawing only). Species are drawn in a fixed
  order (small grazers first, apex last); hawks came after the grazers
  but before foxes, wolves, cougars and the bear, so a hawk passing over
  one of those went under it. Now "airborne" species are drawn last, over
  everything on the ground (the followed creature is still redrawn on
  top, with its ring).

- **Fertile bare ground** (v95; drawing only). All bare ground was
  SOIL, so a meadow grazed out or lying fallow looked like the barren land
  around it. Now bare ground whose cap reaches GRAZE_MIN (meadows, lush
  patches -- it will regrow) is FERTILE_SOIL, a warmer brown; barren ground
  keeps SOIL. Also fixed: when the shade table is first built every square
  is computed from scratch (all started as soil, and hysteresis kept a
  bare square there until it regrew). Badge x2: ~14 more rectangles a
  frame (61 -> 75).

## Scorecards

v93 (starving grazers stop and eat): Pi 10 of 14 on seeds 1-6 and 9 of
14 on seeds 7-12 (v91: 9, 9); badge 7 of 14 (6).

v91 (steadier sheep; no bumping on the badge): Pi 9 of 14 on seeds 1-6
and 9 of 14 on seeds 7-12 (v90: 10, 10; sheep 30 / 18, die-outs 1.8 / 2.2
an hour); badge 6 of 14 (7; sheep 5.0 below bison 6.3 on these seeds).

v90 (bumps split by size): Pi 10 of 14 on seeds 1-6 and 10 of 14 on
seeds 7-12 (v89: 10, 9); badge 7 of 14 (7).

v89 (bodies bump): Pi 10 of 14 on seeds 1-6 and 9 of 14 on seeds 7-12
(v88: 9, 9); badge 7 of 14 (6).

v88 (body contact between species): Pi 9 of 14 on seeds 1-6 and 9 of
14 on seeds 7-12 (v87: 10, 10); badge 6 of 14 (6).

v87 (slow-eating sheep): Pi 10 of 14 on seeds 1-6 and 10 of 14 on
seeds 7-12 (v86: 9, 10), sheep ~20-24 just above bison ~20-22 but dying
out 2.5-3.6 times an hour; badge 6 of 14 (6), sheep 5.1 below bison 6.0
on these seeds (7-8 vs ~6 over the tuner's 72).

v86 (sheep at elbow length): Pi 9 of 14 on seeds 1-6 and 10 of 14 on
seeds 7-12 (v85: 11, 11; sheep ~16, die-outs ~2 an hour -- at eat_gain 42
sheep ~22 but rabbits fall to ~15-21 and 8 / 9 goals: the two share the
short grass); badge 6 of 14 (6), sheep 6.3 above bison 5.5.

v85 (sheep: close-croppers, safety in numbers): Pi 11 of 14 on seeds 1-6
and 11 of 14 on seeds 7-12 (v84: 8, 11), sheep ~20 above bison ~16-18 on
both; badge 6 of 14 (6), sheep 6.2 above bison 5.0.

v84 (bison at arm's length): Pi 8 of 14 on seeds 1-6 and 11 of 14 on
seeds 7-12 (v82: 10, 9; bison 25 and 19 on the two -- v82 19); badge 6 of
14 (6).

v82 (leave parked cougars): Pi 10 of 14 on seeds 1-6 and 9 of 14 on
seeds 7-12 (v81: 9, 10); badge 6 of 14 (v81: 7; with its 10 s avoid,
bison die-outs 1.6 an hour).

v81 (no caps on the Pi): Pi 9 of 14 on seeds 1-6 and 10 of 14 on seeds
7-12 (v80: 11, 9); badge 7 of 14 (unchanged: it keeps its caps).

v80 (catches on contact): Pi 11 of 14 on seeds 1-6 and 9 of 14 on seeds
7-12 (v79: 9, 8); badge 7 of 14 (7).

v79 (cougars give way): Pi 9 of 14 on seeds 1-6 and 8 of 14 on seeds
7-12 (v78: 11, 10 -- the new misses are vole die-outs, sheep crashes and
bear die-outs, none cougar prey; tuner loss unchanged); badge 7 of 14 (7).

v78 (panic, then leave): Pi 11 of 14 on seeds 1-6 and 10 of 14 on
seeds 7-12 (v75: 9, 10); badge 7 of 14 (6).

v75 (deer commit to trips): Pi 9 of 14 on seeds 1-6 and 10 of 14 on
seeds 7-12 (v74: 10, 9); badge 6 of 14 (v74 8: two near misses -- rabbit
booms 1.8x for 2x, 66% smaller-first for 67% -- with deer at 15.5 on these
six seeds; over 72 seeds deer average 11.4 (v74 10.7) and the tuner loss
is 10.7 (10.5), so no badge override).

v74 (solitary deer, three bands): Pi 10 of 14 on seeds 1-6 and 9 of 14
on seeds 7-12 (v73: 11, 10); badge 8 of 14 (as v73).

v73 (deer island-hop): Pi 11 of 14 on seeds 1-6 and 10 of 14 on seeds
7-12 (v72: 11, 11); badge 8 of 14 (v72: 7).

v72 (fewer, hungrier wolves; deer as risk takers in the goals): Pi 11 of
14 on both seed sets (v71 re-scored with the new goals: 10 on seeds
1-6); badge 7 of 14 (v71 re-scored: 8).

v71 (selective deer): Pi 9 of 14 on seeds 1-6 and 9 of 14 on seeds 7-12
(v70: 7 and 7); badge 8 of 14 (v70: 7). (The tuner's loss is worse, 4.0
vs 2.3, mostly from deer crashes ending in extinction: it weighs how
badly goals miss, the scorecard counts how many pass.)

v70 (deer roam to fresh pasture): Pi 7 of 14 on seeds 1-6 (v69: 9) and
7 of 14 on seeds 7-12 (v69: 7). Deer average higher (~15.7 over both
sets vs ~12.4) but swing more: 22 on seeds 1-6 (past rabbits; sheep
16.1, below bison, sheep die-outs 1.6/h), 9.3 on seeds 7-12 (deer
die-outs 1.8/h). Badge 7 of 14 (as v69).

v69 (wolf packs, slower wolf breeding): Pi 9 of 14 on seeds 1-6 (v68:
7) and 7 of 14 on seeds 7-12 (v68: 11): deer (11-13.5) now below bison
(~18, at cap 23-30% of the time) -- packs hunt deer harder. Wolves ~4
(v68 ~5.2). Badge 7 of 14 (as v68).

v68 (nimble foxes): Pi 7 of 14 on seeds 1-6 (v67: 8; hawks present
68% vs 70%, bison 17.5 just over deer 16.0) and 11 of 14 on seeds 7-12
(v67: 9). Badge 7 of 14 (as v67).

v67 (prey round a resting cougar): Pi 8 of 14 on seeds 1-6 (v66: 11)
but 9 of 14 on seeds 7-12 (v66: 8) -- the deer goals (die-outs, booms,
crashes) swing with the seeds; tuner loss 2.16 vs 2.34. Badge 7 of 14
(as v66; loss level over three seed sets, 12.0 vs 11.6).

v66 (cougar fixes): Pi 11 of 14 (best so far: herds boom and crashes
rarely end in extinction now pass too), badge 7 of 14 (as v65).

v65 (stalking, long-lived cougars): Pi 9 of 14, badge 7 of 14 -- the
same goals as v56.

v56: Pi 9 of 14 (best so far: grazer die-outs and size order now pass;
voles 64, rabbits 29, deer 22, sheep 14, bison 11). Badge 7 of 14 on
the official 6 seeds (v55: 8; deer boom 1.9x and die-outs swing a lot
there); on 48 seeds its tuner loss is level with v55.

v55, badge world, with its own balance (sheep sight of hunters 27.5,
cougar sight 20 and cap 4, PREY_POPULOUS 1.25): 8 of 14 goals (shared
values: 7). Sheep die-outs 9.5 -> 3.5 an hour, bison 6.4 -> 4.4, deer
5.3 -> 4.2; crashes ending in extinction sheep 51/79 -> 19/50; herds
now boom; cougars at cap 34% -> 10% of the time. Still missing: grazer
die-outs (2-4 an hour), hunter presence (fox 65%), caps (hawk 38%,
bison 24%), leaving overgrazed land, size order (bison as many as sheep
and deer), crashes. Tuner loss 19.6 -> 13.0 on seeds it wasn't tuned
on. The breeding cooldowns don't matter on the badge: grazers take
longer than that to get back the energy to breed.

v42, Pi world: 6 of 12 goals met -- grazers present, the bear present,
caps, moving off overgrazed land, returning hunters established, the
bear stays rare. Grazers total ~77 (v41: ~42); grazer die-outs 0.5-4 an
hour (v41: 2-8.5); near-peak herds 1.7-3.3x typical. Missing: hunter
presence and die-outs (part of the cycle -- see above), grazer die-outs
(bison 4, sheep 3), herds boom (deer, rabbits 1.7-1.8x), and the size
order (deer 9.0 vs bison 9.5). Saved in `tests/scorecards/`.

v42 values, v43 goals: 6 of 12. Crashes ending in extinction: sheep
12/22, deer 7/13, rabbits 5/11, voles 2/16, bison 12/20 -- only voles
meet goal 8.

v44, Pi world: 4 of 12 goals met, but the behaviour the goals are
about improved a lot: crashes ending in extinction -- sheep 0/1 (v43:
12/22), deer 1/3 (7/13), bison 6/10 (12/20); grazer die-outs 0-1.6 an
hour (0.5-4); near-peak herds 2-3.6x typical. Failing narrowly: rabbit
and bison die-outs (1.6, 1.3), rabbits' herds (2.0x), moving off
overgrazed land (57%: big grazers now stay on thin squares). Failing
clearly: voles at their cap 36% of the time, bison crashes (6/10), the
size order (sheep 29 and deer 19 above rabbits 14), hunter presence
(60-71%), bear die-outs (3.5). Pi world: ~145 creatures (v43: ~78).

v45 (first tuner pass, from v44 with the vole cap raised 24 -> 40):
the tuner kept vole metabolism 1.3 -> 1.625, vole graze_start 0.25 ->
0.2 and fox sight 28 -> 22.4 (loss 7.1 -> 3.8; every other nudge, up or
down, made things clearly worse). Pi world: 5 of 12 goals -- herds now
boom (2.1-4.6x), voles rarely at their cap (2%), crashes ending in
extinction down (sheep 1/11, bison 2/9). Weak spot: rabbits (die-outs
1.6/h, 4 of 7 crashes end in extinction, mostly starving; 18 on
average, just under deer's 21.6 -- the only break in the size order).
Also failing: bison at cap 13%, wolf/cougar presence (54%, 69%), bear
die-outs (4.2/h), moving off overgrazed land (57%). Badge world: 3 of 12.

v46 (second tuner pass, aimed at rabbits): every rabbit nudge (grazing
thresholds, breeding, food energy, grazing rate, full energy) made
things clearly worse -- v45's rabbit settings are a local best. Kept:
fox sight 22.4 -> 20 (loss 3.8 -> 3.0); foxes hunt rabbits and voles.
Pi world: 5 of 12 goals. Rabbit die-outs 1.6 -> 1.1/h, rabbit crashes
ending in extinction 3/8 (v45: 4/7); every grazer at most 1.1 die-outs
an hour. Still failing narrowly: size order (rabbits 19.7 vs deer 22.0),
grazer die-outs (rabbits 1.1), bison at cap 10%, crashes (rabbits 3/8 =
38% vs 33%). Raising the bison cap 8 -> 10 didn't help (still at cap 10%
of the time). Further one-at-a-time nudges are unlikely to gain much.

v46 values, v47 goals (14 in all), Pi world: see
`tests/scorecards/v47_pi.json`.

v49, Pi world: 6 of 14 goals (6 x 60 min; 7 of 14 at 12 x 45). Foxes
and hawks present 86%, 92%; bear die-outs 2.7/h (goal softened to <= 3).
Narrow misses: sheep (die-outs 1.5/h, crashes 4/12, boom 1.7x, below
bison 12.1 vs 14.8), rabbits just below deer (17.5 vs 22.5), bison and
hawks at their caps 19%, 17%. Still: wolves 64% and cougars 75% present,
small grazers never finish patches, moving off overgrazed land.

v50, Pi world: see `tests/scorecards/v50_pi.json` (15 goals: wolves
judged by how long their visits last, not presence).

v51, Pi world: see `tests/scorecards/v51_pi.json`.

## Baseline (v37 values)

Pi world: 5 of 11 goals met. Badge world: 3 of 11. The main gaps:

- **Foxes and hawks vanish in the Pi world** (present 0-1% of the time).
  They die out early and never return: hunters come back only when their
  prey reach 70% of the prey's caps (or 35% while hungry), and the Pi's
  scaled-up caps are far above the actual numbers of rabbits and voles.
  A world rule, measured against caps, now working against goal 3.
- **Wolves and cougars cycle constantly:** 9-13 die-outs per hour. Fewer
  than half of returning wolves get established (27 of 72).
- **Grazer sizes are inverted:** sheep and deer outnumber rabbits and
  voles about 2 to 1.
- **The bear dies out about 6 times an hour,** though it's present 60%
  of the time.
