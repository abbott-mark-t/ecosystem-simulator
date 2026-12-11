# Predator-Prey on a Raspberry Pi

The same ecosystem as the badge app, fullscreen on a TV or monitor. It's
meant to be left running in **aquarium mode**: the whole world in view,
no overlays, nobody at the controls. A keyboard is only needed for the
occasional look around.

Tested on a desktop computer only (headless, at 1360x768). Not yet run on
a Pi: see "Not yet checked on a Pi" at the end.

## Install

On Raspberry Pi OS, desktop or Lite, any recent release (Buster comes
with pygame 1.9, Bullseye and Bookworm with pygame 2; both work):

```bash
sudo apt update
sudo apt install python3-pygame
```

(To check which release you have: `cat /etc/os-release`.)

Copy the `predator_prey_pi/` folder to the Pi, e.g. to
`/home/pi/predator_prey_pi` (any place works; the examples below assume
that one -- change `pi` if your username differs).

## Run

```bash
python3 /home/pi/predator_prey_pi/main.py               # fullscreen
python3 /home/pi/predator_prey_pi/main.py --windowed    # 1360x768 window
```

**Where to start it from.** pygame has to reach the Pi's screen:

- From a terminal on the Pi's desktop, or on its own console (a keyboard
  plugged into the Pi): just run it.
- Over SSH, with the Pi's desktop running: just run it too -- it finds
  the desktop's screen by itself (the same as `DISPLAY=:0 python3 ...`).
  Log in over SSH as the same user that's logged in on the desktop.
- Over SSH, with no desktop (Lite): run it with `sudo`, or install the
  service below so it starts on the Pi's console at boot.

If it can't reach the screen it says so and suggests these, instead of
pygame's "Unable to open a console terminal".

Options: `--size 1360x768` (otherwise the display's own resolution),
`--fps 30` (default), `--debug` (start with the debug panel), `--rows N`
(world size), `--zoom 2,4,6` (zoom levels) and the starting view:
`--start-zoom x4`, `--follow`, `--species vole`, `--overlays` (see
"Starting view" below); see the two configuration sections below.

It adapts to the screen: the world is sized to the display's shape (see
"Configuring the world"), and text and panel sizes scale with the screen
height (x3 at 768). The start-up line in the terminal shows the grid,
the number of creatures and what each zoom level shows.

## Keys

| Key | Does |
|---|---|
| `+` / `=` and `-` | zoom in / out |
| `[` and `]` (or `,` and `.`) | previous / next species (the focus; at x4 and x6 only) |
| `f` | follow on / off: at x2 everyone (as many creatures on screen as it can, rarer species counting for more), at x4 the focus species, at the last zoom level an individual; a followed species gives way to the next one after 10 minutes |
| `n` | next member on screen (while following an individual) |
| arrow keys | move the camera |
| `o` | overlays (census bar, info panel) on / off |
| `d` | debug panel (fps, timings) |
| `s` | shake: scatters the creatures |
| `a` | back to aquarium mode: All view, no follow, no overlays |
| `Esc` / `q` | quit |

### Over SSH (no keyboard on the Pi)

The same keys work from a terminal, two ways:

- **In the terminal you started it from.** Run `main.py` in your SSH
  session and type the keys there (they aren't echoed). `q` quits;
  Ctrl-C works too. Arrow keys move the camera while you hold them.
- **From any terminal while it's running** (e.g. it was started at boot,
  or from another SSH session): `keys.py`.

  ```bash
  python3 /home/pi/predator_prey_pi/keys.py      # type keys; Ctrl-C to stop
  python3 /home/pi/predator_prey_pi/keys.py o    # send keys and exit
  python3 /home/pi/predator_prey_pi/keys.py q    # quit the app
  ```

  Run it as the same user as the app. It passes keys through
  `/tmp/predator_prey_keys`, which the app creates while it runs (so
  `echo o > /tmp/predator_prey_keys` works too).

