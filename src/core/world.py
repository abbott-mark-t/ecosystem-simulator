"""Simulation core: creature pool, food grid, spatial partitioning, and the
per-tick steering/feeding/reproduction update.

Performance structure (this is the badge's main cost):

- Each step is split into "think" and "move". Thinking (neighbor scan,
  steering, eating) is the expensive part, so each creature only thinks
  every THINK_GROUPS steps, round-robin; its steering acceleration is
  cached and reused in between. Moving (integrating velocity/position,
  speed limits, wind, energy) is cheap and runs for everyone every step.
- Hot loops cache everything they touch in locals, walk the spatial grid
  inline (no generators), and are compiled with @micropython.native.

All timers (perturbation, alertness, reproduction cooldown) run on the
simulation's own clock (`World.now_ms`), not wall-clock ticks, so behavior
is identical regardless of frame rate.
"""

import math
import random
from array import array

import micropython

import species as sp

TWO_PI = 6.28318530718

THINK_GROUPS = 2            # each creature re-plans every N sim steps
WALL_MARGIN = 40.0          # world units from an edge where creatures start turning away
WANDER_TURN_RATE = 3.0      # radians/sec of random heading drift for the wander force
GRAZE_MIN = 0.05            # food amount below which a square counts as bare
# Each grazer species has its own graze_start / graze_stop (species.py
# BALANCE); these are the shared reference values -- what counts as a
# grazeable square (food scent, meadows) and as grazed bare (fallow).
# Hysteresis: a grazer settles on a square only with graze_start food on
# it, then keeps grazing until it's down to graze_stop -- so it doesn't
# flicker between grazing and leaving while a nearly bare square regrows.
GRAZE_START = 0.15
GRAZE_STOP = 0.03
# Overgrazing: a meadow square grazed bare (a bite takes it below
# GRAZE_STOP) *again* before it has regrown to RECOVERED of its full
# growth lies fallow -- no regrowth at all -- for about FALLOW_SECS (+/-25%
# per square, so an overgrazed meadow comes back patchily), then regrows
# from bare soil at its usual rate. Grazing a meadow once is harmless;
# herds that keep it cropped short ruin it and have to move on.
# FALLOW_SECS 0 = off.
FALLOW_SECS = 60.0
RECOVERED = 0.3
# ...but only hungry grazers do that: one with at least HUNGRY of its max
# energy won't start on (or head for) a square that hasn't recovered yet,
# and moves on to fresh grass instead. So a well-fed herd rotates its
# pasture, while a crowded, hungry one strips it and has to disperse.
HUNGRY = 0.5
# Giving up on a poor patch (the marginal value theorem), for grazers with
# "gives_up_poor_patch" set (deer): every GIVE_UP_WINDOW seconds, a
# hungry one (under HUNGRY of its max) that
# has stayed within GIVE_UP_MOVED of where it was, yet has less energy
# than it had then (breeding costs left out), gives up on the patch: it
# heads for the richest food block it can sense beyond its own and the
# next ones (up to GIVE_UP_REACH blocks away) for up to GIVE_UP_SECS or
# until it gets there, stopping only for a properly rich square (twice
# its graze_start) well clear of the patch it left. So a small herd
# doesn't starve slowly on a poor meadow. GIVE_UP_SECS 0 = off.
GIVE_UP_SECS = 0.0     # off: tried (v53), it didn't free stuck deer -- see ECOSYSTEM.md
GIVE_UP_WINDOW = 30.0
GIVE_UP_MOVED = 48.0
GIVE_UP_REACH = 4
# (A hungry grazer looking for food walks faster than its calm amble:
# each species' forage_speed_factor, a LOOK setting in species.py.)
# How far a grazer can spot a good square, in multiples of its perception
# radius (beyond that it follows the coarser smell of food).
FOOD_SIGHT = 2.0
# Grazers that seek fresh pasture (LOOK "seeks_fresh_pasture": deer): one
# that sees nothing rich (under PASTURE_RICH) in sight, while it still has
# the reserves for a trip (PASTURE_MIN_ENERGY of its max; setting off
# hungry, they starved on the way -- at half energy 30% of trips ended in
# death, at 0.7 4%), sets off for open pasture 2 to
# PASTURE_REACH food blocks away (FOOD_BLOCK squares each): the block with
# the most grass, discounted by distance and by the grazers already on it
# (each counts PASTURE_CROWD) -- so deer find unclaimed patches rather
# than the richest grazed one (v71: 71% of trips used to go to occupied
# blocks, often with their own herd-mates). It travels for up to
# PASTURE_TRIP_MS, grazing only rich squares on the way. Other grazers
# stay put until a square's grazed out, then move next door.
PASTURE_RICH = 0.5
# ...and they breed only while grazing (on a square rich enough for
# them), so they multiply on fresh pasture, not while scraping by among
# other grazers. 0 = breed anywhere.
PASTURE_BREEDING = 1
# Three bands (v74): they breed only when food is plentiful -- grazing in
# a food block at least PASTURE_BREED_FULL of its full growth -- so they
# don't overbreed an area into a hungry trap; with nothing rich in sight
# and the reserves for it they travel; otherwise they graze and get by.
# Shared ground is unattractive: one with the reserves to travel
# (PASTURE_MIN_ENERGY) that sees another grazer species stops grazing and
# counts the spot as poor, and won't start a square with another of its
# kind within PASTURE_SOLO (below that it grazes wherever it can, to build
# them up: shunning shared ground from half energy trapped them there) --
# they spread out instead of skimming the same squares.
PASTURE_BREED_FULL = 0.75
# Trips (v75): deer trot there at PASTURE_TRIP_SPEED of their top speed,
# and set off only if they'd arrive with at least PASTURE_ARRIVE_ENERGY of
# their max (walking at their hungry pace, a typical trip used ~64
# energy: they arrived at a median 29%, 16% starved on the way, and the
# rest grabbed whatever grass they'd passed -- often heading back).
PASTURE_TRIP_SPEED = 0.5
PASTURE_NO_RETURN_MS = 60000
PASTURE_ARRIVE_ENERGY = 0.4
# Foraging pasture-seekers prefer squares ahead of them (a bonus of up to
# FORAGE_AHEAD, in food units): skimming each square in a moment, they
# used to zigzag back and forth between the best squares in sight.
FORAGE_AHEAD = 0.4
PASTURE_SOLO = 18.0    # (within a deer's sight: it can't space from what it can't see)
PASTURE_MIN_ENERGY = 0.7
PASTURE_CROWD = 1.0
PASTURE_REACH = 3
PASTURE_TRIP_MS = 30000
SEEK_MARGIN = 0.05          # a remote square needs graze_start + this to be worth walking to
GRAZE_INSET = 2.0           # within this of a square's edge, grazers are pushed back in
GRAZE_EDGE = 0.25           # hard stop: this far inside (soft push does the rest)
# A grazer looking for food keeps its target for a random
# RETARGET_MIN..RETARGET_MAX seconds before looking again, so a herd
# doesn't all turn at the same moment when the food changes.
RETARGET_MIN = 0.0
RETARGET_MAX = 1.5
# Species that graze where they enter a square (LOOK
# grazes_where_it_enters: voles) aim not at the middle of the square
# they picked but at a spot just inside its near side:
# FORAGE_AIM_IN_MIN..MAX in from the edge (or corner) they'll come in by,
# give or take FORAGE_AIM_JITTER sideways; and aren't pulled to the
# middle while grazing. So neighbours on next-door squares don't line up
# a square apart. (Other grazers head for, and settle in, the middle.)
FORAGE_AIM_IN_MIN = 3.0
FORAGE_AIM_IN_MAX = 8.0
FORAGE_AIM_JITTER = 4.0
HERD_LONELY = 2             # grazers seeing fewer kin than this seek the herd
HERD_CELL = 60.0            # resolution of the per-species "scent" grid (world units);
                            # creatures sense the 3x3 scent cells around them
# A herd is far more conspicuous than a lone animal: a hungry hunter with
# no prey in sight also senses scent cells up to HUNT_SCENT_REACH cells
# away -- but only those holding at least HERD_CONSPICUOUS of its prey.
# Lone prey and pairs are only sensed close by (the 3x3 cells). So herds
# are easy to find, and a scattered, scarce species is hard to hunt down.
HUNT_SCENT_REACH = 3
HERD_CONSPICUOUS = 3
# Pack hunters (species with "pack" set, e.g. wolves) can share a kill:
# each packmate within PACK_SHARE_RADIUS gets PACK_SHARE of the meal too --
# a deer feeds the whole pack, pups included. 0 = no sharing. Off for now:
# tried at 0.5 and 1.0 (v50), it didn't make wolf visits last longer.
PACK_SHARE = 0.0
PACK_SHARE_RADIUS = 30.0
# Roaming hunters (species with "roams_when_full" set, e.g. wolves): once
# full, they stop hunting and head away from where they last ate -- with
# ROAM_WEIGHT -- until ROAM_DISTANCE away, then go looking for another
# flock (herd scent) when hungry again. So they move on rather than
# finishing off the flock they've been eating from.
ROAM_DISTANCE = 200.0
ROAM_WEIGHT = 1.5
SPEED_EASE = 0.6            # fraction of max_force used to bleed off excess speed
FOOD_STEP_EVERY = 4         # regrow food every N sim steps (it changes slowly)
FOOD_CELL = 24.0            # side of a vegetation square, world units
WIND_MIN = 0.02             # wind magnitude below which it's treated as calm
# Per-creature behavior state, recorded each time a creature thinks (for
# the follow-view debug readout; behavior itself doesn't branch on it).
ST_WANDER, ST_GRAZE, ST_FORAGE, ST_JOIN_HERD, ST_FLEE, ST_ALARMED, \
    ST_CHASE, ST_TRACK, ST_FULL, ST_SCATTER, ST_DRIVEN, \
    ST_STALK, ST_REST, ST_SHADOW = range(14)
STATE_NAMES = ("wandering", "grazing", "seeking food", "joining herd",
               "fleeing", "alarmed", "chasing", "tracking prey", "full",
               "scattered", "driven", "stalking", "resting", "watching herd")

# God mode: how quickly a driven creature's velocity follows the D-pad (1/s).
DRIVE_RESPONSE = 8.0

# Food map generation. Each square has a regrowth rate and a cap it can
# grow back to. Open ground never grows enough to graze (cap below
# GRAZE_MIN), so food lives only in meadows and a few lush patches, each
# splashed as (regrowth/sec, cap, one patch per N squares, radius range
# in squares).
BASE_GROWTH = (0.004, 0.04)
MEADOWS = (0.045, 0.6, 45, 1.0, 2.0)
LUSH_PATCHES = (0.105, 1.0, 170, 1.5, 2.5)
BARREN_PATCHES = (0.0, 0.0, 160, 1.0, 4.0)
FOOD_BLOCK = 4              # food "scent" map resolution, in squares per side
SCENT_REACH = 2             # food scent range, in blocks each way (5x5 blocks)
START_HERD = 6              # prey start in herds of about this size, on food

DIED_EATEN = 1
DIED_STARVED = 2
# Between thinks a hunter catches its prey if their bodies touch as they
# pass (the sum of their radii, at most its eat_radius) (v80): one that
# runs right over its prey catches it there instead of overshooting it on
# screen -- but a near miss stays a miss (counting every pass within the
# full eat_radius caught more, and the badge's small herds died out more
# often). CATCH_PASS scales that touching distance.
CATCH_PASS = 1.0
# Where and when creatures starved, for the renderer's fade (render.
# STARVE_FADE_MS); kept this long.
STARVED_KEEP_MS = 3000
DEATH_NAMES = {DIED_EATEN: "was eaten", DIED_STARVED: "starved"}

# Reintroducing extinct species (see World._reintroduce). Grazers and the
# apex return after their species' return_after_ms; hunters additionally
# wait until their prey are booming or the land is overgrazed.
RETURN_GROUP = {sp.GRAZER: 4, sp.HUNTER: 2, sp.APEX: 1}
# An extinct hunter comes back when one of its prey species is populous
# and hungry: at least PREY_POPULOUS times its starting number (which is
# scaled to the world's size, so this works the same in any world) and
# with average energy at most PREY_HUNGRY of its maximum.
PREY_POPULOUS = 1.0
PREY_HUNGRY = 0.5
# Returning hunters arrive from the map edge nearest a member of that prey
# species (the bear: of anything it eats), in line with it -- they've
# followed the herds in -- rather than from a random edge, possibly far
# across the map. 0 = random edge.
RETURN_NEAR_PREY = 1
# ...and returning grazers arrive at whichever of a few candidate points
# along the map edges is farthest from any of their predators, rather
# than at a random one (where a small returning herd can be eaten at
# once). 0 = random edge.
RETURN_AWAY_FROM_PREDATORS = 1
RETURN_CANDIDATES = 12
REINTRODUCE_CHECK_MS = 1000
# Per-species caps (species.py "cap"): at its cap a species doesn't breed.
# 0 = no caps (the apex keeps its cap of one): food and predators alone
# limit numbers -- booms go higher, then crash (the Pi, since v81; the
# badge keeps them, for its frame rate).
SPECIES_CAPS = 1

