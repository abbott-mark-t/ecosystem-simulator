# Predator-Prey

A tiny ten-species ecosystem of grazing herds, hunters and a rare apex predator on a patchy, regrowing landscape.

## The food web

| Species | Color | Eats | Behavior |
| --- | --- | --- | --- |
| sheep | white | vegetation | one tight, slow flock that moves as a block |
| deer | orange-brown | vegetation | solitary; fastest runners; roam to fresh pasture |
| rabbit | pink | vegetation | loose, jittery clusters; breed fast |
| vole | khaki | vegetation | solitary, poor lookouts; breed fastest |
| bison | blue-grey | vegetation | huge, slow, very tight herds that barely run |
| fox | gold | rabbit, vole | solitary; quick to turn, chases straight at its prey |
| hawk | cyan | vole, rabbit | very fast; the bear can't catch it |
| wolf | red | sheep, deer | hunts in packs |
| cougar | purple | deer, bison | stalks unseen, pounces from close up; rests, then shadows a herd |
| bear (apex) | magenta | fox, wolf, cougar, bison | only ever one |

Grazers herd with their own kind and mildly avoid other grazer species. A
grazer that finds itself alone heads for its herd, which it can sense
from further away than it can see. Grazers stand on a square and graze it
until the food runs low, and sprint only when a hunter is in view -- or a
herd-mate has spotted one. Hungry hunters follow the scent of their prey
species and stop hunting once full. Most of the map is bare soil; food
grows back only in scattered meadows and lush patches, and a hungry grazer
can smell which way the nearest food lies.

Populations swing a lot and species die out regularly. When one does:

- grazers wander back in (a small herd from the map edge, away from
  their predators) after 30 s;
- hunters stay away until one of their prey species is both plentiful
  (above its starting number) and going hungry (average energy half or
  less) -- and at least a minute (wolves: 3 minutes);
- the bear comes back on its own after 4 minutes.

Returning species always arrive together from one edge of the map, and a
notice says which: "voles are back, from the east".

## Controls

Every control does the same thing in every mode.

| Physical button | Action |
| --- | --- |
| UP / DOWN | zoom in / out (whole world "all" -> x2 -> x5 -> x8: how many times closer than the whole world) |
| LEFT / RIGHT | previous / next species (census order, skipping extinct ones) |
| SELECT | follow on / off |

The gold touch pads above the screen:

| Touch pad | Action |
| --- | --- |
| D-pad (hold) | move the camera -- or, when following an individual, steer it |
| Back pad (round, lower) | next member of the followed species on screen (at x8) |
| Select pad (round, upper) | hide / show all overlays |
| Home pad | debug overlay (fps, timings, memory, wind, shake score, D-pad signals) |
| Menu pad | nothing (it's easy to brush while using the D-pad) |

The round and lozenge pads act on a short tap (touch and release within
about a second).

"Overlays" are the census bar, the follow info panel, the wind compass and
the on-screen notices; hide them to just watch. They come back on their
own when LEFT / RIGHT or SELECT changes what the census bar shows (the
focus species, or follow on/off). The touch D-pad is analog: a lighter touch moves more slowly
(its strength is read straight from the touch chip; the debug overlay's
last line shows each D-pad pad's live signal).

### Follow mode

At x5 and x8, LEFT / RIGHT choose a *focus species*, outlined in the
census row (dimly while follow is off). In the whole-world view and at x2
there's no focus species: LEFT / RIGHT do nothing there, and the census
row marks none (at x2 it outlines every species on screen instead).
SELECT turns follow on / off; what that means depends on the zoom, and
changes as you zoom:

- **x8 -- an individual**: the member nearest the screen center. The
  Back pad cycles through the members on screen (each one gets a turn
  before any repeats). The followed creature is the main character: the
  wind never moves it -- and the touch D-pad drives it ("god mode"), up
  to its full running speed, while an extra outer ring shows it's being
  steered. It still eats, and can still be eaten. The info panel shows its
  name, what it's doing, energy, age, offspring, and kills for hunters.
- **x5 -- the whole species**: the camera glides to keep the
  biggest nearby group centred -- it frames them within the central 70%
  of the screen, so when members drift to opposite sides it commits to
  one group rather than half-showing both -- tracking the nearby group
  rather than jumping across the map. When the group changes (one dies or
  wanders off), the camera eases over to the new framing rather than
  lurching. The touch D-pad overrides the camera while held;
  on release it glides back to the group. The info panel shows how many
  are on screen and, in a few words that change only every few seconds,
  what they're up to: "grazing" when they all are, "mostly grazing",
  "grazing and fleeing" -- or nothing when they're too mixed to sum up.
- **x2 -- everyone**: the camera glides, slowly and heavily, to keep as
  many creatures of every kind on screen as it can; rarer ones count for
  more (each counts 1 / the square root of its species' head count), so a
  hunter or the bear in view outweighs a few extra voles. The census row
  outlines each species on screen (bright while following, dim while
  not); there's no 10-minute turn or "died out" wait. The info panel
  shows how many species are on screen and the three most in view.
  Zooming in to x5 follows the focus species you last chose there.
- **whole-world view**: follow stays on, but there's nothing for the
  camera to do, and no info panel.
- **Deaths**: if the followed individual dies (or the followed species
  dies out), the view stays put for 10 seconds, saying what happened and
  "following a <species> in Ns" (or "following <species> in Ns"), then
  moves on to the next species in census order. LEFT / RIGHT during the
  wait pick one right away.
- **Taking turns**: following a species moves on to the next one (census
  order) after 10 minutes, so one long-lived species doesn't hold the
  view; the camera glides over. Following an individual lasts as long as
  it lives.

The info panel only shows while following (and while overlays are shown).

Also:

- Tilt the badge -- flat on a table or worn on a lanyard, both are detected
  automatically -- to blow a "wind" across the creatures currently on
  screen. Zoomed all the way out it's a mild breeze over the whole world;
  each zoom level in makes it stronger but more local, since it only
  affects what you're looking at. A small compass in the top-right corner
  shows its direction while it's blowing. "Level" is however the badge is
  held when the app starts (and re-set when you move it between table and
  lanyard), so starting the app never starts a wind. The display stays
  upright while the app runs (the badge's automatic upside-down flip is
  switched off, since tilting is a control here)
- Shake the badge (side to side works best) to scatter the creatures:
  "shake!" appears at the top, at least half of them (more for a harder
  shake) bolt off in random directions at full speed, and their state
  reads "scattered" for a few seconds before they settle back down

The app starts in the whole-world view (x2, x5 and x8 are the zoomed levels: how many times closer than the whole world).

## Notes

The status bar is a census: a colored dot and head count per species, in
the order of the table above (extinct species are greyed out; the one
in focus is outlined -- at x2, every species on screen). Their names are
shown underneath for the first 10 seconds and whenever the debug overlay
is on.

Grass grazed nearly bare, still feeding rabbits and voles, shows as a
faintly green stubble, a shade apart from the bare soil around it. Bare
ground that will grow back -- a meadow grazed out, or lying fallow after
overgrazing -- is a warmer brown than barren ground. At
x5 and x8, bare soil is dotted with small pebbles, so camera movement
stays visible when there's little vegetation in view (not at x2: there
they were most of the drawing, and it ran at ~9 fps).

Overgrazing: a meadow square grazed bare again before it has regrown
(to 30% of its full growth) lies fallow -- it stays bare soil -- for
about a minute, then regrows. Well-fed grazers leave unrecovered
squares alone and move on to fresh grass; hungry ones (under half
energy) crop whatever is there. Looking for food, hungry grazers walk
faster than their calm amble -- quickest for the smallest (voles
scurry), slowest for bison -- so small grazers reach fresh grass first,
which is why they're the most common. They can spot good squares from
twice as far as they see other animals. So a crowded area strips its
meadows and the herds have to disperse.

Creature states shown in the info panel -- grazers: grazing, seeking
food, joining herd, wandering, alarmed, fleeing; hunters: wandering,
tracking prey, chasing, full, alarmed, fleeing (from the bear); cougars
also: stalking, resting (by a kill), watching herd; any: scattered
(after a shake).

Files: `controller.py`, `world.py`, `camera.py`, `species.py`,
`filters.py` and `render.py` are the device-independent core (shared
with other displays); `__init__.py`, `badge_canvas.py`, `badge_input.py`,
`touchchip.py` and `platform_balance.py` are the badge's own. This
folder is generated from the `src/` tree (`python3 src/build.py badge`)
-- edit there, then rebuild. The settings below are module constants
near the top of each file.

## Configuring the world

How the ecosystem behaves: the land, the species and their rules. The
shared values are tuned for the Pi's bigger world; the badge overrides a
few in `platform_balance.py` (below). In the `src/` tree,
`src/tuning/balance_ranges.py` gives each tunable setting a sensible
range and cross-checks (e.g. a species must be able to afford to breed),
and `tests/test_species_rules.py` checks the values against them;
`tests/ecosystem_goals.py` scores a change against the ecosystem's goals
(see `src/ECOSYSTEM.md`).

**Species** (`species.py`), in two tables:

- `LOOK` -- what each species is and how it moves: color, size
  (`radius`), speeds (`max_speed`; calm, grazing and hungry walking pace:
  `safe_speed_factor`, `graze_speed_factor`, `forage_speed_factor`),
  grazers' sight (`perception_radius`), spacing (`separation_radius`),
  the food web (`diet`), herding and hunting weights (`weights`), how
  long it stays alarmed, how it scatters when shaken (`perturbed`), and
  traits: wolves hunt as a `pack` and wander off when full
  (`roams_when_full`), voles graze where they come into a square
  (`grazes_where_it_enters`), cougars stalk (`stalks`), rest by a kill
  (`rests_after_kill`) and then keep a herd in sight while full
  (`shadows_prey_when_full`), and keep their own territory (`territorial`); foxes are quick to
  turn and chase straight at their prey (`nimble`, and a high
  `max_force`) where hawks swoop round in circles; deer skim the top of
  rich squares, breed only on good pasture and, with nothing rich in
  sight, set off for open pasture further away (`seeks_fresh_pasture`). Each species is a grazer or hunter template
  plus its differences. These are locked by `tests/look_snapshot.json`:
  after changing one on purpose and checking it on screen, accept it
  with `tests/test_species_rules.py --accept`.
- `BALANCE` -- the numbers that decide who thrives: starting head count
  (`start`) and most allowed at once (`cap`), how long an extinct
  species stays away (`return_after_ms`), how far hunters spot prey
  (`perception`) and everyone spots danger (`threat_radius`), energy
  (`energy_start`, `energy_max`, `metabolism`, `eat_gain`), grazing
  (`graze_rate`, and `graze_start` / `graze_stop`: how much food a
  square needs before a grazer starts on it, and how low it grazes it
  before moving on), when a hunter is full (`satiated`), and breeding
  (`breed_at`, `breed_cost`, `breed_cooldown_ms`).

**The badge's own balance** (`platform_balance.py`): `BALANCE` and
`WORLD` entries here override the shared ones, only on the badge. (The
Pi has its own too: it runs without species caps, `SPECIES_CAPS` 0; the
badge keeps them, for its frame rate.) Now:
sheep notice hunters from further away (`threat_radius` 27.5) and get
less from close-cropping (`eat_gain` 50; shared 60), cougars
spot prey from less far (`perception` 20), up to 4 may live at once
(shared: 2) and they burn energy a little slower (`metabolism` 1.0),
voles spot hunters from further away (`threat_radius` 26), grazers
that saw a parked cougar keep away for 10 s (`AVOID_MS`; shared: 20 s --
too long for the badge's few bison), animals of different species don't bump
physically (`CONTACT_BODY` 0; shared 0.9: it cost ~50% more simulation
time per creature -- they still steer round each other), lone
wolves don't seek each other (`PACK_SEEK_WEIGHT` 0), bison burn energy
slower (`metabolism` 1.8; shared 2.0),
voles burn energy a little slower (`metabolism` 1.7), and hunters come
back only once their prey is 1.25x its starting number
(`PREY_POPULOUS`). The caps must add up to no more than the creature
slots (`capacity`, 140, in `__init__.py`).

**Vegetation** (`world.py`): the world is a grid of 24-unit squares
(`FOOD_CELL`). `BASE_GROWTH` is the bare ground's (too little to graze);
`MEADOWS`, `LUSH_PATCHES` and `BARREN_PATCHES` are splashed over it, each
as (regrowth per second, how full it grows, one patch per N squares,
radius range in squares). Overgrazing: `FALLOW_SECS` (how long a
re-stripped square lies bare; 0 turns it off), `RECOVERED` (how far it
must regrow first), `GRAZE_START` / `GRAZE_STOP` (what counts as
grazeable and as grazed bare), `HUNGRY` (below this share of energy a
grazer crops unrecovered squares) and `FOOD_SIGHT` (how much further
grazers see food than animals).

**Grazers looking for food** (`world.py`): `PASTURE_RICH`,
`PASTURE_MIN_ENERGY`, `PASTURE_REACH`, `PASTURE_CROWD`, `PASTURE_TRIP_MS`
(when a deer with nothing rich in sight sets off for open pasture it
can't see, how far it looks, how much it avoids blocks others are
grazing, and for how long it travels), `PASTURE_BREEDING` and
`PASTURE_BREED_FULL` (deer breed only while grazing, in a food block at
least that full), `PASTURE_SOLO` (how far apart deer keep while grazing),
`PASTURE_TRIP_SPEED`, `PASTURE_ARRIVE_ENERGY`, `PASTURE_NO_RETURN_MS` (how fast
deer trot on a trip, the energy they must expect to arrive with, and how
long before they may trip back to where they came from), `FORAGE_AHEAD`
(how much foraging deer prefer squares ahead of them), `RETARGET_MIN` /
`RETARGET_MAX` (how long each keeps its target before looking again, so
a herd doesn't all turn at once), `FORAGE_AIM_*` (where a
`grazes_where_it_enters` species aims inside a square), and
`GIVE_UP_*` (leaving a poor patch; off, `GIVE_UP_SECS` 0).

**Hunting** (`world.py`): `HUNT_SCENT_REACH` and `HERD_CONSPICUOUS`
(hunters notice a herd from further away than one animal), `PACK_SHARE`
(pack members sharing a kill; off), `PACK_SEEK_REACH` /
`PACK_SEEK_WEIGHT` (a wolf with no packmate in sight heads for others by
scent), `ROAM_DISTANCE` and `ROAM_WEIGHT`
(how far a full wolf wanders from its last meal).

**Stalking hunters** (`world.py`, for cougars): `STALK_SPEED` (how
slowly one creeps up on prey it has spotted), `STALK_STEALTH` (prey
notice it only within this share of their usual `threat_radius` while
it creeps, rests or watches), `POUNCE_DIST` and `POUNCE_MS` (how close
it gets before sprinting, and how long it keeps sprinting), `REST_MS`
and `REST_SPEED` (lying still by a kill while full), `SHADOW_NEAR`,
`SHADOW_FAR` (how far from the prey it watches while full, as shares of
its own sight: close enough to see it, too far for prey to notice a
lying-low cougar), `SHADOW_SEARCH`, `SHADOW_EVERY_MS`, and
`STARVING` (a grazer below this share of its energy stops and eats the
grass it's on even while alarmed, rather than run on), `CONTACT_REACH` / `CONTACT_WEIGHT` / `CONTACT_BODY` (animals of different
species step aside when about to touch, and bodies that still meet bump
and slide past each other rather than pass through, each in proportion to the other's size; one
on the move goes round one that's grazing; not hawks, not a hunter and
its prey, not within a species), `FLOCK_BUNCH`, `FLOCK_BUNCH_SEP`, `FLOCK_CONFUSE_RADIUS`, `FLOCK_CONFUSE_PER`,
`FLOCK_DODGE_MS` (sheep's safety in numbers: how hard an alarmed sheep
pulls in to its flock and how far its personal space shrinks -- calm,
sheep graze at elbow length -- and how much nearby flockmates confuse a
hunter's catch), `GIVE_WAY_MS` / `SHADOW_SPACE` (a full cougar that sees another gives
way -- roams off for that long -- and watches only prey at least that far
from any other cougar), `TERRITORY_REACH` / `TERRITORY_WEIGHT` (how far, and how firmly, a
territorial cougar keeps away from others, beyond its sight). Prey near
a cougar resting by its kill (in plain view) don't stop for food and
keep running from where they last saw it: `FLEE_MEMORY_MS` (for how
long) and `FLEE_SAFE` (until how far, as a multiple of their
`threat_radius`). One that's still panicking after `PANIC_MS` (0: at
once; sightings less than `PANIC_GAP_MS` apart are one panic) leaves the
area: it runs until `FLEE_LEAVE` (2.2) times its `threat_radius` away and,
for `AVOID_MS` (20 s; the badge: 10 s) after it last saw the cougar, neither seeks food nor
wanders that close to it (herd-mates it alarms leave with it). With
`PANIC_WATCHING` 1 the same goes for a full cougar watching a herd, once
noticed.
A hunter catches its prey if their bodies touch as they pass, even
between its re-plans (`CATCH_PASS` scales that; 0 = only when it
re-plans, as before v80).

**Reintroduction** (`world.py`): each species' `return_after_ms` is the
least time it stays away; a hunter then also waits until one of its prey
species is at least `PREY_POPULOUS` times its starting number with
average energy at most `PREY_HUNGRY` of its maximum. `RETURN_GROUP` is
how many arrive (by role), `RETURN_NEAR_PREY` brings hunters in at the
edge nearest their prey, and `RETURN_AWAY_FROM_PREDATORS` brings grazers
in at the edge point farthest from their predators (0 turns either off).

**World size and simulation** (`__init__.py` `PROFILE`):
`world_width` / `world_height` (720 x 540), `capacity`, and `sim_hz`
(12 steps a second; if the badge can't keep up, the simulation runs in
slow motion rather than dropping frames). If it's slow, lower species'
`cap`s, or raise `THINK_GROUPS` in `world.py` (how many steps each
creature waits between re-planning its steering).

## Configuring the viewer

How you see it and interact with it: zoom, camera movement, drawing and
the badge's controls. Apart from tilt (wind) and shake, which push the
creatures around, none of these change what happens in the world.

**Zoom levels** (`__init__.py` `PROFILE`): `zoom_levels` (2, 5, 8) are
the levels above the whole-world view, as shown in the corner: how many
times closer than the whole world. Follow does something different at
each: at the closest level it follows an individual; at the first level
in -- when there are at least three zoomed levels -- everyone; at the
ones in between the focus species.

**Camera movement** (`camera.py`), in screen widths per second (so it
looks the same on any display):

- Following everyone: `EVERYONE_AIM_EVERY` (how often it looks for a
  better spot), `EVERYONE_STICK` (how much better a spot must be before
  it moves), `EVERYONE_FOCUS` (how much of the screen it tries to fill).
- Following a species: `SPECIES_FOCUS` (the central share of the screen
  it frames a group in), `SPECIES_SEARCH` (how far, in screen sizes, it
  looks for members), `SPECIES_AIM_EVERY`; how it glides there:
  `SPECIES_AIM_SMOOTH`, `SPECIES_SPRING`, `SPECIES_MAX_ACCEL`,
  `SPECIES_MAX_SPEED`.
- `SPECIES_GLIDE`: a calmer glide per zoom level, used by following
  everyone or a species there. Level 1 (the first in) is a Steadicam --
  heavy, slow to change speed or direction. Each entry is (aim
  smoothing, spring, max acceleration, max speed, acceleration ease,
  damping).
- Following an individual: `FOLLOW_EASE` (how tightly it tracks it) and
  `FOLLOW_MAX_SPEED` (how fast it glides to a newly picked one).
- `PAN_SPEED` (the D-pad), `SPECIES_FOLLOW_SECS` (a followed species
  gives way to the next after 10 minutes) and `AUTO_FOLLOW_DELAY` (how
  long the view waits after a death before moving on).

**Drawing** (`render.py`): the pebbles on bare soil
(`LANDMARK_MIN_ZOOM`, the magnification from which they show -- 1 shows
320 world units across -- the badge sets 2.0 in
`__init__.py`, so from x5; `PEBBLES_MIN` / `PEBBLES_MAX`, `PEBBLE_SIZE`,
their colors), the smallest a creature is drawn (`CREATURE_MIN_PER_RADIUS`: it
follows the species' size), creatures smaller than `CIRCLE_MIN_RADIUS` pixels drawn
as squares, `SOIL` / `FERTILE_SOIL` (bare ground that never grows, and bare
ground that will regrow -- grazed out or lying fallow), `STUBBLE` (grass grazed nearly bare
-- under 1/8 full but at least `STUBBLE_MIN` -- that still feeds rabbits
and voles; below it, bare soil), the fade of a creature that starves
(`STARVE_FADE_MS`, `STARVE_FADE_SHRINK`; drawn under the living),
`FOOD_HYSTERESIS` / `STUBBLE_HYSTERESIS` (how far past a step boundary a
square's food must go before its shade changes -- so a square being
grazed doesn't flicker between two shades), how long species names show under the census (`LEGEND_MS`),
how often the species info panel's "mostly grazing" summary may change
(`SUMMARY_*`, `MOSTLY*`), and the colors of the soil, panels and text.
Species' colors are in `species.py` (`LOOK`). In `__init__.py`
`PROFILE`: `start_overlays` (overlays on at start) and `can_drive`
(the D-pad steers a followed individual).

**Tilt and shake** (`filters.py`, `controller.py`): `WIND_DEADZONE` and
`WIND_FULL_TILT` (how much tilt starts and maxes out the wind),
`WIND_WORLD_PER_SEC` (wind strength), `SHAKE_THRESHOLD` (the debug
overlay's "shake" score that triggers a scatter), `SHAKE_COOLDOWN_MS` and
`MIN_PERTURB_FRACTION` (the share of creatures even a gentle shake
scatters).