To start the app over SSH and get your prompt back, leaving it running
after you log out:
`nohup python3 /home/pi/predator_prey_pi/main.py > /tmp/predator_prey.log 2>&1 &`
-- then use `keys.py`.

When it draws straight to the screen with no desktop (Lite), the terminal
it was started in belongs to pygame, so use `keys.py` there instead
(`--no-terminal-keys` also turns the terminal keys off).

Choosing a species or turning follow on or off brings the overlays back,
as on the badge; `a` puts everything back the way it starts. There's no
steering creatures ("god mode") on the Pi.

## Start automatically at boot

**Raspberry Pi OS with desktop** (the simplest): the desktop starts
anything listed in `~/.config/autostart`.

```bash
mkdir -p ~/.config/autostart
cp /home/pi/predator_prey_pi/predator-prey.desktop ~/.config/autostart/
```

Edit the path in that file if the app isn't in `/home/pi/predator_prey_pi`.
Then turn off screen blanking: `sudo raspi-config` -> Display Options ->
Screen Blanking -> No. Set the Pi to log in to the desktop automatically
(raspi-config -> System Options -> Boot / Auto Login -> Desktop Autologin).

**Raspberry Pi OS Lite** (no desktop; pygame draws straight to the
screen): use the systemd service.

```bash
sudo cp /home/pi/predator_prey_pi/predator-prey.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now predator-prey
```

Edit `User=` and the paths in the service file first if needed. The
service runs on the Pi's first console (it replaces the login prompt
there; the keyboard plugged into the Pi works for the keys above). To stop
the console from blanking, add ` consoleblank=0` to the end of the single
line in `/boot/firmware/cmdline.txt` and reboot. Logs:
`journalctl -u predator-prey`.

To stop it: `q` on a keyboard, `python3 keys.py q`, or
`sudo systemctl stop predator-prey` (Lite).

## Configuring the world

How the ecosystem behaves: the land, the species and their rules. It's
the same simulation as the badge's, so these live in the shared files
(this folder is generated from `src/` -- edit there and rebuild). The
shared values are tuned for this, the Pi's world; the badge overrides a
few in its own `platform_balance.py`, and the Pi in its own (below). In the `src/`
tree, `src/tuning/balance_ranges.py` gives each tunable setting a
sensible range and cross-checks, `tests/test_species_rules.py` checks
the values against them, and `tests/ecosystem_goals.py` scores a change
against the ecosystem's goals (see `src/ECOSYSTEM.md`).

**World size** (`main.py`): `WORLD_ROWS` (30), or `--rows N`: about how
many vegetation squares down the screen. The world is a whole number of
24-unit squares across and down, in the display's shape, so the All
view fills the screen with whole squares at every edge; it uses the grid
nearest `WORLD_ROWS` down that fits: 62 x 35 squares (1488 x 840 world
units) at 1360x768, 48 x 27 at 1920x1080 or 1366x768 (the badge's world
is 720 x 540). At 1360x768 the choices are 22 rows (39 x 22 squares,
about 80 creatures, drawn bigger), 35 (the default) or 48 (85 x 48,
about 370 creatures). Every species' starting number is scaled to the
world's area (x3.2 at 1360x768, so about 200 creatures at the start).

**The Pi's own balance** (`platform_balance.py`): `BALANCE` and `WORLD`
entries here override the shared ones, only on the Pi. Now:
`SPECIES_CAPS` 0 -- no species caps (the badge keeps them, for its frame
rate): food and predators alone keep numbers in check, so herds boom
past the old caps for a few minutes (deer and rabbits to ~150), then
crash. The bear stays one at most. Room for booms: `main.py` gives the
pool 1.5x the creature slots (about 690 at 1360x768; ~300 at once is the
most seen).

**Species** (`species.py`), in two tables:

- `LOOK` -- what each species is and how it moves: color, size, speeds
  (including calm, grazing and hungry walking pace), grazers' sight,
  spacing, the food web (`diet`), herding and hunting weights, how it
  scatters when shaken, and traits: wolves hunt as a `pack` and wander
  off when full (`roams_when_full`), voles graze where they come into a
  square (`grazes_where_it_enters`), cougars stalk (`stalks`), rest by a
  kill (`rests_after_kill`) and then keep a herd in sight while full
  (`shadows_prey_when_full`), and keep their own territory (`territorial`); foxes are quick to
  turn and chase straight at their prey (`nimble`, and a high
  `max_force`) where hawks swoop round in circles; deer skim the top of
  rich squares, breed only on good pasture and, with nothing rich in
  sight, set off for open pasture further away (`seeks_fresh_pasture`). Locked by `tests/look_snapshot.json`:
  after changing one on purpose and checking it on screen, accept it
  with `tests/test_species_rules.py --accept`.
- `BALANCE` -- the numbers that decide who thrives: starting number
  (`start`) and most at once (`cap`), how long an extinct species stays
  away (`return_after_ms`), how far hunters spot prey (`perception`) and
  everyone spots danger (`threat_radius`), energy (`energy_start`,
  `energy_max`, `metabolism`, `eat_gain`), grazing (`graze_rate`,
  `graze_start`, `graze_stop`), when a hunter is full (`satiated`), and
  breeding (`breed_at`, `breed_cost`, `breed_cooldown_ms`).

**Vegetation** (`world.py`): `BASE_GROWTH` (bare ground, too little to
graze), and `MEADOWS`, `LUSH_PATCHES` and `BARREN_PATCHES`, each as
(regrowth per second, how full it grows, one patch per N squares, radius
range in squares). Overgrazing: `FALLOW_SECS` (how long a re-stripped
square lies bare; 0 turns it off), `RECOVERED`, `GRAZE_START` /
`GRAZE_STOP`, `HUNGRY` and `FOOD_SIGHT`.

**Grazers looking for food** (`world.py`): `PASTURE_*` (deer with
nothing rich in sight setting off for open pasture further away;
breeding only on plentiful pasture; keeping apart; trotting on trips
they can afford), `FORAGE_AHEAD` (deer prefer squares ahead), `RETARGET_MIN` /
`RETARGET_MAX` (how long each keeps its target before looking again),
`FORAGE_AIM_*` (where voles aim inside a square), `GIVE_UP_*` (leaving
a poor patch; off).

**Hunting** (`world.py`): `HUNT_SCENT_REACH` and `HERD_CONSPICUOUS`
(herds are noticed from further away), `PACK_SHARE` (sharing a kill;
off), `PACK_SEEK_*` (a lone wolf heads for others by scent), `ROAM_DISTANCE` and `ROAM_WEIGHT` (full wolves wandering off).