# Around a hunter resting by its kill (in plain view, not moving), a
# fleeing grazer doesn't look for food, and keeps running from where it
# last saw it -- for up to FLEE_MEMORY_MS after losing sight of it, until
# it's FLEE_SAFE times its threat_radius away -- rather than turning back
# at once; herd-mates alarmed second-hand run from the same spot. Hungry
# bison used to dash back and forth at full speed round a cougar resting
# on their meadow, torn between fleeing and the grass. (Applied to every
# hunter, it starved prey that see hunters often: Pi voles 60 -> 18.)
FLEE_MEMORY_MS = 4000
FLEE_SAFE = 1.5
# ...but at FLEE_SAFE it can still see the food by the hunter (FOOD_SIGHT),
# so it went back, saw the hunter, ran: a herd yo-yoing round a resting
# cougar for its whole rest. So: after PANIC_MS of running from a resting
# hunter (sightings less than PANIC_GAP_MS apart count as one panic), a
# grazer leaves the area -- runs until FLEE_LEAVE times its threat_radius
# from it -- and for AVOID_MS after it last saw it won't pick food that
# close to it, nor wander back in (it's pushed out as by flight memory).
# Herd-mates alarmed by it leave with it. (v82: PANIC_MS 0 -- it leaves on
# first sight -- and AVOID_MS 20 s, a cougar's rest: with a 2 s panic most
# prey still made one loop, 11 comebacks per resting-cougar-minute; now
# ~3.)
PANIC_MS = 0
# A grazer about to starve anyway -- below STARVING of its max energy --
# stops and eats grass it's on (at least its graze_stop) even while alarmed
# or with a hunter in sight, rather than run on (v93): a sixth to a fifth
# of deer, rabbit and vole starvations came while fleeing over grass they
# could have eaten. (Hunters already blend fleeing the bear with chasing
# prey, and eat what they reach.)
STARVING = 0.15
# ...and the same for a full cougar watching a herd, once noticed (v82):
# lying low 15-21 units off, it's noticed only within ~10, so a grazer
# that drifted close saw it, ran, calmed down and drifted back -- 10% of
# the prey near a watching cougar came back 3+ times. 0 = resting only.
PANIC_WATCHING = 1
PANIC_GAP_MS = 8000
FLEE_LEAVE = 2.2
AVOID_MS = 20000

# Stalking hunters (LOOK "stalks": cougars). One that spots prey creeps
# toward it at STALK_SPEED of its top speed, and prey notice it only
# within STALK_STEALTH of their usual threat_radius (likewise while it
# watches a herd: it's lying low; resting by a kill it's in plain view). Within POUNCE_DIST it
# sprints, and keeps at it for POUNCE_MS even if the prey pulls away.
STALK_SPEED = 0.25
STALK_STEALTH = 0.45
POUNCE_DIST = 12.0
POUNCE_MS = 2500
# After a kill that fills it, a "rests_after_kill" hunter lies still by
# it for up to REST_MS (while it's still full)
# (REST_SPEED of its top speed: 0 = a full stop). Then, while still full,
# a "shadows_prey_when_full" one keeps the nearest prey within
# SHADOW_SEARCH in sight, between SHADOW_NEAR and SHADOW_FAR of its own
# sight (perception) away -- close enough to see it, too far for prey
# to notice a lying-low hunter (STALK_STEALTH) -- moving with it and
# easing back toward the middle of that band; it picks the nearest prey
# again every SHADOW_EVERY_MS. Once hungry it stalks from right there.
REST_MS = 20000
REST_SPEED = 0.0
SHADOW_NEAR = 0.6
SHADOW_FAR = 0.85
SHADOW_SEARCH = 120.0
SHADOW_EVERY_MS = 1000
# Territorial hunters (LOOK "territorial": cougars) keep away from others
# of their kind beyond sight: a push of TERRITORY_WEIGHT from where the
# herd-scent map (HERD_CELL squares) shows others, up to TERRITORY_REACH
# cells away.
# Safety in numbers (LOOK "flock_defense": sheep, v85). Alarmed, a sheep
# pulls in to its flock FLOCK_BUNCH times as hard (hunger doesn't loosen
# it), so the flock closes up when a hunter shows; and a catch can fail:
# with n flockmates within FLOCK_CONFUSE_RADIUS it succeeds with chance
# 1 / (1 + FLOCK_CONFUSE_PER * n) -- one that dodges can't be caught again
# for FLOCK_DODGE_MS (the hunter overshoots). A straggler has no cover.
FLOCK_BUNCH = 3.0
# ...and its personal space shrinks to FLOCK_BUNCH_SEP of its calm
# separation_radius, so the flock can close up tight; calm, sheep graze
# at elbow length (v86).
FLOCK_BUNCH_SEP = 0.5
FLOCK_CONFUSE_RADIUS = 12.0
FLOCK_CONFUSE_PER = 0.15
FLOCK_DODGE_MS = 1000
# Body contact (v88): animals of different species step aside rather than
# run over each other. Within CONTACT_REACH x the sum of their radii (about
# touching), each is pushed apart -- with weight CONTACT_WEIGHT -- in
# proportion to the other's size (radius squared): a vole does ~93% of the
# moving round the bear, deer and sheep about half each. Not between a
# hunter and what it eats (the chase), not for "airborne" species (hawks),
# not within a species (herds keep their own spacing; alarmed sheep pile up).
# One on the move goes round one that's grazing (which barely moves) in
# full, whatever their sizes: 60% of the overlaps left had a grazer in them.
CONTACT_REACH = 1.2
CONTACT_WEIGHT = 4.0
# ...and steering alone can't stop a fast one: a wolf covers ~7 units
# between thinks, more than the touching distance, so it ran over rabbits
# all the same (v89). So bodies also bump physically: after each move, a
# pair whose paths came within CONTACT_BODY x touching distance (r_a + r_b)
# is put back at that distance -- sliding past each other, not through --
# and loses its closing speed, split by size (radius squared) -- a wolf
# that hits a rabbit keeps ~80% of its speed and knocks the rabbit aside;
# v89 put it all on one on the move round one grazing, and running hunters
# stopped dead against grazing voles (v90). Same exemptions as above.
CONTACT_BODY = 0.9
TERRITORY_REACH = 2
TERRITORY_WEIGHT = 1.2
# Full, a territorial hunter doesn't settle near another of its kind (v79;
# resting by a kill or watching a herd used to switch off both pushes
# above, so two could park side by side): one that sees another while
# full gives way -- stops watching and roams, pushed away from it, for
# GIVE_WAY_MS -- and it picks a herd to watch only among prey at least
# SHADOW_SPACE from any other. While it watches, separation and the
# territory push still apply. (One resting by its kill stays put: the
# other gives way.)
GIVE_WAY_MS = 8000
SHADOW_SPACE = 60.0
# Pack hunters (LOOK "pack": wolves) with no packmate in sight head for
# where the herd-scent map (HERD_CELL squares) shows others of their kind,
# up to PACK_SEEK_REACH cells away, with weight PACK_SEEK_WEIGHT -- so a
# wolf that strays rejoins its pack (or two loners find each other)
# rather than roaming alone.
PACK_SEEK_REACH = 3
PACK_SEEK_WEIGHT = 1.2

# A device's own world rules, if its platform folder has them
# (platform_balance.WORLD = {CONSTANT: value}; see species.py).
try:
    import platform_balance as _pb
    globals().update(_pb.WORLD)
except ImportError:
    pass


class CreaturePool:
    """Fixed-capacity struct-of-arrays store for mobile creatures.

    A free-slot stack gives O(1) spawn/despawn with zero per-tick Python
    object allocation, which matters at population scale on MicroPython's
    GC.
    """

    def __init__(self, capacity):
        self.capacity = capacity
        self.alive = bytearray(capacity)
        self.species = bytearray(capacity)
        self.x = array('f', [0.0] * capacity)
        self.y = array('f', [0.0] * capacity)
        self.vx = array('f', [0.0] * capacity)
        self.vy = array('f', [0.0] * capacity)
        self.ax = array('f', [0.0] * capacity)   # cached steering from last think
        self.ay = array('f', [0.0] * capacity)
        self.heading = array('f', [0.0] * capacity)
        self.energy = array('f', [0.0] * capacity)
        self.graze_cell = array('i', [-1] * capacity)  # food cell being grazed, or -1
        self.state = bytearray(capacity)                # ST_* code from last think
        self.perturb_until = array('i', [0] * capacity)
        self.perturb_strength = array('f', [0.0] * capacity)
        self.alert_until = array('i', [0] * capacity)
        self.fright_until = array('i', [0] * capacity)  # saw a threat itself
        self.cooldown_until = array('i', [0] * capacity)
        # Where and with how much energy each grazer was at the start of
        # its current give-up window, and any trip to better food (see
        # GIVE_UP_SECS).
        self.anchor_x = array('f', [0.0] * capacity)
        self.anchor_y = array('f', [0.0] * capacity)
        self.anchor_e = array('f', [0.0] * capacity)
        self.anchor_t = array('i', [0] * capacity)
        self.migrate_until = array('i', [0] * capacity)
        # Current food target while looking for food, and when to look again.
        self.forage_x = array('f', [0.0] * capacity)
        self.forage_y = array('f', [0.0] * capacity)
        self.retarget_at = array('i', [0] * capacity)
        self.flee_x = array('f', [0.0] * capacity)      # flight memory (grazers)
        self.flee_y = array('f', [0.0] * capacity)
        self.flee_until = array('i', [0] * capacity)
        self.panic_since = array('i', [0] * capacity)   # see PANIC_MS
        self.panic_seen = array('i', [0] * capacity)
        self.avoid_until = array('i', [0] * capacity)
        self.give_way_until = array('i', [0] * capacity)   # see GIVE_WAY_MS
        self.dodge_until = array('i', [0] * capacity)      # see FLOCK_DODGE_MS
        self.rest_until = array('i', [0] * capacity)     # stalking hunters
        self.pounce_until = array('i', [0] * capacity)
        self.migrate_x = array('f', [0.0] * capacity)
        self.migrate_y = array('f', [0.0] * capacity)
        # Slots are reused, so each spawn gets a unique serial number: a
        # holder of (slot, serial) can tell "my creature" from a newborn
        # that took its slot.
        self.serial = array('i', [0] * capacity)
        self._next_serial = 1
        # What people see: each species counts its own members from #1.
        self.number = array('i', [0] * capacity)
        self._next_number = [1] * sp.COUNT
        # Life stats for the follow-view info panel.
        self.born_ms = array('i', [0] * capacity)
        self.kids = array('H', [0] * capacity)
        self.kills = array('H', [0] * capacity)
        # Where each creature last ate (hunters), for roaming when full.
        self.meal_x = array('f', [0.0] * capacity)
        self.chase_j = array('h', [-1] * capacity)       # prey a hunter is closing on
        self.chase_serial = array('i', [0] * capacity)
        self.meal_y = array('f', [0.0] * capacity)
        # One creature can be "watched" (the camera's follow target): its
        # death is recorded here before the slot can be reused.
        self.watch = -1
        self.watch_died = 0   # 0 = alive, else DIED_EATEN / DIED_STARVED
        self.free = list(range(capacity))
        self.count = 0
        self.counts = [0] * sp.COUNT

    def spawn(self, species_id, x, y, energy):
        if not self.free:
            return -1
        i = self.free.pop()
        self.alive[i] = 1
        self.species[i] = species_id
        self.x[i] = x
        self.y[i] = y
        angle = random.random() * TWO_PI
        speed = sp.MAX_SPEED[species_id] * sp.SAFE_SPEED_FACTOR[species_id] * 0.5
        self.vx[i] = math.cos(angle) * speed
        self.vy[i] = math.sin(angle) * speed
        self.ax[i] = 0.0
        self.ay[i] = 0.0
        self.heading[i] = angle
        self.energy[i] = energy
        self.graze_cell[i] = -1
        self.state[i] = 0
        self.perturb_until[i] = 0
        self.perturb_strength[i] = 0.0
        self.alert_until[i] = 0
        self.fright_until[i] = 0
        self.cooldown_until[i] = 0
        self.anchor_x[i] = x
        self.anchor_y[i] = y
        self.anchor_e[i] = energy
        self.anchor_t[i] = -1     # set on its first think
        self.migrate_until[i] = 0
        self.retarget_at[i] = 0
        self.rest_until[i] = 0
        self.pounce_until[i] = 0
        self.flee_until[i] = 0
        self.panic_since[i] = 0
        self.panic_seen[i] = 0
        self.avoid_until[i] = 0
        self.give_way_until[i] = 0
        self.dodge_until[i] = 0
        self.chase_j[i] = -1
        self.forage_x[i] = -1.0
        self.count += 1
        self.serial[i] = self._next_serial
        self._next_serial += 1
        self.number[i] = self._next_number[species_id]
        self._next_number[species_id] += 1
        self.kids[i] = 0
        self.kills[i] = 0
        self.counts[species_id] += 1
        return i

    def kill(self, i, cause=0):
        if self.alive[i]:
            if i == self.watch:
                self.watch = -1
                self.watch_died = cause if cause else 255
            self.alive[i] = 0
            self.free.append(i)
            self.count -= 1
            self.counts[self.species[i]] -= 1