**Stalking hunters** (`world.py`, for cougars): `STALK_SPEED` (creeping
up on prey), `STALK_STEALTH` (prey notice a creeping, resting or
watching cougar only this close, as a share of their `threat_radius`),
`POUNCE_DIST` / `POUNCE_MS` (when it sprints, and for how long),
`REST_MS` / `REST_SPEED` (lying still by a kill while full),
`SHADOW_*` (how far from the prey it watches while full, as shares of
its sight) and `TERRITORY_*` (how far, and how firmly, cougars keep
apart), `STARVING` (a grazer below this share of its energy stops and eats the
grass it's on even while alarmed, rather than run on), `CONTACT_REACH` / `CONTACT_WEIGHT` / `CONTACT_BODY` (animals of different
species step aside when about to touch, and bodies that still meet bump
and slide past each other rather than pass through, each in proportion to the other's size; one
on the move goes round one that's grazing; not hawks, not a hunter and
its prey, not within a species), `FLOCK_BUNCH`, `FLOCK_BUNCH_SEP`, `FLOCK_CONFUSE_RADIUS`, `FLOCK_CONFUSE_PER`,
`FLOCK_DODGE_MS` (sheep's safety in numbers: how hard an alarmed sheep
pulls in to its flock and how far its personal space shrinks -- calm,
sheep graze at elbow length -- and how much nearby flockmates confuse a
hunter's catch), `GIVE_WAY_MS` / `SHADOW_SPACE` (a full cougar that sees another
roams off for that long, and watches only prey that far from any other). Prey near a cougar resting by its kill don't stop for food and
keep running from where they last saw it: `FLEE_MEMORY_MS`, `FLEE_SAFE`;
one still panicking after `PANIC_MS` (0: at once) leaves the area -- runs
to `FLEE_LEAVE` (2.2) times its `threat_radius` away and keeps clear of it
for `AVOID_MS` (20 s; `PANIC_GAP_MS`: sightings that close together are
one panic); `PANIC_WATCHING` 1: the same for a full cougar watching a
herd, once noticed.
A hunter catches its prey if their bodies touch as they pass, even
between its re-plans (`CATCH_PASS` scales that; 0 = only when it
re-plans, as before v80).

**Reintroduction** (`world.py`): each species' `return_after_ms` is the
least time it stays away; a hunter also waits until one of its prey
species is at least `PREY_POPULOUS` times its starting number with
average energy at most `PREY_HUNGRY` of its maximum. `RETURN_GROUP`
(how many arrive), `RETURN_NEAR_PREY` (hunters arrive at the edge
nearest their prey) and `RETURN_AWAY_FROM_PREDATORS` (grazers at the
edge point farthest from their predators).

**Simulation pace**: 12 steps a second (`sim_hz` in `main.py`'s
profile); `THINK_GROUPS` in `world.py` is how many steps each creature
waits between re-planning its steering.

## Configuring the viewer

How you see it: zoom, camera movement and drawing. Apart from the `s`
shake key, which scatters the creatures, none of these change what
happens in the world.

**Zoom levels** (`main.py`): `ZOOM_LEVELS` (2, 4, 6), or `--zoom 2,4,6`:
the levels above the All view, as shown in the corner: how many times
closer than the All view (x2 shows half as much of the world across);
fractions work too (`--zoom 1.5,3,8`). You can have more or fewer
levels; any at x1.05 or less are skipped. At start-up the terminal lists
what each shows, e.g. at 1360x768:
`zoom levels all 62x35, x2 31x17.5, x4 15.5x8.75, x6 10.3x5.84 squares`.
Follow (`f`) does something different at each: at the closest level it
follows an individual; at the first level in -- when there are at least
three zoomed levels -- *everyone*: as many creatures on screen as it can,
rarer species counting for more, so a hunter or the bear in view
outweighs a few extra voles; at the ones in between the focus species.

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
- `SPECIES_GLIDE`: a calmer glide per zoom level. Level 1 (x2) is a
  Steadicam -- heavy, slow to change speed or direction, so the view
  drifts rather than darts. Each entry is (aim smoothing, spring, max
  acceleration, max speed, acceleration ease, damping).
- Following an individual: `FOLLOW_EASE` and `FOLLOW_MAX_SPEED`.
- `PAN_SPEED` (arrow keys), `SPECIES_FOLLOW_SECS` (a followed species
  gives way to the next after 10 minutes) and `AUTO_FOLLOW_DELAY` (how
  long the view waits after a death before moving on).

**Drawing**: in `main.py`, `CREATURE_MIN_SCALE` (3; the smallest a
creature is drawn -- in the All view most are drawn at this size: voles
3 px, sheep 6, bison 10; raise it to see them better from across a
room). In `render.py`, `CREATURE_MIN_PER_RADIUS` sets how that minimum
follows each species' size, and `SQUARE_SIDE` how big the squares that
the smallest creatures are drawn as are, next to circles, `FONT_PX_PER_SCALE` (11;
text size), and `--fps` (30). In `render.py`: the pebbles on bare soil
(`LANDMARK_MIN_ZOOM`: they show from magnification 0.8 in, a view 400
world units across -- x4 and x6 by default at 1360x768; `PEBBLES_MIN` /
`PEBBLES_MAX`, `PEBBLE_SIZE`, their colors), creatures smaller than
`CIRCLE_MIN_RADIUS` pixels drawn as squares, `SOIL` / `FERTILE_SOIL` (bare ground that never grows, and bare
ground that will regrow -- grazed out or lying fallow), `STUBBLE` (the shade of
grass grazed nearly bare -- under 1/8 full but at least `STUBBLE_MIN` --
that still feeds rabbits and voles; below it, bare soil), the fade of a
creature that starves (`STARVE_FADE_MS`, `STARVE_FADE_SHRINK`;
drawn under the living), `FOOD_HYSTERESIS` / `STUBBLE_HYSTERESIS` (how far
past a step boundary a square's food must go before its shade changes --
so a square being grazed doesn't flicker between two shades), how long
species names show
under the census (`LEGEND_MS`), how often the species panel's summary
may change (`SUMMARY_*`, `MOSTLY*`), and the colors of the soil, panels
and text (species' colors are in `species.py`). Aquarium mode -- no
overlays at start -- is the default starting view (below).

**Starting view** (`main.py`): `START_ZOOM` ("all"), `START_FOLLOW`
(False), `START_SPECIES` (None: sheep, the first) and `START_OVERLAYS`
(False: aquarium mode), or on the command line `--start-zoom LEVEL`
(as shown in the corner: `all`, `x2`, `x4`, `x6` with the default
zoom levels; `4` works too), `--follow` / `--no-follow`,
`--species NAME` (`sheep`, `deer`, `rabbit`, `vole`, `bison`, `fox`,
`hawk`, `wolf`, `cougar`, `bear`; `voles` works too) and
`--overlays` / `--no-overlays`. Follow at the closest level picks the
selected species' member nearest the middle of the world; at x2 it
follows everyone (the selected species shows once you zoom further in).
For example, to start following voles at x4 with the overlays on:
`python3 main.py --start-zoom x4 --follow --species vole --overlays`.
For a start at boot, put the options at the end of the `Exec=` line in
`predator-prey.desktop` or `ExecStart=` in `predator-prey.service`, or
change the `START_*` settings.

## Files

`main.py` (entry point, Pi settings), `platform_balance.py` (the Pi's
own balance), `pygame_canvas.py` (drawing),
`keyboard_input.py` (keys), `terminal_keys.py` (keys from a terminal or
`keys.py`), `keys.py` (remote keys) and `micropython.py` (a stand-in so the shared
code runs on regular Python) are the Pi's own. `controller.py`,
`world.py`, `camera.py`, `species.py`, `filters.py` and `render.py` are
the shared core, identical to the badge's. This folder is generated from
the `src/` tree (`python3 src/build.py pi`) -- edit there.

## Not yet checked on a Pi

- **Speed.** On a desktop computer a frame of the All view takes about
  1.5 ms (5 ms at worst) of the 33 ms available at 30 fps. A Pi 4 is
  perhaps 5-10x slower, which should still fit. Press `d` to see live fps;
  if it's low, try `--fps 20`. The simulation itself keeps its pace either
  way (it catches up rather than slowing down).
- **pygame 1.9 (Buster).** The drawing code sticks to what pygame 1.9
  accepts (checked here by running it with pygame 1.9's rules), but it
  has only actually run on pygame 2.
- **The two autostart routes** follow the standard Raspberry Pi OS setup
  but haven't been tried here. On Lite, if the service can't open the
  display, check that the user is in the `video`, `render` and `input`
  groups (`groups pi`).
- **Light and occupancy sensors** aren't hooked up yet.