class SpatialGrid:
    """Uniform bucket grid used both to bound neighbor search to O(n*k) and
    to directly implement each creature's limited "sight". Cell size equals
    the largest perception radius, so the 3x3 block of cells around a
    creature always covers everything it can see. Also keeps a coarser
    per-species head count ("scent"), which lonely grazers use to find
    their herd and hungry hunters use to find their prey."""

    def __init__(self, world_w, world_h, cell_size, capacity):
        self.cell_size = cell_size
        self.inv_cell = 1.0 / cell_size
        self.cols = max(1, int(world_w // cell_size) + 1)
        self.rows = max(1, int(world_h // cell_size) + 1)
        n = self.cols * self.rows
        self.bucket_head = array('i', [-1] * n)
        self.next_in_bucket = array('i', [-1] * capacity)
        self.hcols = max(1, int(world_w // HERD_CELL) + 1)
        self.hrows = max(1, int(world_h // HERD_CELL) + 1)
        self.scent = array('H', [0] * (self.hcols * self.hrows * sp.COUNT))
        # Scent entry each slot currently counts toward (-1: none), so the
        # scent grid is updated per creature instead of cleared each step.
        self.scent_at = array('i', [-1] * capacity)

    def cell_of(self, x, y):
        cx = int(x * self.inv_cell)
        cy = int(y * self.inv_cell)
        if cx < 0:
            cx = 0
        elif cx >= self.cols:
            cx = self.cols - 1
        if cy < 0:
            cy = 0
        elif cy >= self.rows:
            cy = self.rows - 1
        return cx, cy

    @micropython.native
    def rebuild(self, pool):
        head = self.bucket_head
        n = len(head)
        for i in range(n):
            head[i] = -1
        scent = self.scent
        scent_at = self.scent_at
        hinv = 1.0 / HERD_CELL
        hcols = self.hcols
        nsp = sp.COUNT
        nxt = self.next_in_bucket
        cols = self.cols
        rows = self.rows
        inv = self.inv_cell
        alive = pool.alive
        species = pool.species
        xs = pool.x
        ys = pool.y
        for i in range(pool.capacity):
            if not alive[i]:
                k = scent_at[i]
                if k >= 0:          # died (or slot freed) since last rebuild
                    scent[k] -= 1
                    scent_at[i] = -1
                continue
            cx = int(xs[i] * inv)
            cy = int(ys[i] * inv)
            if cx >= cols:
                cx = cols - 1
            if cy >= rows:
                cy = rows - 1
            cell = cy * cols + cx
            nxt[i] = head[cell]
            head[cell] = i
            k = (int(ys[i] * hinv) * hcols + int(xs[i] * hinv)) * nsp + species[i]
            old = scent_at[i]
            if old != k:
                if old >= 0:
                    scent[old] -= 1
                scent[k] += 1
                scent_at[i] = k


class FoodGrid:
    """A coarse grid representing the renewable food resource: each cell has
    a current `amount` and a fixed `fertility` (regrowth rate), with some
    cells fertile, some barren, and the rest at a modest baseline."""

    def __init__(self, world_w, world_h, cell_size):
        self.cell_size = cell_size
        self.inv_cell = 1.0 / cell_size
        self.cols = max(1, int(math.ceil(world_w / cell_size)))
        self.rows = max(1, int(math.ceil(world_h / cell_size)))
        n = self.cols * self.rows
        self.amount = array('f', [0.0] * n)
        self.fertility = array('f', [0.0] * n)
        self.cap = array('f', [0.0] * n)
        # Fallow squares: sim time (seconds, self.time) until which they
        # don't regrow.
        self.rest_until = array('f', [0.0] * n)
        # 1 while a square that was grazed bare hasn't recovered yet.
        self.grazed_out = array('B', [0] * n)
        self.time = 0.0
        self.max_amount = 1.0
        self.version = 0  # bumped whenever amounts regrow, for render caching
        # Coarse total-food-per-block map, refreshed on regrowth: lets a
        # hungry prey smell which way food lies beyond its sight.
        self.bcols = (self.cols + FOOD_BLOCK - 1) // FOOD_BLOCK
        self.brows = (self.rows + FOOD_BLOCK - 1) // FOOD_BLOCK
        self.block_food = array('f', [0.0] * (self.bcols * self.brows))
        self.block_best = array('i', [0] * (self.bcols * self.brows))  # richest square
        self.block_best_amt = array('f', [0.0] * (self.bcols * self.brows))
        self.block_of = array('H', [0] * n)
        for gy in range(self.rows):
            for gx in range(self.cols):
                self.block_of[gy * self.cols + gx] = (gy // FOOD_BLOCK) * self.bcols + gx // FOOD_BLOCK
        self._generate()
        # Total food capacity of grazeable squares, for the "how overgrazed
        # is the land" measure (fullness = current / capacity).
        self.graze_capacity = 0.0
        for i in range(n):
            if self.cap[i] >= GRAZE_MIN:
                self.graze_capacity += self.cap[i]
        self.fullness = 1.0
        self.step(0.0)

    def _generate(self):
        cols, rows = self.cols, self.rows
        # Most ground is bare and regrows very slowly; food is concentrated
        # in scattered meadows and a few lush patches.
        base_rate, base_cap = BASE_GROWTH
        for i in range(cols * rows):
            self.fertility[i] = base_rate
            self.cap[i] = base_cap
            self.amount[i] = random.random() * base_cap

        def splash(rate, cap, count, radius_lo, radius_hi):
            for _ in range(count):
                ccx = random.uniform(0, cols)
                ccy = random.uniform(0, rows)
                radius = random.uniform(radius_lo, radius_hi)
                r2 = radius * radius
                x0 = max(0, int(ccx - radius))
                x1 = min(cols, int(ccx + radius) + 1)
                y0 = max(0, int(ccy - radius))
                y1 = min(rows, int(ccy + radius) + 1)
                for gy in range(y0, y1):
                    for gx in range(x0, x1):
                        dx = gx - ccx
                        dy = gy - ccy
                        if dx * dx + dy * dy <= r2:
                            idx = gy * cols + gx
                            self.fertility[idx] = rate
                            self.cap[idx] = cap
                            self.amount[idx] = cap * random.uniform(0.6, 1.0)

        n = cols * rows
        for rate, cap, per, r_lo, r_hi in (MEADOWS, LUSH_PATCHES, BARREN_PATCHES):
            splash(rate, cap, max(2, n // per), r_lo, r_hi)

    @micropython.native
    def step(self, dt):
        amount = self.amount
        fert = self.fertility
        caps = self.cap
        blocks = self.block_food
        block_of = self.block_of
        best = self.block_best
        best_amt = self.block_best_amt
        rest = self.rest_until
        grazed = self.grazed_out
        self.time += dt
        t = self.time
        for b in range(len(blocks)):
            blocks[b] = 0.0
            best_amt[b] = 0.0
        total = 0.0
        for i in range(len(amount)):
            a = amount[i]
            c = caps[i]
            if a < c and rest[i] <= t:
                a += fert[i] * dt
                if a > c:
                    a = c
                amount[i] = a
            if grazed[i] and a >= c * RECOVERED:
                grazed[i] = 0
            if a >= GRAZE_START:
                b = block_of[i]
                blocks[b] += a
                total += a
                if a > best_amt[b]:
                    best_amt[b] = a
                    best[b] = i
        self.version += 1
        if self.graze_capacity > 0.0:
            self.fullness = total / self.graze_capacity

    def index_of(self, x, y):
        cx = int(x * self.inv_cell)
        cy = int(y * self.inv_cell)
        if cx >= self.cols:
            cx = self.cols - 1
        if cy >= self.rows:
            cy = self.rows - 1
        return cy * self.cols + cx

    @micropython.native
    def best_cell_near(self, x, y, radius, fussy, seek_min, hx=0.0, hy=0.0, ahead=0.0):
        """Most attractive cell within radius (more food, closer is better;
        with `ahead`, squares in the (hx, hy) direction score up to that
        much more),
        as (dx, dy) from (x, y) to the cell center, or None. `fussy`: skip
        squares that haven't recovered from being grazed bare; squares
        with less than `seek_min` food aren't worth the walk."""
        cols, rows, size = self.cols, self.rows, self.cell_size
        amount = self.amount
        grazed = self.grazed_out
        cx = int(x // size)
        cy = int(y // size)
        reach = int(radius // size) + 1
        r2 = radius * radius
        slack = size * size * 0.5
        best = None
        best_score = -1.0
        for gy in range(max(0, cy - reach), min(rows, cy + reach + 1)):
            dy = gy * size + size * 0.5 - y
            for gx in range(max(0, cx - reach), min(cols, cx + reach + 1)):
                a = amount[gy * cols + gx]
                if a < seek_min or (fussy and grazed[gy * cols + gx]):
                    continue
                dx = gx * size + size * 0.5 - x
                d2 = dx * dx + dy * dy
                # Cells partly inside the sight radius still count.
                if d2 > r2 + slack:
                    continue
                score = a - d2 / (r2 * 4.0 + 1.0)
                if ahead > 0.0 and d2 > 1e-6:
                    # Prefer squares ahead (hx, hy: a unit heading).
                    score += ahead * (dx * hx + dy * hy) / math.sqrt(d2)
                if score > best_score:
                    best_score = score
                    best = (dx, dy)
        return best

    @micropython.native
    def scent(self, x, y, least=0.0):
        """(dx, dy) toward the richest square of the most attractive food
        block within SCENT_REACH blocks of (x, y) -- more food and closer
        is better -- or None if there's no food in range at all. With
        `least`, only blocks whose richest square has at least that much
        (a skimmed block still smells of grass a selective grazer can't
        eat)."""
        size = self.cell_size
        span = size * FOOD_BLOCK
        bx = int(x / span)
        by = int(y / span)
        bcols, brows = self.bcols, self.brows
        blocks = self.block_food
        best = 0.0
        best_b = -1
        for gy in range(max(0, by - SCENT_REACH), min(brows, by + SCENT_REACH + 1)):
            ry = gy - by
            for gx in range(max(0, bx - SCENT_REACH), min(bcols, bx + SCENT_REACH + 1)):
                rx = gx - bx
                b = gy * bcols + gx
                f = blocks[b]
                if f > 0.0 and (least <= 0.0 or self.amount[self.block_best[b]] >= least):
                    f = f / (1.0 + 0.5 * (rx * rx + ry * ry))
                    if f > best:
                        best = f
                        best_b = b
        if best_b < 0:
            return None
        idx = self.block_best[best_b]
        return ((idx % self.cols + 0.5) * size - x, (idx // self.cols + 0.5) * size - y)

    @micropython.native
    def far_scent(self, x, y, reach, skip=1):
        """Like scent(), but only blocks more than `skip` away from (x, y)'s
        block (1: at least two away; 0: any but its own), up to `reach`
        blocks: (dx, dy) to the richest square of the most attractive one,
        or None."""
        size = self.cell_size
        span = size * FOOD_BLOCK
        bx = int(x / span)
        by = int(y / span)
        bcols, brows = self.bcols, self.brows
        blocks = self.block_food
        best = 0.0
        best_b = -1
        for gy in range(max(0, by - reach), min(brows, by + reach + 1)):
            ry = gy - by
            for gx in range(max(0, bx - reach), min(bcols, bx + reach + 1)):
                rx = gx - bx
                if -skip <= rx <= skip and -skip <= ry <= skip:
                    continue
                b = gy * bcols + gx
                f = blocks[b]
                if f > 0.0:
                    f = f / (1.0 + 0.25 * (rx * rx + ry * ry))
                    if f > best:
                        best = f
                        best_b = b
        if best_b < 0:
            return None
        idx = self.block_best[best_b]
        return ((idx % self.cols + 0.5) * size - x, (idx // self.cols + 0.5) * size - y)

    def open_pasture(self, x, y, reach, crowd, counts, ax=-1.0, ay=-1.0):
        """Like far_scent (blocks 2 to `reach` away), but each block's grass
        is divided by 1 + `crowd` x its grazers (`counts`, per block), and
        blocks within one of (ax, ay) -- where it last came from -- are
        skipped: (dx, dy) to the richest square of the best open block, or
        None."""
        size = self.cell_size
        span = size * FOOD_BLOCK
        bx = int(x / span)
        by = int(y / span)
        bcols, brows = self.bcols, self.brows
        blocks = self.block_food
        abx = int(ax / span) if ax >= 0.0 else -1
        aby = int(ay / span) if ay >= 0.0 else -1
        best = 0.0
        best_b = -1
        for gy in range(max(0, by - reach), min(brows, by + reach + 1)):
            ry = gy - by
            for gx in range(max(0, bx - reach), min(bcols, bx + reach + 1)):
                rx = gx - bx
                if -1 <= rx <= 1 and -1 <= ry <= 1:
                    continue
                if abx >= 0 and -1 <= gx - abx <= 1 and -1 <= gy - aby <= 1:
                    continue         # where it just came from
                b = gy * bcols + gx
                f = blocks[b]
                if f > 0.0:
                    f = f / (1.0 + 0.25 * (rx * rx + ry * ry)) / (1.0 + crowd * counts[b])
                    if f > best:
                        best = f
                        best_b = b
        if best_b < 0:
            return None
        idx = self.block_best[best_b]
        return ((idx % self.cols + 0.5) * size - x, (idx // self.cols + 0.5) * size - y)

    def good_cells(self):
        return [i for i in range(len(self.amount)) if self.cap[i] >= 0.5]

    def consume(self, idx, amount, sid=-1):
        """Take up to `amount` food from square `idx` (grazed by species
        `sid` -- not used here, but available to anything watching)."""
        available = self.amount[idx]
        taken = available if available < amount else amount
        left = available - taken
        self.amount[idx] = left
        if (left < GRAZE_STOP <= available and FALLOW_SECS > 0.0
                and self.cap[idx] >= GRAZE_START):
            # This bite grazed it bare (only the bite that crosses the line
            # counts, for grazers that graze on below it).
            if self.grazed_out[idx]:
                # Grazed bare again before it recovered: it lies fallow
                # (see FALLOW_SECS). A fixed per-square factor of
                # 0.75..1.25 staggers the regrowth.
                k = 0.75 + 0.5 * ((idx * 2654435761) % 1024) / 1024.0
                self.rest_until[idx] = self.time + FALLOW_SECS * k
            self.grazed_out[idx] = 1
        return taken

    def fallow_count(self, now=None):
        """How many squares are lying fallow right now."""
        t = self.time if now is None else now
        return sum(1 for r in self.rest_until if r > t)


class World:
    def __init__(self, width, height, capacity=140):
        self.width = float(width)
        self.height = float(height)
        self.pool = CreaturePool(capacity)
        self.grid = SpatialGrid(width, height, sp.MAX_PERCEPTION_RADIUS, capacity)
        self.food = FoodGrid(width, height, FOOD_CELL)
        f = self.food
        self.block_cap = array('f', [0.0] * (f.bcols * f.brows))
        for c in range(f.cols * f.rows):
            self.block_cap[f.block_of[c]] += f.cap[c]
        # Wind is a drift (world units/sec at full tilt) applied only to
        # creatures inside wind_bounds -- the part of the world on screen.
        self.wind_x = 0.0
        self.wind_y = 0.0
        self.wind_drift = 0.0
        self.wind_bounds = (0.0, 0.0, self.width, self.height)
        self.wind_immune = -1   # slot of a creature the wind never moves (the followed one)
        # God mode: a creature steered by the touch D-pad (see set_drive).
        self.drive_slot = -1
        self.drive_x = 0.0
        self.drive_y = 0.0
        self.now_ms = 0
        self.starved = []   # [(x, y, species, ms)] recent starvations (STARVED_KEEP_MS)
        self._time_acc = 0.0
        self._gblock = array('H', [0] * (self.food.bcols * self.food.brows))
        self._gblock_step = -1
        self._food_dt = 0.0
        self._step_count = 0
        self._perturb_queue = []
        self._extinct_since = [-1] * sp.COUNT
        self._next_reintroduce_check = 0
        # Most recent reintroduction, for an on-screen notice:
        # (species id, sim time, edge: "north"/"south"/"east"/"west") or None.
        self.last_return = None
        # Hungry grazers' walking speed while looking for food (world
        # units/sec), per species.
        self.forage_cap = [sp.MAX_SPEED[s] * sp.FORAGE_SPEED_FACTOR[s]
                           for s in range(sp.COUNT)]
        # Room sensing, on devices that have it (see set_environment).
        self.light = None
        self.occupied = None

    def set_environment(self, light, occupied):
        """Ambient conditions from the device, each None when unknown:
        `light` 0..1 (dark..bright room), `occupied` True / False (someone
        in the room). Recorded only, for now -- nothing reacts to them yet."""
        self.light = light
        self.occupied = occupied

    def populate(self, counts=None):
        """Spawn each species' starting population (sp.START_POPULATION,
        or `counts` indexed by species id). Grazers start in small herds
        standing on food; hunters anywhere."""
        counts = counts or sp.START_POPULATION
        for sid in sp.MOBILE_IDS:
            n = counts[sid]
            if sp.ROLE_BY_ID[sid] == sp.GRAZER:
                while n > 0:
                    group = min(START_HERD, n)
                    self._spawn_herd(sid, group)
                    n -= group
            else:
                for _ in range(n):
                    self.spawn_random(sid)

    def _spawn_herd(self, sid, n, at_edge=False, toward=None):
        """Spawn `n` of `sid` together: on good food (grazers at the
        start), or at a map edge -- the one nearest `toward` (x, y), in
        line with it, or a random one. Returns the edge's name, if any."""
        good = self.food.good_cells()
        size = self.food.cell_size
        cols = self.food.cols
        m = WALL_MARGIN
        edge = None
        if at_edge and toward is not None:
            tx, ty = toward
            d = {"west": tx, "east": self.width - tx, "north": ty, "south": self.height - ty}
            edge = min(d, key=d.get)
            if edge in ("west", "east"):
                cx = m if edge == "west" else self.width - m
                cy = min(max(ty, m), self.height - m)
            else:
                cx = min(max(tx, m), self.width - m)
                cy = m if edge == "north" else self.height - m
        elif at_edge:
            if random.random() < 0.5:
                edge = "west" if random.random() < 0.5 else "east"
                cx = m if edge == "west" else self.width - m
                cy = random.uniform(m, self.height - m)
            else:
                edge = "north" if random.random() < 0.5 else "south"
                cx = random.uniform(m, self.width - m)
                cy = m if edge == "north" else self.height - m
        elif good:
            idx = random.choice(good)
            cx = (idx % cols + 0.5) * size
            cy = (idx // cols + 0.5) * size
        else:
            cx = random.uniform(m, self.width - m)
            cy = random.uniform(m, self.height - m)
        for _ in range(n):
            x = min(max(cx + random.uniform(-10, 10), 0.0), self.width)
            y = min(max(cy + random.uniform(-10, 10), 0.0), self.height)
            self.spawn_at(sid, x, y)
        return edge

    def set_wind(self, wx, wy, drift, bounds):
        """wx, wy: direction/strength, each -1..1. drift: world units/sec
        at full strength. bounds: (x0, y0, x1, y1) region it applies to."""
        self.wind_x = wx
        self.wind_y = wy
        self.wind_drift = drift
        self.wind_bounds = bounds

    def set_drive(self, slot, x, y):
        """Steer creature `slot` with direction (x, y), each -1..1 -- its
        length is the fraction of the creature's running speed. (0, 0) or
        slot -1 hands it back to its own behavior. A driven creature
        doesn't graze, can still catch prey if it's a hunter, and can still
        be eaten."""
        if slot >= 0 and (x != 0.0 or y != 0.0):
            self.drive_slot = slot
            self.drive_x = x
            self.drive_y = y
        else:
            self.drive_slot = -1

    def is_driven(self, slot):
        return slot >= 0 and slot == self.drive_slot

    def wind_active(self):
        return self.wind_x * self.wind_x + self.wind_y * self.wind_y > WIND_MIN * WIND_MIN

    def request_perturb(self, fraction):
        """Queue a shake-triggered perturbation (0..1 fraction of the
        population), consumed on the next step()."""
        if fraction > 0.0:
            self._perturb_queue.append(min(1.0, fraction))

    def spawn_random(self, species_id):
        m = WALL_MARGIN
        x = random.uniform(m, self.width - m)
        y = random.uniform(m, self.height - m)
        return self.spawn_at(species_id, x, y)

    def spawn_at(self, species_id, x, y):
        # Per-species soft cap: protects frame rate from runaway growth via
        # reproduction, and keeps one species' boom from blocking the
        # other's births.
        if (self.pool.counts[species_id] >= sp.MAX_POPULATION[species_id]
                and (SPECIES_CAPS or sp.ROLE_BY_ID[species_id] == sp.APEX)):
            return -1
        energy = sp.ENERGY[species_id]["start"]
        i = self.pool.spawn(species_id, x, y, energy)
        if i >= 0:
            self.pool.born_ms[i] = self.now_ms
        return i

    def nearest_to(self, x, y, species_filter=None):
        """Expanding ring search over the spatial grid for the alive
        creature nearest (x, y), optionally restricted to one species."""
        grid = self.grid
        pool = self.pool
        cx, cy = grid.cell_of(x, y)
        cols, rows = grid.cols, grid.rows
        max_ring = max(cols, rows)
        best = -1
        best_d2 = None
        for ring in range(max_ring + 1):
            x0, x1 = cx - ring, cx + ring
            y0, y1 = cy - ring, cy + ring
            any_cell = False
            for gy in range(max(0, y0), min(rows, y1 + 1)):
                on_edge_row = gy == y0 or gy == y1
                for gx in range(max(0, x0), min(cols, x1 + 1)):
                    if ring > 0 and not on_edge_row and gx != x0 and gx != x1:
                        continue
                    any_cell = True
                    i = grid.bucket_head[gy * cols + gx]
                    while i != -1:
                        if pool.alive[i] and (species_filter is None or pool.species[i] == species_filter):
                            dx = pool.x[i] - x
                            dy = pool.y[i] - y
                            d2 = dx * dx + dy * dy
                            if best_d2 is None or d2 < best_d2:
                                best_d2 = d2
                                best = i
                        i = grid.next_in_bucket[i]
            if best >= 0:
                # One extra ring beyond the first hit catches a closer
                # diagonal neighbor just outside the hit ring's square.
                if ring > 0:
                    break
            elif not any_cell and ring > 0:
                break
        return best

    def step(self, dt):
        self._time_acc += dt * 1000.0
        whole = int(self._time_acc)
        self.now_ms += whole
        self._time_acc -= whole

        self.grid.rebuild(self.pool)
        self._apply_perturb_queue()
        self._think(self._step_count % THINK_GROUPS, dt * THINK_GROUPS)
        self._move(dt)
        if self._bump_from is not None:
            self._bump(*self._bump_from)
        if self._moved:
            self._catch(self._moved, self.now_ms)
        self._update_energy(dt)

        if self.now_ms >= self._next_reintroduce_check:
            self._next_reintroduce_check = self.now_ms + REINTRODUCE_CHECK_MS
            self._reintroduce()

        self._food_dt += dt
        self._step_count += 1
        if self._step_count % FOOD_STEP_EVERY == 0:
            self.food.step(self._food_dt)
            self._food_dt = 0.0

    def species_energy(self):
        """Mean energy fraction (energy / max) per species id; 0 if none."""
        pool = self.pool
        total = [0.0] * sp.COUNT
        for i in range(pool.capacity):
            if pool.alive[i]:
                k = pool.species[i]
                total[k] += pool.energy[i] / sp.ENERGY[k]["max"]
        counts = pool.counts
        return [total[k] / counts[k] if counts[k] else 0.0 for k in range(sp.COUNT)]

    def prey_populous_and_hungry(self, sid, energy):
        """The first of hunter `sid`'s prey species that is populous and
        hungry (see PREY_POPULOUS), or -1."""
        counts = self.pool.counts
        for prey in sp.DIET_IDS[sid]:
            if (counts[prey] >= PREY_POPULOUS * sp.START_POPULATION[prey]
                    and energy[prey] <= PREY_HUNGRY):
                return prey
        return -1

    def _reintroduce(self):
        """Bring back extinct species, each by its role's rule:

        - grazers: wander back in (a small herd from the map edge) once
          they've been gone for their return_after_ms;
        - hunters: stay away until one of their prey species is populous
          and hungry (more of them than the land can feed -- see
          PREY_POPULOUS), and at least return_after_ms;
        - apex: returns alone after its (long) return_after_ms.
        """
        counts = self.pool.counts
        now = self.now_ms
        energy = None
        for sid in sp.MOBILE_IDS:
            if counts[sid] > 0:
                self._extinct_since[sid] = -1
                continue
            if self._extinct_since[sid] < 0:
                self._extinct_since[sid] = now
                continue
            if now - self._extinct_since[sid] < sp.RETURN_AFTER_MS[sid]:
                continue
            role = sp.ROLE_BY_ID[sid]
            toward = None
            if role == sp.HUNTER:
                if energy is None:
                    energy = self.species_energy()
                prey = self.prey_populous_and_hungry(sid, energy)
                if prey < 0:
                    continue
                if RETURN_NEAR_PREY:
                    toward = self._member_position((prey,))
            elif role == sp.APEX and RETURN_NEAR_PREY:
                toward = self._member_position(sp.DIET_IDS[sid])
            elif role == sp.GRAZER and RETURN_AWAY_FROM_PREDATORS:
                toward = self._safest_edge_point(sp.REVERSE_DIET_IDS[sid])
            self._extinct_since[sid] = -1
            # They arrive together from an edge of the map.
            edge = self._spawn_herd(sid, RETURN_GROUP[role], at_edge=True, toward=toward)
            self.last_return = (sid, now, edge)

    @micropython.native
    def _bump(self, x0, y0):
        """Bodies of different species don't pass through each other
        (CONTACT_BODY): a pair whose paths came that close during this
        move is put back at that distance, sliding past rather than
        through, and loses its closing speed -- split by size."""
        pool = self.pool
        grid = self.grid
        head, nxt = grid.bucket_head, grid.next_in_bucket
        gcols, grows, ginv = grid.cols, grid.rows, grid.inv_cell
        alive, species = pool.alive, pool.species
        xs, ys, vxs, vys = pool.x, pool.y, pool.vx, pool.vy
        graze = pool.graze_cell
        radius, airborne, diet = sp.RADIUS, sp.AIRBORNE, sp.DIET_MASK
        sqrt = math.sqrt
        for i in range(pool.capacity):
            if not alive[i]:
                continue
            si = species[i]
            if airborne[si]:
                continue
            ri = radius[si]
            cx = int(x0[i] * ginv)
            cy = int(y0[i] * ginv)
            for gy in range(max(0, cy - 1), min(grows, cy + 2)):
                for gx in range(max(0, cx - 1), min(gcols, cx + 2)):
                    j = head[gy * gcols + gx]
                    while j != -1:
                        if j > i and alive[j]:
                            sj = species[j]
                            if (sj != si and not airborne[sj] and not (diet[si] >> sj) & 1
                                    and not (diet[sj] >> si) & 1):
                                rj = radius[sj]
                                rr = (ri + rj) * CONTACT_BODY
                                # Relative position (i from j) at the start and end of the move.
                                px = x0[i] - x0[j]
                                py = y0[i] - y0[j]
                                ex = xs[i] - xs[j]
                                ey = ys[i] - ys[j]
                                lim = rr + abs(ex - px) + abs(ey - py)
                                if -lim < px < lim and -lim < py < lim:
                                    mx = ex - px
                                    my = ey - py
                                    L = mx * mx + my * my
                                    u = 0.0 if L < 1e-12 else -(px * mx + py * my) / L
                                    if u < 0.0:
                                        u = 0.0
                                    elif u > 1.0:
                                        u = 1.0
                                    qx = px + mx * u
                                    qy = py + my * u
                                    if qx * qx + qy * qy < rr * rr:
                                        # They touched: where they'd first have met...
                                        if px * px + py * py <= rr * rr or L < 1e-12:
                                            ux = 0.0
                                        else:
                                            # |p + m t| = rr, earliest t in 0..1
                                            b = px * mx + py * my
                                            c = px * px + py * py - rr * rr
                                            disc = b * b - L * c
                                            ux = (-b - sqrt(disc if disc > 0.0 else 0.0)) / L
                                            if ux < 0.0:
                                                ux = 0.0
                                        cxr = px + mx * ux
                                        cyr = py + my * ux
                                        n = sqrt(cxr * cxr + cyr * cyr)
                                        if n < 1e-6:     # dead centre: sideways to the motion
                                            cxr, cyr = (-my, mx) if L > 1e-12 else (1.0, 0.0)
                                            n = sqrt(cxr * cxr + cyr * cyr)
                                        nx = cxr / n
                                        ny = cyr / n
                                        # ...then the rest of the move, minus its closing part
                                        # (slide round), at least rr apart.
                                        rx = mx * (1.0 - ux)
                                        ry = my * (1.0 - ux)
                                        rn = rx * nx + ry * ny
                                        if rn < 0.0:
                                            rx -= rn * nx
                                            ry -= rn * ny
                                        tx = nx * rr + rx
                                        ty = ny * rr + ry
                                        t2 = tx * tx + ty * ty
                                        if t2 < rr * rr:
                                            t = sqrt(t2)
                                            if t > 1e-6:
                                                tx *= rr / t
                                                ty *= rr / t
                                            else:
                                                tx, ty = nx * rr, ny * rr
                                        dx = tx - ex
                                        dy = ty - ey
                                        # By size (radius squared) -- also round a grazer:
                                        # a running wolf that took it all stopped dead
                                        # against a grazing vole, as if at a wall (v90).
                                        wi = rj * rj / (ri * ri + rj * rj)
                                        xs[i] += dx * wi
                                        ys[i] += dy * wi
                                        xs[j] -= dx * (1.0 - wi)
                                        ys[j] -= dy * (1.0 - wi)
                                        # Closing speed goes (no bounce).
                                        vn = (vxs[i] - vxs[j]) * nx + (vys[i] - vys[j]) * ny
                                        if vn < 0.0:
                                            vxs[i] -= vn * nx * wi
                                            vys[i] -= vn * ny * wi
                                            vxs[j] += vn * nx * (1.0 - wi)
                                            vys[j] += vn * ny * (1.0 - wi)
                        j = nxt[j]

    def _caught(self, i, j, now):
        """Does hunter i's catch of prey j succeed? Always, unless j flocks
        for defence (FLOCK_*): then its flockmates may confuse the hunter."""
        pool = self.pool
        sid = pool.species[j]
        if not sp.FLOCK_DEFENSE[sid]:
            return True
        if now < pool.dodge_until[j]:
            return False
        x, y = pool.x[j], pool.y[j]
        r2 = FLOCK_CONFUSE_RADIUS * FLOCK_CONFUSE_RADIUS
        n = 0
        for k in range(pool.capacity):        # rare: only at a catch
            if k != j and pool.alive[k] and pool.species[k] == sid:
                dx = pool.x[k] - x
                dy = pool.y[k] - y
                if dx * dx + dy * dy <= r2:
                    n += 1
        if random.random() * (1.0 + FLOCK_CONFUSE_PER * n) < 1.0:
            return True
        pool.dodge_until[j] = now + FLOCK_DODGE_MS
        return False

    def _eat(self, i, prey_j, now):
        """Hunter i catches and eats prey_j."""
        pool = self.pool
        sid = pool.species[i]
        econf = sp.ENERGY[sid]
        pool.meal_x[i] = pool.x[prey_j]
        pool.meal_y[i] = pool.y[prey_j]
        pool.kill(prey_j, DIED_EATEN)
        pool.kills[i] += 1
        if sp.RESTS[sid]:
            pool.rest_until[i] = now + REST_MS
            pool.pounce_until[i] = 0
        e = pool.energy[i] + econf["eat_gain"]
        emax = econf["max"]
        pool.energy[i] = emax if e > emax else e
        if sp.PACK[sid] and PACK_SHARE > 0.0:
            self._share_kill(i, sid, pool.x[i], pool.y[i], econf["eat_gain"] * PACK_SHARE, emax)

    def _catch(self, moved, now):
        """After a move step: a hunter whose path came within its eat
        radius of its prey's catches it there and then. `moved`: (hunter,
        its x, y and its prey's x, y before the step)."""
        pool = self.pool
        alive = pool.alive
        xs, ys = pool.x, pool.y
        for i, hx, hy, px, py in moved:
            j = pool.chase_j[i]
            if not alive[i] or j < 0 or not alive[j] or pool.serial[j] != pool.chase_serial[i]:
                continue
            # Closest approach of the hunter to the prey over the step
            # (both moving in straight lines).
            x0 = hx - px
            y0 = hy - py
            dx = (xs[i] - xs[j]) - x0
            dy = (ys[i] - ys[j]) - y0
            L = dx * dx + dy * dy
            t = 0.0 if L < 1e-9 else -(x0 * dx + y0 * dy) / L
            if t < 0.0:
                t = 0.0
            elif t > 1.0:
                t = 1.0
            cx = x0 + dx * t
            cy = y0 + dy * t
            er = (sp.RADIUS[pool.species[i]] + sp.RADIUS[pool.species[j]]) * CATCH_PASS
            reach = sp.ENERGY[pool.species[i]]["eat_radius"]
            if er > reach:
                er = reach
            if cx * cx + cy * cy <= er * er and self._caught(i, j, now):
                # Caught where the paths met: the hunter stops there.
                xs[i] = px + (xs[j] - px) * t + cx
                ys[i] = py + (ys[j] - py) * t + cy
                self._eat(i, j, now)
                pool.chase_j[i] = -1

    def _share_kill(self, hunter, sid, x, y, share, emax):
        """Packmates of `hunter` near (x, y) get `share` energy each."""
        pool = self.pool
        r2 = PACK_SHARE_RADIUS * PACK_SHARE_RADIUS
        energies = pool.energy
        for j in range(pool.capacity):
            if j != hunter and pool.alive[j] and pool.species[j] == sid:
                dx = pool.x[j] - x
                dy = pool.y[j] - y
                if dx * dx + dy * dy <= r2:
                    e = energies[j] + share
                    energies[j] = emax if e > emax else e

    def _safest_edge_point(self, threats):
        """Of RETURN_CANDIDATES random points just inside the map edges,
        the one farthest from any living member of species `threats`
        (None if none of them are alive: any edge will do)."""
        pool = self.pool
        hunters = [(pool.x[i], pool.y[i]) for i in range(pool.capacity)
                   if pool.alive[i] and pool.species[i] in threats]
        if not hunters:
            return None
        m = WALL_MARGIN
        best = None
        best_d2 = -1.0
        for _ in range(RETURN_CANDIDATES):
            if random.random() < 0.5:
                x = m if random.random() < 0.5 else self.width - m
                y = random.uniform(m, self.height - m)
            else:
                x = random.uniform(m, self.width - m)
                y = m if random.random() < 0.5 else self.height - m
            d2 = min((x - hx) ** 2 + (y - hy) ** 2 for hx, hy in hunters)
            if d2 > best_d2:
                best, best_d2 = (x, y), d2
        return best

    def _member_position(self, sids):
        """(x, y) of a random living member of any of species `sids`, or
        None."""
        pool = self.pool
        slots = [i for i in range(pool.capacity) if pool.alive[i] and pool.species[i] in sids]
        if not slots:
            return None
        i = random.choice(slots)
        return pool.x[i], pool.y[i]

    def _apply_perturb_queue(self):
        if not self._perturb_queue:
            return
        pool = self.pool
        now = self.now_ms
        for fraction in self._perturb_queue:
            for i in range(pool.capacity):
                if not pool.alive[i]:
                    continue
                if random.random() < fraction:
                    sid = pool.species[i]
                    pool.perturb_until[i] = now + sp.PERTURBED[sid]["duration_ms"]
                    pool.perturb_strength[i] = 1.0
                    # Bolt off in a random direction at full speed; the
                    # boosted wander weight keeps it going that way for a
                    # while before normal behavior blends back in.
                    angle = random.random() * TWO_PI
                    speed = sp.MAX_SPEED[sid] * sp.PERTURBED[sid]["speed_multiplier"]
                    pool.heading[i] = angle
                    pool.vx[i] = math.cos(angle) * speed
                    pool.vy[i] = math.sin(angle) * speed
                    pool.graze_cell[i] = -1
                    pool.state[i] = ST_SCATTER
        self._perturb_queue = []

    @micropython.native
    def _grazer_blocks(self):
        """Grazers per food block (for open_pasture); worked out at most
        once a step, and only when a deer is choosing a trip."""
        if self._gblock_step != self._step_count:
            self._gblock_step = self._step_count
            food, pool = self.food, self.pool
            counts = self._gblock
            for b in range(len(counts)):
                counts[b] = 0
            span = food.cell_size * FOOD_BLOCK
            for i in range(pool.capacity):
                if pool.alive[i] and sp.EATS_FOOD[pool.species[i]]:
                    bx = int(pool.x[i] / span)
                    by = int(pool.y[i] / span)
                    if bx >= food.bcols:
                        bx = food.bcols - 1
                    if by >= food.brows:
                        by = food.brows - 1
                    counts[by * food.bcols + bx] += 1
        return self._gblock

    def _think(self, phase, dt):
        """Plan steering for every THINK_GROUPS-th creature (offset by
        `phase`); `dt` is the time since that creature last thought."""
        pool = self.pool
        grid = self.grid
        food = self.food
        width, height = self.width, self.height
        now = self.now_ms
        rand = random.random
        sqrt = math.sqrt
        cos = math.cos
        sin = math.sin

        alive = pool.alive
        species = pool.species
        xs, ys = pool.x, pool.y
        vxs, vys = pool.vx, pool.vy
        axs, ays = pool.ax, pool.ay
        headings = pool.heading
        energies = pool.energy
        graze_cells = pool.graze_cell
        solo_r2 = PASTURE_SOLO * PASTURE_SOLO
        stealth2 = STALK_STEALTH * STALK_STEALTH
        states = pool.state
        alert_until = pool.alert_until
        fright_until = pool.fright_until
        perturb_until = pool.perturb_until
        perturb_strength = pool.perturb_strength
        migrate_until = pool.migrate_until
        anchor_t = pool.anchor_t
        give_ms = int(GIVE_UP_WINDOW * 1000)

        head = grid.bucket_head
        nxt = grid.next_in_bucket
        scent = grid.scent
        hcols, hrows = grid.hcols, grid.hrows
        hinv = 1.0 / HERD_CELL
        nsp = sp.COUNT
        gcols, grows = grid.cols, grid.rows
        ginv = grid.inv_cell
        grazer_mask = sp.GRAZER_MASK

        food_amount = food.amount
        grazed_out = food.grazed_out
        fcols = food.cols
        fsize = food.cell_size
        finv = food.inv_cell
        frows = food.rows
        wall_hi_x = width - WALL_MARGIN
        wall_hi_y = height - WALL_MARGIN
        inv_margin = 1.0 / WALL_MARGIN
        wander_step = WANDER_TURN_RATE * dt

        for i in range(phase, pool.capacity, THINK_GROUPS):
            if not alive[i]:
                continue
            sid = species[i]
            xi, yi = xs[i], ys[i]
            vxi, vyi = vxs[i], vys[i]

            # --- shake perturbation strength (decays in sim time) ---
            strength = 0.0
            if perturb_strength[i] > 0.0:
                if now < perturb_until[i]:
                    strength = perturb_strength[i]
                else:
                    decay = sp.PERTURBED[sid]["decay_ms"]
                    elapsed = now - perturb_until[i]
                    strength = 1.0 - elapsed / decay if decay > 0 else 0.0
                    if strength < 0.0:
                        strength = 0.0
                    perturb_strength[i] = strength

            if strength > 0.0:
                base = sp.WEIGHTS[sid]
                over = sp.PERTURBED_WEIGHTS[sid]
                w_sep = base[0] + (over[0] - base[0]) * strength
                w_coh = base[1] + (over[1] - base[1]) * strength
                w_align = base[2] + (over[2] - base[2]) * strength
                w_hunt = base[3] + (over[3] - base[3]) * strength
                w_flee = base[4] + (over[4] - base[4]) * strength
                w_wander = base[5] + (over[5] - base[5]) * strength
                w_wall = base[6] + (over[6] - base[6]) * strength
                w_herd = base[7] + (over[7] - base[7]) * strength
                w_avoid = base[8] + (over[8] - base[8]) * strength
            else:
                w_sep, w_coh, w_align, w_hunt, w_flee, w_wander, w_wall, w_herd, w_avoid = sp.WEIGHTS[sid]

            perception = sp.PERCEPTION_RADIUS[sid]
            perception2 = perception * perception
            threat_r = sp.THREAT_RADIUS[sid]
            threat_r2 = threat_r * threat_r
            sight2 = threat_r2 if threat_r2 > perception2 else perception2
            sep_r = sp.SEPARATION_RADIUS[sid]
            if sp.FLOCK_DEFENSE[sid] and now < alert_until[i]:
                sep_r *= FLOCK_BUNCH_SEP   # alarmed: elbow room gives way (FLOCK_*)
            sep_r2 = sep_r * sep_r
            diet_mask = sp.DIET_MASK[sid]
            threat_mask = sp.THREAT_MASK[sid]
            is_grazer = sp.EATS_FOOD[sid]
            migrating = False
            giving_up = GIVE_UP_SECS > 0.0 and sp.GIVES_UP[sid]
            if is_grazer and (giving_up or sp.SEEKS_PASTURE[sid]):
                if now < migrate_until[i]:
                    mx = pool.migrate_x[i] - xi
                    my = pool.migrate_y[i] - yi
                    if mx * mx + my * my < (food.cell_size * 2.0) ** 2:
                        migrate_until[i] = 0          # arrived
                    else:
                        migrating = True
                if giving_up:
                    if anchor_t[i] < 0:
                        anchor_t[i] = now
                    elif now - anchor_t[i] >= give_ms:
                        ex = xi - pool.anchor_x[i]
                        ey = yi - pool.anchor_y[i]
                        if (not migrating and energies[i] < pool.anchor_e[i]
                                and energies[i] < sp.ENERGY[sid]["max"] * HUNGRY
                                and ex * ex + ey * ey < GIVE_UP_MOVED * GIVE_UP_MOVED):
                            t = food.far_scent(xi, yi, GIVE_UP_REACH)
                            if t is not None:
                                migrate_until[i] = now + int(GIVE_UP_SECS * 1000)
                                pool.migrate_x[i] = xi + t[0]
                                pool.migrate_y[i] = yi + t[1]
                                migrating = True
                        pool.anchor_x[i] = xi
                        pool.anchor_y[i] = yi
                        pool.anchor_e[i] = energies[i]
                        anchor_t[i] = now
            avoid_r = sp.AVOID_RADIUS[sid]
            avoid_r2 = avoid_r * avoid_r if w_avoid != 0.0 else 0.0
            r_i = sp.RADIUS[sid]
            ri2 = r_i * r_i
            contact_on = CONTACT_WEIGHT > 0.0 and not sp.AIRBORNE[sid]
            con_x = con_y = 0.0

            sep_x = sep_y = 0.0
            avd_x = avd_y = 0.0
            coh_x = coh_y = 0.0
            align_x = align_y = 0.0
            kin_n = 0
            prey_j = -1
            prey_d2 = perception2 + 1.0
            prey_dx = prey_dy = 0.0
            threat_d2 = threat_r2 + 1.0
            threat_dx = threat_dy = 0.0
            threat_seen = False
            threat_rest = False
            herd_alarm = False
            alarm_j = -1
            others_n = 0
            kin_close = 0

            # --- neighbors: inline walk of the 3x3 grid block ---
            cx = int(xi * ginv)
            cy = int(yi * ginv)
            if cx >= gcols:
                cx = gcols - 1
            if cy >= grows:
                cy = grows - 1
            gx0 = cx - 1 if cx > 0 else 0
            gx1 = cx + 2 if cx + 2 < gcols else gcols
            gy0 = cy - 1 if cy > 0 else 0
            gy1 = cy + 2 if cy + 2 < grows else grows
            for gy in range(gy0, gy1):
                row = gy * gcols
                for gx in range(gx0, gx1):
                    j = head[row + gx]
                    while j != -1:
                        if j != i and alive[j]:
                            dx = xs[j] - xi
                            dy = ys[j] - yi
                            d2 = dx * dx + dy * dy
                            if d2 <= sight2:
                                jsid = species[j]
                                if (contact_on and jsid != sid and not sp.AIRBORNE[jsid]
                                        and not (diet_mask >> jsid) & 1
                                        and not (sp.DIET_MASK[jsid] >> sid) & 1):
                                    # Body contact (CONTACT_*): step aside, by size.
                                    rj = sp.RADIUS[jsid]
                                    rr = (r_i + rj) * CONTACT_REACH
                                    if 1e-6 < d2 < rr * rr:
                                        d = sqrt(d2)
                                        if graze_cells[j] >= 0 and graze_cells[i] < 0:
                                            share = 1.0    # it's grazing (barely moves): go round
                                        else:
                                            share = rj * rj / (ri2 + rj * rj)
                                        f = (1.0 - d / rr) / d * share
                                        con_x -= dx * f
                                        con_y -= dy * f
                                if jsid == sid:
                                    if d2 > perception2:
                                        j = nxt[j]
                                        continue
                                    if fright_until[j] > now:
                                        herd_alarm = True
                                        alarm_j = j
                                    if d2 < solo_r2:
                                        kin_close += 1
                                    if 1e-6 < d2 < sep_r2:
                                        d = sqrt(d2)
                                        f = (1.0 - d / sep_r) / d
                                        sep_x -= dx * f
                                        sep_y -= dy * f
                                    coh_x += dx
                                    coh_y += dy
                                    align_x += vxs[j]
                                    align_y += vys[j]
                                    kin_n += 1
                                elif (diet_mask >> jsid) & 1:
                                    if d2 < prey_d2 and d2 <= perception2:
                                        prey_d2 = d2
                                        prey_j = j
                                        prey_dx = dx
                                        prey_dy = dy
                                elif (threat_mask >> jsid) & 1:
                                    # A stalking or watching hunter is only
                                    # noticed close up (one resting by a
                                    # kill is in plain view).
                                    sj = states[j]
                                    if d2 <= (threat_r2 * stealth2 if (sj == ST_STALK or sj == ST_SHADOW) else threat_r2):
                                        threat_seen = True
                                        if d2 < threat_d2:
                                            threat_d2 = d2
                                            threat_dx = dx
                                            threat_dy = dy
                                            threat_rest = sj == ST_REST or (PANIC_WATCHING and sj == ST_SHADOW)
                                elif (grazer_mask >> jsid) & 1:
                                    if d2 <= perception2:
                                        others_n += 1
                                    if d2 < avoid_r2 and d2 > 1e-6:
                                        # Another grazer species: mild personal space.
                                        d = sqrt(d2)
                                        f = (1.0 - d / avoid_r) / d
                                        avd_x -= dx * f
                                        avd_y -= dy * f
                        j = nxt[j]

            # Alarm spreads through a herd: seeing a herd-mate that has
            # itself spotted a predator puts this one on alert too (it then
            # runs with the herd via alignment). Only first-hand sightings
            # spread, so the alarm dies out once the predator is gone.
            if herd_alarm and threat_mask and alert_until[i] <= now:
                alert_until[i] = now + sp.ALERT_MS[sid] // 2
            flee_until = pool.flee_until
            if (herd_alarm and is_grazer and not threat_seen and alarm_j >= 0
                    and flee_until[alarm_j] > flee_until[i]):
                # Run from where the herd-mate saw it.
                pool.flee_x[i] = pool.flee_x[alarm_j]
                pool.flee_y[i] = pool.flee_y[alarm_j]
                flee_until[i] = flee_until[alarm_j]
                if pool.avoid_until[alarm_j] > pool.avoid_until[i]:
                    pool.avoid_until[i] = pool.avoid_until[alarm_j]   # leave with it

            max_speed = sp.MAX_SPEED[sid]
            ax = ay = 0.0

            # Separation: per-neighbor push falls off linearly to zero at
            # the separation radius; total capped so crowds can't explode.
            if sep_x != 0.0 or sep_y != 0.0:
                m2 = sep_x * sep_x + sep_y * sep_y
                if m2 > 2.25:
                    s = 1.5 / sqrt(m2)
                    sep_x *= s
                    sep_y *= s
                ax += sep_x * w_sep
                ay += sep_y * w_sep
            if avd_x != 0.0 or avd_y != 0.0:
                m2 = avd_x * avd_x + avd_y * avd_y
                if m2 > 1.0:
                    s = 1.0 / sqrt(m2)
                    avd_x *= s
                    avd_y *= s
                ax += avd_x * w_avoid
                ay += avd_y * w_avoid
            if con_x != 0.0 or con_y != 0.0:
                m2 = con_x * con_x + con_y * con_y
                if m2 > 1.0:
                    s = 1.0 / sqrt(m2)
                    con_x *= s
                    con_y *= s
                ax += con_x * CONTACT_WEIGHT
                ay += con_y * CONTACT_WEIGHT

            # Grazing: a calm grazer standing on a square that still has
            # food stays on that square and eats; it ignores flocking and
            # food-seeking until the square runs low or a threat appears.
            graze = -1
            desperate = (sp.EATS_FOOD[sid]
                         and energies[i] < sp.ENERGY[sid]["max"] * STARVING)
            if (sp.EATS_FOOD[sid] and strength < 0.5 and i != self.drive_slot
                    and (desperate or (not threat_seen and now >= alert_until[i]))):
                fx = int(xi * finv)
                fy = int(yi * finv)
                if fx >= fcols:
                    fx = fcols - 1
                if fy >= frows:
                    fy = frows - 1
                idx = fy * fcols + fx
                econf = sp.ENERGY[sid]
                emax = econf["max"]
                # Only one with the reserves to travel shuns shared ground;
                # a hungrier one grazes where it can until it has them.
                seeker = sp.SEEKS_PASTURE[sid] and energies[i] >= emax * PASTURE_MIN_ENERGY
                if seeker and others_n > 0:
                    need = 2.0          # shared ground: move on
                elif graze_cells[i] == idx:
                    need = sp.GRAZE_STOP[sid]
                elif seeker and kin_close > 0:
                    need = 2.0          # another of its kind right here: spread out
                elif migrating:
                    need = sp.GRAZE_START[sid] * 2.0   # on the way: rich squares only
                elif grazed_out[idx] and energies[i] >= emax * HUNGRY:
                    need = 2.0          # not recovered, not hungry: move on
                else:
                    need = sp.GRAZE_START[sid]
                if migrating and food_amount[idx] >= need:
                    gx_ = xi - pool.anchor_x[i]
                    gy_ = yi - pool.anchor_y[i]
                    if gx_ * gx_ + gy_ * gy_ < 4.0 * GIVE_UP_MOVED * GIVE_UP_MOVED:
                        need = 2.0      # still on the patch it gave up on: keep going
                if desperate and need > sp.GRAZE_STOP[sid]:
                    need = sp.GRAZE_STOP[sid]   # about to starve: anything it can crop
                if food_amount[idx] >= need:
                    graze = idx
                    if migrating:
                        migrate_until[i] = 0    # found good grazing: trip over
                        migrating = False
                    if energies[i] < emax:
                        taken = food.consume(idx, econf["graze_rate"] * dt, sid)
                        e = energies[i] + taken * econf["eat_gain"]
                        energies[i] = emax if e > emax else e
                    # Gentle pull toward the square's middle (not for
                    # grazes_where_it_enters species: they stay about where
                    # they came in), firmer within GRAZE_INSET of an edge,
                    # so the hard stop is rarely hit.
                    ox = xi - fx * fsize
                    oy = yi - fy * fsize
                    if not sp.ENTRY_GRAZE[sid]:
                        ax += (fsize * 0.5 - ox) / fsize
                        ay += (fsize * 0.5 - oy) / fsize
                    if ox < GRAZE_INSET:
                        ax += 2.0 * (GRAZE_INSET - ox) / GRAZE_INSET
                    elif ox > fsize - GRAZE_INSET:
                        ax -= 2.0 * (ox - fsize + GRAZE_INSET) / GRAZE_INSET
                    if oy < GRAZE_INSET:
                        ay += 2.0 * (GRAZE_INSET - oy) / GRAZE_INSET
                    elif oy > fsize - GRAZE_INSET:
                        ay -= 2.0 * (oy - fsize + GRAZE_INSET) / GRAZE_INSET
                    w_wall = 0.0   # the square keeps it in; no map-edge push
            graze_cells[i] = graze
            herding = False
            foraging = False

            # Hunger (0 = full, 1 = empty) shifts a grazer's priorities from
            # staying with the herd to finding food.
            hunger = 0.0
            if sp.EATS_FOOD[sid]:
                hunger = 1.0 - energies[i] / sp.ENERGY[sid]["max"]
                if hunger < 0.0:
                    hunger = 0.0
                coh0 = w_coh
                w_coh *= 1.0 - 0.8 * hunger
                w_herd *= 1.0 - hunger
                if sp.FLOCK_DEFENSE[sid] and (threat_seen or now < alert_until[i]):
                    w_coh = coh0 * FLOCK_BUNCH     # close up the flock (FLOCK_*)

            if graze < 0:
                if kin_n > 0:
                    inv_n = 1.0 / kin_n
                    if w_coh != 0.0:
                        # Center-of-mass offset, as a fraction of sight radius.
                        s = inv_n / perception * w_coh
                        ax += coh_x * s
                        ay += coh_y * s
                    if w_align != 0.0:
                        al_x = (align_x * inv_n - vxi) / max_speed
                        al_y = (align_y * inv_n - vyi) / max_speed
                        m2 = al_x * al_x + al_y * al_y
                        if m2 > 1.0:
                            s = 1.0 / sqrt(m2)
                            al_x *= s
                            al_y *= s
                        ax += al_x * w_align
                        ay += al_y * w_align

                # Scent: a grazer that can see fewer than HERD_LONELY of its
                # kin heads for where its species is thickest in the 3x3
                # scent cells around it; a hungry hunter with no prey in
                # sight does the same with its prey species.
                if is_grazer:
                    seek_herd = kin_n < HERD_LONELY
                else:
                    seek_herd = prey_j < 0 and energies[i] < sp.SATIATED[sid]
                if w_herd != 0.0 and seek_herd:
                    hx = hy = 0.0
                    hn = 0
                    hcx = int(xi * hinv)
                    hcy = int(yi * hinv)
                    track = (1 << sid) if is_grazer else diet_mask
                    reach = 1 if is_grazer else HUNT_SCENT_REACH
                    for gy in range(max(0, hcy - reach), min(hrows, hcy + reach + 1)):
                        wy = (gy + 0.5) * HERD_CELL - yi
                        far_y = gy - hcy > 1 or hcy - gy > 1
                        for gx in range(max(0, hcx - reach), min(hcols, hcx + reach + 1)):
                            base_k = (gy * hcols + gx) * nsp
                            c = 0
                            for k in range(nsp):
                                if (track >> k) & 1:
                                    c += scent[base_k + k]
                            if is_grazer and gx == hcx and gy == hcy:
                                c -= 1   # don't count itself
                            if (c < HERD_CONSPICUOUS and (far_y or gx - hcx > 1 or hcx - gx > 1)):
                                continue  # too far to sense anything but a herd
                            if c > 0:
                                hx += ((gx + 0.5) * HERD_CELL - xi) * c
                                hy += wy * c
                                hn += c
                    if hn > 0:
                        herding = True
                        m2 = hx * hx + hy * hy
                        if m2 > 1e-6:
                            s = w_herd / sqrt(m2)
                            ax += hx * s
                            ay += hy * s

            # Flee: strongest when the threat is close.
            remembered = False
            if threat_seen:
                alert_until[i] = now + sp.ALERT_MS[sid]
                fright_until[i] = now + 600
                if is_grazer and threat_rest:
                    pool.flee_x[i] = xi + threat_dx
                    pool.flee_y[i] = yi + threat_dy
                    flee_until[i] = now + FLEE_MEMORY_MS
                    if now - pool.panic_seen[i] > PANIC_GAP_MS:
                        pool.panic_since[i] = now      # a new panic
                    pool.panic_seen[i] = now
                    if now - pool.panic_since[i] >= PANIC_MS:
                        # Enough: leave the area (see PANIC_MS).
                        if pool.avoid_until[i] <= now:
                            pool.forage_x[i] = -1.0    # not the food by it
                        pool.avoid_until[i] = now + AVOID_MS
                d = sqrt(threat_d2)
                if d > 1e-6 and graze < 0:   # (one about to starve eats instead)
                    urgency = 0.5 + 0.5 * (1.0 - d / threat_r)
                    s = urgency * w_flee / d
                    ax -= threat_dx * s
                    ay -= threat_dy * s
            elif is_grazer and graze < 0 and (now < flee_until[i] or now < pool.avoid_until[i]):
                # Out of sight, not out of mind: keep running from where it
                # was, until far enough away.
                dx = xi - pool.flee_x[i]
                dy = yi - pool.flee_y[i]
                d2 = dx * dx + dy * dy
                safe = threat_r * (FLEE_LEAVE if now < pool.avoid_until[i] else FLEE_SAFE)
                if d2 < safe * safe:
                    remembered = True
                    alert_until[i] = now + sp.ALERT_MS[sid]
                    if d2 > 1e-6:
                        s = 0.5 * w_flee / sqrt(d2)
                        ax += dx * s
                        ay += dy * s
                else:
                    flee_until[i] = 0

            # Pack: alone, look for the others (beyond sight, by scent).
            if sp.PACK[sid] and kin_n == 0 and not threat_seen:
                hcx = int(xi * hinv)
                hcy = int(yi * hinv)
                tx = ty = 0.0
                for gy in range(max(0, hcy - PACK_SEEK_REACH), min(hrows, hcy + PACK_SEEK_REACH + 1)):
                    wy = (gy + 0.5) * HERD_CELL - yi
                    for gx in range(max(0, hcx - PACK_SEEK_REACH), min(hcols, hcx + PACK_SEEK_REACH + 1)):
                        c = scent[(gy * hcols + gx) * nsp + sid]
                        if gx == hcx and gy == hcy:
                            c -= 1   # itself
                        if c > 0:
                            wx = (gx + 0.5) * HERD_CELL - xi
                            tx += wx * c
                            ty += wy * c
                m2 = tx * tx + ty * ty
                if m2 > 1e-6:
                    s = PACK_SEEK_WEIGHT / sqrt(m2)
                    ax += tx * s
                    ay += ty * s

            # Territory: keep away from others of its kind beyond sight.
            terr_x = terr_y = 0.0
            if sp.TERRITORIAL[sid]:
                hcx = int(xi * hinv)
                hcy = int(yi * hinv)
                tx = ty = 0.0
                for gy in range(max(0, hcy - TERRITORY_REACH), min(hrows, hcy + TERRITORY_REACH + 1)):
                    wy = (gy + 0.5) * HERD_CELL - yi
                    for gx in range(max(0, hcx - TERRITORY_REACH), min(hcols, hcx + TERRITORY_REACH + 1)):
                        c = scent[(gy * hcols + gx) * nsp + sid]
                        if gx == hcx and gy == hcy:
                            c -= 1   # itself
                        if c > 0:
                            wx = (gx + 0.5) * HERD_CELL - xi
                            d2 = wx * wx + wy * wy + HERD_CELL * HERD_CELL * 0.25
                            tx -= wx * c / d2
                            ty -= wy * c / d2
                m2 = tx * tx + ty * ty
                if m2 > 1e-12:
                    s = TERRITORY_WEIGHT / sqrt(m2)
                    terr_x = tx * s
                    terr_y = ty * s
                    ax += terr_x
                    ay += terr_y

            # Hunt (predators) / forage (hungry prey not on a good square).
            if prey_j >= 0 and energies[i] >= sp.SATIATED[sid]:
                prey_j = -1  # full: ignore prey, keep patrolling
            # Stalking hunters (cougars): rest by a kill, keep a herd in
            # sight while full, creep up on prey and pounce from close by.
            resting = stalking = shadowing = False
            if not threat_seen and not is_grazer:
                if (sp.RESTS[sid] and now < pool.rest_until[i]
                        and energies[i] >= sp.SATIATED[sid]):
                    resting = True
                    prey_j = -1
                    ax = ay = 0.0
                    w_wander = 0.0
                elif (sp.SHADOWS[sid] and energies[i] >= sp.SATIATED[sid]
                        and sp.TERRITORIAL[sid] and (kin_n > 0 or now < pool.give_way_until[i])):
                    # Another of its kind in sight: give way (GIVE_WAY_MS),
                    # roaming away from it instead of watching a herd.
                    if kin_n > 0:
                        pool.give_way_until[i] = now + GIVE_WAY_MS
                        m2 = coh_x * coh_x + coh_y * coh_y
                        if m2 > 1e-12:
                            s = TERRITORY_WEIGHT * 2.0 / sqrt(m2)
                            ax -= coh_x * s
                            ay -= coh_y * s
                    pool.forage_x[i] = -1.0       # pick a herd afresh after
                elif sp.SHADOWS[sid] and energies[i] >= sp.SATIATED[sid]:
                    # The prey it watches: slot in forage_x, serial in
                    # forage_y (hunters don't forage).
                    t = int(pool.forage_x[i])
                    if (now >= pool.retarget_at[i] or t < 0 or not alive[t]
                            or pool.serial[t] != int(pool.forage_y[i])):
                        pool.retarget_at[i] = now + SHADOW_EVERY_MS
                        best = SHADOW_SEARCH * SHADOW_SEARCH
                        t = -1
                        rivals = None
                        if sp.TERRITORIAL[sid]:
                            rivals = [j for j in range(pool.capacity)
                                      if alive[j] and species[j] == sid and j != i]
                        space2 = SHADOW_SPACE * SHADOW_SPACE
                        for j in range(pool.capacity):
                            if alive[j] and (diet_mask >> species[j]) & 1:
                                dx = xs[j] - xi
                                dy = ys[j] - yi
                                d2 = dx * dx + dy * dy
                                if d2 < best:
                                    taken = False
                                    if rivals:
                                        for r in rivals:
                                            rx = xs[j] - xs[r]
                                            ry = ys[j] - ys[r]
                                            if rx * rx + ry * ry < space2:
                                                taken = True   # another's herd
                                                break
                                    if not taken:
                                        best = d2
                                        t = j
                        pool.forage_x[i] = float(t)
                        pool.forage_y[i] = float(pool.serial[t]) if t >= 0 else 0.0
                    if t >= 0:
                        shadowing = True
                        dx = xs[t] - xi
                        dy = ys[t] - yi
                        d = sqrt(dx * dx + dy * dy)
                        if d > 1e-6:
                            # Inside the band it stands and watches;
                            # outside, it walks back in at a speed that
                            # grows with how far out it is (and eases off
                            # as it gets there): no bouncing at the edges.
                            near = SHADOW_NEAR * perception
                            far = SHADOW_FAR * perception
                            if d > far:
                                out = d - far
                            elif d < near:
                                out = d - near
                            else:
                                out = 0.0
                            creep = sp.MAX_SPEED[sid] * STALK_SPEED
                            v = out / (far - near) * creep * 2.0
                            if v > creep:
                                v = creep
                            elif v < -creep:
                                v = -creep
                            # Close 40% of the gap to that velocity per
                            # think (more would overshoot and jitter).
                            k = 0.4 / (sp.MAX_FORCE[sid] * dt)
                            ax = (dx / d * v - vxs[i]) * k + sep_x * w_sep + terr_x
                            ay = (dy / d * v - vys[i]) * k + sep_y * w_sep + terr_y
                            w_wander = 0.0
                if prey_j >= 0 and sp.STALKS[sid] and now >= pool.pounce_until[i]:
                    if prey_d2 > POUNCE_DIST * POUNCE_DIST:
                        stalking = True     # creep closer, unseen
                        d = sqrt(prey_d2)
                        s = w_hunt / d
                        ax += prey_dx * s
                        ay += prey_dy * s
                        prey_j = -1
                    else:
                        pool.pounce_until[i] = now + POUNCE_MS
            if sp.ROAMS[sid] and energies[i] >= sp.SATIATED[sid]:
                # Full: move on, away from the last meal.
                mx = xi - pool.meal_x[i]
                my = yi - pool.meal_y[i]
                md2 = mx * mx + my * my
                if 1e-6 < md2 < ROAM_DISTANCE * ROAM_DISTANCE:
                    s = ROAM_WEIGHT / sqrt(md2)
                    ax += mx * s
                    ay += my * s
            pool.chase_j[i] = -1
            if prey_j >= 0:
                alert_until[i] = now + sp.ALERT_MS[sid]
                d = sqrt(prey_d2)
                if d > 1e-6:
                    if sp.NIMBLE[sid]:
                        # Steer for the velocity it wants -- straight at the
                        # prey, flat out -- which also cancels any sideways
                        # drift, instead of just pulling toward the prey
                        # (which leaves it circling, like a hawk).
                        ms = sp.MAX_SPEED[sid]
                        s = w_hunt / ms
                        ax += (prey_dx / d * ms - vxs[i]) * s
                        ay += (prey_dy / d * ms - vys[i]) * s
                    else:
                        s = w_hunt / d
                        ax += prey_dx * s
                        ay += prey_dy * s
                er = sp.ENERGY[sid]["eat_radius"]
                if prey_d2 <= er * er and alive[prey_j] and self._caught(i, prey_j, now):
                    self._eat(i, prey_j, now)
                    pool.chase_j[i] = -1
                else:
                    # Checked again every move step, along both paths (see
                    # _catch): a fast hunter covers more than its eat radius
                    # between thinks, and used to pass over its prey first.
                    pool.chase_j[i] = prey_j
                    pool.chase_serial[i] = pool.serial[prey_j]
            elif is_grazer and ((threat_seen and threat_rest) or remembered):
                pass   # food by a resting hunter can wait
            elif graze < 0 and is_grazer and w_hunt > 0.0 and migrating:
                # Given up on this patch: head for the far food block.
                foraging = True
                dx = pool.migrate_x[i] - xi
                dy = pool.migrate_y[i] - yi
                d = sqrt(dx * dx + dy * dy)
                if d > 1e-6:
                    s = w_hunt * (1.0 + 2.0 * hunger) / d
                    ax += dx * s
                    ay += dy * s
            elif graze < 0 and is_grazer and w_hunt > 0.0:
                if energies[i] < sp.ENERGY[sid]["max"] * 0.95:
                    retarget = pool.retarget_at
                    keep = False
                    if sp.SEEKS_PASTURE[sid] and now >= retarget[i] and pool.forage_x[i] >= 0.0:
                        # Committed: keep heading for the square it picked
                        # while that's still worth grazing (re-picking every
                        # second, skimming deer zigzagged between squares).
                        tc = int(pool.forage_x[i] / fsize)
                        tr = int(pool.forage_y[i] / fsize)
                        kx = pool.forage_x[i] - xi
                        ky = pool.forage_y[i] - yi
                        sight = perception * FOOD_SIGHT
                        if (0 <= tc < food.cols and 0 <= tr < food.rows
                                and kx * kx + ky * ky <= sight * sight * 2.25
                                and food.amount[tr * food.cols + tc] >= sp.GRAZE_START[sid] + SEEK_MARGIN):
                            keep = True
                            retarget[i] = now + 500
                    if now >= retarget[i] and not keep:
                        # Look again (see RETARGET_MIN): remember where.
                        hx = hy = ahead = 0.0
                        if sp.SEEKS_PASTURE[sid]:
                            # Skimmers graze forward, not back and forth.
                            vv = sqrt(vxi * vxi + vyi * vyi)
                            if vv > 1e-3:
                                hx, hy, ahead = vxi / vv, vyi / vv, FORAGE_AHEAD
                        target = food.best_cell_near(
                            xi, yi, perception * FOOD_SIGHT,
                            energies[i] >= sp.ENERGY[sid]["max"] * HUNGRY,
                            sp.GRAZE_START[sid] + SEEK_MARGIN, hx, hy, ahead)
                        if (sp.SEEKS_PASTURE[sid] and not migrating
                                and energies[i] >= sp.ENERGY[sid]["max"] * PASTURE_MIN_ENERGY):
                            # Nothing rich in sight (or other grazers about):
                            # set off for open pasture?
                            poor = True
                            if target is not None and others_n == 0:
                                tc = int((xi + target[0]) / fsize)
                                tr = int((yi + target[1]) / fsize)
                                if 0 <= tc < food.cols and 0 <= tr < food.rows:
                                    poor = food.amount[tr * food.cols + tc] < PASTURE_RICH
                            if poor:
                                # Not back where its last trip set off from
                                # (for PASTURE_NO_RETURN_MS): deer used to
                                # skim a patch, then trot back to the last.
                                if now - anchor_t[i] < PASTURE_NO_RETURN_MS:
                                    fx_, fy_ = pool.anchor_x[i], pool.anchor_y[i]
                                else:
                                    fx_ = fy_ = -1.0
                                t = food.open_pasture(xi, yi, PASTURE_REACH, PASTURE_CROWD,
                                                      self._grazer_blocks(), fx_, fy_)
                                if t is not None:
                                    tc = int((xi + t[0]) / fsize)
                                    tr = int((yi + t[1]) / fsize)
                                    walk = sqrt(t[0] * t[0] + t[1] * t[1]) / (sp.MAX_SPEED[sid] * PASTURE_TRIP_SPEED)
                                    if (0 <= tc < food.cols and 0 <= tr < food.rows
                                            and food.amount[tr * food.cols + tc] >= sp.GRAZE_START[sid] * 2.0
                                            and energies[i] - walk * sp.METABOLISM[sid]
                                                >= sp.ENERGY[sid]["max"] * PASTURE_ARRIVE_ENERGY):
                                        # Time for the whole trip (1.5x at its
                                        # trot), at least PASTURE_TRIP_MS: a
                                        # fixed 30 s ran out 3/4 of the way.
                                        migrate_until[i] = now + max(PASTURE_TRIP_MS, int(1500.0 * walk))
                                        pool.migrate_x[i] = xi + t[0]
                                        pool.migrate_y[i] = yi + t[1]
                                        pool.anchor_x[i] = xi   # don't graze near here on the way
                                        pool.anchor_y[i] = yi   # (nor come straight back)
                                        anchor_t[i] = now
                                        target = None           # forget the square it was after
                                        pool.forage_x[i] = -1.0 # (it used to walk back to it)
                        if target is None:
                            # Nothing in sight: follow the smell of food (for
                            # pasture-seekers, of food rich enough for them).
                            target = food.scent(xi, yi, (sp.GRAZE_START[sid] + SEEK_MARGIN)
                                                if sp.SEEKS_PASTURE[sid] else 0.0)
                        elif sp.ENTRY_GRAZE[sid]:
                            # Aim just inside the near side of that square
                            # (FORAGE_AIM_*); same square as before: keep aim.
                            cx = xi + target[0]
                            cy = yi + target[1]
                            half = fsize * 0.5
                            px = pool.forage_x[i]
                            py = pool.forage_y[i]
                            if not (px >= 0.0 and abs(px - cx) < half and abs(py - cy) < half):
                                inset = FORAGE_AIM_IN_MIN + (FORAGE_AIM_IN_MAX - FORAGE_AIM_IN_MIN) * rand()
                                px = min(max(xi + (rand() - 0.5) * 2.0 * FORAGE_AIM_JITTER,
                                             cx - half + inset), cx + half - inset)
                                py = min(max(yi + (rand() - 0.5) * 2.0 * FORAGE_AIM_JITTER,
                                             cy - half + inset), cy + half - inset)
                            target = (px - xi, py - yi)
                        if target is not None and now < pool.avoid_until[i]:
                            dx = xi + target[0] - pool.flee_x[i]
                            dy = yi + target[1] - pool.flee_y[i]
                            keep_off = threat_r * FLEE_LEAVE
                            if dx * dx + dy * dy < keep_off * keep_off:
                                target = None   # by the resting hunter (PANIC_MS)
                        retarget[i] = now + int(1000.0 * (RETARGET_MIN + (RETARGET_MAX - RETARGET_MIN) * rand()))
                        if target is None:
                            pool.forage_x[i] = -1.0
                        else:
                            pool.forage_x[i] = xi + target[0]
                            pool.forage_y[i] = yi + target[1]
                    elif pool.forage_x[i] >= 0.0:
                        target = (pool.forage_x[i] - xi, pool.forage_y[i] - yi)
                    else:
                        target = None
                    if target is not None:
                        foraging = True
                        dx, dy = target
                        d = sqrt(dx * dx + dy * dy)
                        if d > 1e-6:
                            s = w_hunt * (1.0 + 2.0 * hunger) / d
                            ax += dx * s
                            ay += dy * s

            # Record what this creature is doing, most urgent first.
            if strength >= 0.5:
                st = ST_SCATTER
            elif threat_seen or remembered:
                st = ST_FLEE
            elif resting:
                st = ST_REST
            elif stalking:
                st = ST_STALK
            elif prey_j >= 0:
                st = ST_CHASE
            elif shadowing:
                st = ST_SHADOW
            elif now < alert_until[i] and threat_mask:
                # A hunter's alert also covers its sprint at prey; it's
                # "alarmed" only if it saw a threat itself just now.
                if is_grazer or fright_until[i] - 600 + sp.ALERT_MS[sid] > now:
                    st = ST_ALARMED
                else:
                    st = ST_CHASE
            elif graze >= 0:
                st = ST_GRAZE
            elif foraging:
                st = ST_FORAGE
            elif herding:
                st = ST_JOIN_HERD if is_grazer else ST_TRACK
            elif not is_grazer and energies[i] >= sp.SATIATED[sid]:
                st = ST_FULL
            else:
                st = ST_WANDER
            if i == self.drive_slot:
                st = ST_DRIVEN
            states[i] = st

            # Wander: slowly drifting random heading keeps idle creatures
            # moving organically instead of coasting in straight lines.
            h = headings[i] + (rand() - 0.5) * wander_step * 2.0
            headings[i] = h
            if graze >= 0:
                w_wander *= 0.3
            ax += cos(h) * w_wander
            ay += sin(h) * w_wander

            # Soft walls: push inward with strength growing toward the edge.
            if xi < WALL_MARGIN:
                ax += (WALL_MARGIN - xi) * inv_margin * w_wall
            elif xi > wall_hi_x:
                ax -= (xi - wall_hi_x) * inv_margin * w_wall
            if yi < WALL_MARGIN:
                ay += (WALL_MARGIN - yi) * inv_margin * w_wall
            elif yi > wall_hi_y:
                ay -= (yi - wall_hi_y) * inv_margin * w_wall

            max_force = sp.MAX_FORCE[sid]
            ax *= max_force
            ay *= max_force
            amag2 = ax * ax + ay * ay
            if amag2 > max_force * max_force:
                s = max_force / sqrt(amag2)
                ax *= s
                ay *= s
            axs[i] = ax
            ays[i] = ay

    @micropython.native
    def _move(self, dt):
        """Integrate every creature with its cached steering, apply speed
        limits for its state, wind drift if on screen, and keep grazers on
        their square."""
        pool = self.pool
        width, height = self.width, self.height
        now = self.now_ms
        sqrt = math.sqrt

        alive = pool.alive
        species = pool.species
        xs, ys = pool.x, pool.y
        vxs, vys = pool.vx, pool.vy
        axs, ays = pool.ax, pool.ay
        graze_cells = pool.graze_cell
        alert_until = pool.alert_until
        perturb_strength = pool.perturb_strength
        states = pool.state
        energies = pool.energy
        forage_cap = self.forage_cap

        fcols = self.food.cols
        fsize = self.food.cell_size

        wind_on = self.wind_active()
        wdx = self.wind_x * self.wind_drift * dt
        wdy = self.wind_y * self.wind_drift * dt
        bx0, by0, bx1, by1 = self.wind_bounds
        wind_immune = self.wind_immune
        driven = self.drive_slot
        drive_k = min(1.0, DRIVE_RESPONSE * dt)
        chase_j = pool.chase_j
        x0 = list(xs) if CONTACT_BODY > 0.0 else None   # for _bump
        y0 = list(ys) if CONTACT_BODY > 0.0 else None
        moved = []
        for i in range(pool.capacity):
            j = chase_j[i]
            if j >= 0 and alive[i] and alive[j]:
                moved.append((i, xs[i], ys[i], xs[j], ys[j]))
        self._moved = moved
        self._bump_from = (x0, y0) if x0 is not None else None

        for i in range(pool.capacity):
            if not alive[i]:
                continue
            sid = species[i]
            xi, yi = xs[i], ys[i]
            vxi, vyi = vxs[i], vys[i]
            prev_speed = sqrt(vxi * vxi + vyi * vyi)
            if i == driven:
                # God mode: velocity eases toward the D-pad's direction and
                # strength, up to the creature's running speed.
                top = sp.MAX_SPEED[sid]
                vxi += (self.drive_x * top - vxi) * drive_k
                vyi += (self.drive_y * top - vyi) * drive_k
                graze_cells[i] = -1
            else:
                vxi += axs[i] * dt
                vyi += ays[i] * dt

            # Speed limit depends on state: grazers barely shuffle, calm
            # creatures amble, alarmed ones (fleeing or chasing) run.
            # Excess speed bleeds off gradually rather than snapping.
            max_speed = sp.MAX_SPEED[sid]
            graze = graze_cells[i]
            st = states[i]
            if st == ST_REST:
                cap = max_speed * REST_SPEED
            elif st == ST_STALK or st == ST_SHADOW:
                cap = max_speed * STALK_SPEED
            elif graze >= 0 and energies[i] < sp.ENERGY[sid]["max"] * STARVING:
                cap = max_speed * sp.GRAZE_SPEED_FACTOR[sid]   # starving: eats, alarmed or not
            elif now < alert_until[i]:
                cap = max_speed
                graze = -1
            elif graze >= 0:
                cap = max_speed * sp.GRAZE_SPEED_FACTOR[sid]
            elif states[i] == ST_FORAGE and pool.migrate_until[i] > now:
                cap = max_speed * PASTURE_TRIP_SPEED   # on a trip: trot
            elif (states[i] == ST_FORAGE
                  and energies[i] < sp.ENERGY[sid]["max"] * HUNGRY):
                cap = forage_cap[sid]   # hungry: hurry
            else:
                cap = max_speed * sp.SAFE_SPEED_FACTOR[sid]
            if i == driven:
                cap = max_speed
                graze = -1
            strength = perturb_strength[i]
            if strength > 0.0:
                # Scattered creatures run flat out, however calm they were.
                if cap < max_speed:
                    cap += (max_speed - cap) * strength
                cap *= 1.0 + (sp.PERTURBED[sid]["speed_multiplier"] - 1.0) * strength
            vmag = sqrt(vxi * vxi + vyi * vyi)
            if vmag > cap:
                # Steering can never push past the cap; speed carried over
                # from a more urgent state (e.g. calming down after fleeing)
                # is bled off gradually instead of snapping.
                ease = sp.MAX_FORCE[sid] * SPEED_EASE * dt
                if graze >= 0:
                    ease *= 1.5  # settle (over ~half a second) once grazing starts
                allowed = prev_speed - ease
                if allowed < cap:
                    allowed = cap
                if vmag > allowed:
                    s = allowed / vmag
                    vxi *= s
                    vyi *= s

            xi += vxi * dt
            yi += vyi * dt

            # Wind: a drift on top of the creature's own motion, applied
            # only to what's on screen. It can push grazers off their square.
            blown = False
            if wind_on and i != wind_immune and bx0 <= xi <= bx1 and by0 <= yi <= by1:
                xi += wdx
                yi += wdy
                blown = True

            # Grazers stay inside their square. Mostly that's the soft push
            # in _think; this hard stop just cancels outward motion at the
            # edge (no bounce), and sits right at the edge so settling on a
            # square never makes a grazer visibly jump.
            if graze >= 0 and not blown:
                lo = (graze % fcols) * fsize + GRAZE_EDGE
                hi = lo + fsize - GRAZE_EDGE * 2.0
                if xi < lo:
                    xi = lo
                    if vxi < 0.0:
                        vxi = 0.0
                elif xi > hi:
                    xi = hi
                    if vxi > 0.0:
                        vxi = 0.0
                lo = (graze // fcols) * fsize + GRAZE_EDGE
                hi = lo + fsize - GRAZE_EDGE * 2.0
                if yi < lo:
                    yi = lo
                    if vyi < 0.0:
                        vyi = 0.0
                elif yi > hi:
                    yi = hi
                    if vyi > 0.0:
                        vyi = 0.0

            if xi < 0.0:
                xi = 0.0
                vxi = -vxi
            elif xi > width:
                xi = width
                vxi = -vxi
            if yi < 0.0:
                yi = 0.0
                vyi = -vyi
            elif yi > height:
                yi = height
                vyi = -vyi

            xs[i] = xi
            ys[i] = yi
            vxs[i] = vxi
            vys[i] = vyi

    @micropython.native
    def _update_energy(self, dt):
        pool = self.pool
        now = self.now_ms
        alive = pool.alive
        species = pool.species
        energies = pool.energy
        cooldown = pool.cooldown_until
        metabolism = sp.METABOLISM
        to_kill = None
        graze_cells = pool.graze_cell
        block_of = self.food.block_of
        block_food = self.food.block_food
        block_cap = self.block_cap
        for i in range(pool.capacity):
            if not alive[i]:
                continue
            sid = species[i]
            e = energies[i] - metabolism[sid] * dt
            if e <= 0.0:
                if to_kill is None:
                    to_kill = []
                to_kill.append(i)
                continue
            energies[i] = e
            econf = sp.ENERGY[sid]
            if e >= econf["reproduce_threshold"] and now >= cooldown[i]:
                # Pasture-seekers (deer) breed only on good pasture: while
                # grazing a square rich enough for them (PASTURE_BREEDING).
                if not (PASTURE_BREEDING and sp.SEEKS_PASTURE[sid]):
                    self._reproduce(i, sid, econf, now)
                elif graze_cells[i] >= 0:
                    b = block_of[graze_cells[i]]
                    if block_food[b] >= block_cap[b] * PASTURE_BREED_FULL:
                        self._reproduce(i, sid, econf, now)
        if to_kill:
            for i in to_kill:
                self.starved.append((pool.x[i], pool.y[i], pool.species[i], now))
                pool.kill(i, DIED_STARVED)
        if self.starved and now - self.starved[0][3] > STARVED_KEEP_MS:
            self.starved = [d for d in self.starved if now - d[3] <= STARVED_KEEP_MS]

    def _reproduce(self, parent, sid, econf, now):
        pool = self.pool
        angle = random.random() * TWO_PI
        jitter = sp.RADIUS[sid] * 3.0
        x = min(max(pool.x[parent] + math.cos(angle) * jitter, 0.0), self.width)
        y = min(max(pool.y[parent] + math.sin(angle) * jitter, 0.0), self.height)
        child = self.spawn_at(sid, x, y)
        pool.cooldown_until[parent] = now + econf["reproduce_cooldown_ms"]
        if child >= 0:
            pool.kids[parent] += 1
            pool.anchor_e[parent] -= econf["reproduce_cost"]   # not a loss to give up over
            pool.energy[parent] -= econf["reproduce_cost"]
            pool.energy[child] = econf["reproduce_cost"] * 0.5
            pool.cooldown_until[child] = now + econf["reproduce_cooldown_ms"]
