"""Camera: discrete zoom levels, D-pad pan, and follow mode.

Zoom is a small index-cycled list rather than continuous, since the control
surface is buttons, not an analog stick. Level 0 is always the whole-world
overview (the zoom that fits the entire world on screen); the remaining
levels are fixed magnifications above it.

Resolution independence: `zoom` is screen pixels per world unit, but the
levels and everything the user perceives (the "x2" label, how much wind
blows, when pebbles appear) are in terms of *magnification* -- how much
of the world is in view -- defined so that magnification 1 shows a view
REF_VIEW_W world units wide (320, so on the 320 px badge zoom and
magnification are the same number). Camera speeds are fractions of the
screen width per second, so they look the same on any display.

There is always a *focus species* (LEFT / RIGHT step through them in
census order; the census row outlines it). SELECT turns follow on or off
for it. While following, the zoom decides how:

- at the highest magnification it follows one individual (the camera eases
  toward it so its own steering jitter doesn't make the view twitch); the
  Select pad cycles through the members on screen;
- at the first level in (with at least three zoomed levels) it follows
  *everyone*: the camera glides toward the spot that keeps the most
  creatures on screen, rarer species counting for more (EVERYONE_*);
- between those it follows the whole species: the camera glides toward
  wherever the most members are near the current view, never jumping
  across the map (at the whole-world view there's nothing to move); at
  the first level in it moves like a Steadicam (SPECIES_GLIDE);
- if the followed individual dies, or the followed species dies out, the
  view waits a few seconds and then moves on to the next species in census
  order.

The touch D-pad pans the camera (manual_pan) unless an individual is being
followed -- then it steers that creature instead (see World.set_drive).
"""

import math

import species as sp
import world as world_mod

REF_VIEW_W = 320.0   # world units across the view at magnification 1
DETAIL_ZOOMS = (1.0, 2.0, 4.0)   # magnifications above the overview
# Speeds below are in screen widths per second (x 320 = badge pixels).
PAN_SPEED = 0.5    # so panning feels the same at every zoom
FOLLOW_EASE = 6.0  # higher = camera snaps to the followed creature faster
FOLLOW_MAX_SPEED = 1.875   # ...but glides (no jump) to a newly picked one
AUTO_FOLLOW_DELAY = 10.0  # seconds to linger after a death / extinction
# Following a species moves on to the next one (census order) after this
# many seconds, so a long-lived species doesn't hold the view for ever.
# (Following an individual lasts as long as it lives.)
SPECIES_FOLLOW_SECS = 600.0

# Species follow: the camera looks for members within this many view-sizes
# of where it is (so it tracks the local group rather than jumping), re-aims
# every SPECIES_AIM_EVERY seconds, and glides there at most this fast.
SPECIES_SEARCH = 1.5
# The camera frames members within a focus area -- this fraction of the
# screen, centred -- rather than the whole screen, so when members spread
# toward opposite edges it commits to one group and centres it.
SPECIES_FOCUS = 0.7
SPECIES_AIM_EVERY = 0.25
SPECIES_MAX_SPEED = 0.75
# Smooth motion when the followed group changes: the aim point slides to
# its new spot (time constant, seconds), and the camera follows it like a
# critically damped spring (stiffness in 1/s) with capped acceleration --
# so it eases into and out of every move instead of lurching.
SPECIES_AIM_SMOOTH = 0.6
SPECIES_SPRING = 2.5
SPECIES_MAX_ACCEL = 0.9375   # screen widths/s^2
# Per zoom level, the species-follow glide can be calmer: (aim smooth s,
# spring 1/s, max accel screen widths/s^2, max speed screen widths/s,
# accel ease s -- how long a change of acceleration takes to come in, so
# the camera leans into turns and stops instead of lurching -- and
# damping, 1 = critical; more keeps the eased camera from swinging past
# its aim). Levels not listed use the values above, no ease, damping 1.
# Level 1, the first in from the All view (the aquarium view on the Pi),
# is a Steadicam: heavy, slow to change speed or direction (v58: peak
# acceleration ~1/2.5, turning ~1/3.5 of the other levels'), but fast
# enough in the end (0.5 screen widths/s, ~160 world units/s at x1
# magnification) to outrun any creature. The cost: a fast-moving species
# (wolves) is out of view more often (~15% of the time, was ~1%).
# "Follow everyone": at the first level in (when there are at least three
# zoomed levels), follow keeps as many creatures of every kind on screen as
# it can, rather than one species. Each creature counts 1/sqrt(its
# species' head count), so a scene with a hunter or the bear in it beats a
# slightly bigger pile of voles. It looks again every EVERYONE_AIM_EVERY s
# (the Steadicam glide doesn't need more), and moves only for a spot that
# scores EVERYONE_STICK times the current one, so it doesn't dither. The
# window it scores is EVERYONE_FOCUS of the screen.
EVERYONE_AIM_EVERY = 60.0
EVERYONE_STICK = 1.30
EVERYONE_FOCUS = 0.7
SPECIES_GLIDE = {
    1: (1.5, 0.7, 0.06, 0.5, 0.6, 1.0),
}


class Camera:
    def __init__(self, world_width, world_height, screen_width, screen_height,
                 zoom_levels=None, relative=False):
        """`zoom_levels`: magnifications of the levels above the overview,
        in increasing order (default DETAIL_ZOOMS) -- or, with `relative`,
        how many times closer than the overview each is (the number shown
        in the corner: 2 = "x2"). Any that wouldn't show less than the
        overview already does are left out."""
        self.world_width = world_width
        self.world_height = world_height
        self.screen_width = screen_width
        self.screen_height = screen_height
        # Screen pixels per world unit at magnification 1.
        self.px_scale = screen_width / REF_VIEW_W
        fit = min(screen_width / world_width, screen_height / world_height)
        mags = sorted(zoom_levels) if zoom_levels else DETAIL_ZOOMS
        unit = fit if (relative and zoom_levels) else self.px_scale
        self.levels = (fit,) + tuple(z for z in (m * unit for m in mags)
                                     if z > fit * 1.05)
        self.zoom_index = 0
        self.zoom = self.levels[0]
        self.pan_x = world_width / 2.0
        self.pan_y = world_height / 2.0
        # Follow mode. follow_species is the species being followed (also
        # in individual mode, where it's the individual's species);
        # follow_id is the individual (-1 in species mode or while waiting).
        self.following = False
        self.follow_species = sp.MOBILE_IDS[0]   # the focus species
        self.follow_id = -1
        self.follow_serial = 0
        self.follow_number = 0     # its per-species number, for messages
        # After a death / extinction: seconds until the next species is
        # picked automatically (0 = not waiting), and what happened.
        self.next_follow_in = 0.0
        self.lost_species = -1
        self.next_species = -1
        self.lost_text = None
        self._aim_x = self.pan_x
        self._aim_y = self.pan_y
        self._aim_in = 0.0
        self._manual = False   # D-pad panning this frame (pauses species glide)
        # Species-follow motion state (see _glide_to_species).
        self._gliding = False
        self._smooth_x = self.pan_x
        self._smooth_y = self.pan_y
        self._vel_x = 0.0
        self._acc_x = self._acc_y = 0.0
        self._vel_y = 0.0
        # When each individual (by serial) was last picked, so the Select
        # pad cycles through all the visible members before repeating.
        self._picked = {}
        self._pick_count = 0
        self._species_secs = 0.0   # how long the current species has been followed

    # --- zoom -------------------------------------------------------------

    def magnification(self):
        """How magnified the view is, independent of the display (see
        the module docstring): 1 = REF_VIEW_W world units across."""
        return self.zoom / self.px_scale

    def zoom_label(self, index=None):
        """The level's name as shown: "all", or how many times closer it
        is than the All view ("x2", "x2.5", "x12", ...)."""
        index = self.zoom_index if index is None else index
        if index == 0:
            return "all"
        rel = self.levels[index] / self.levels[0]
        if rel >= 10.0:
            return "x%d" % int(rel + 0.5)
        return ("x%.1f" % (int(rel * 10.0 + 0.5) / 10.0)).rstrip("0").rstrip(".")

    def level_for(self, label):
        """The zoom level a name as shown in the corner means ("all",
        "x4" or just "4"), or -1 if there's no such level."""
        label = str(label).strip().lower()
        if label in ("all", "x1", "1"):
            return 0
        try:
            want = float(label[1:] if label.startswith("x") else label)
        except ValueError:
            return -1
        for index in range(1, len(self.levels)):
            if abs(self.levels[index] / self.levels[0] - want) <= 0.05 * want:
                return index
        return -1

    def start_view(self, world, index, follow, sid):
        """The view to start in: zoom level `index`, species `sid` as the
        focus, following (as SELECT would) or not."""
        self.follow_species = sid
        self._set_zoom(index)
        if follow:
            world.grid.rebuild(world.pool)   # not built before the first step
            self.toggle_follow(world)

    def is_overview(self):
        return self.zoom_index == 0

    def at_max_zoom(self):
        return self.zoom_index == len(self.levels) - 1

    def _set_zoom(self, index):
        self.zoom_index = index
        self.zoom = self.levels[index]
        self._aim_in = 0.0   # what to follow (and how) may have changed
        self._clamp_pan()

    def zoom_in(self, world):
        """One level in. In species follow, arriving at the highest
        magnification picks the member nearest the screen center."""
        if self.zoom_index >= len(self.levels) - 1:
            return False
        self._set_zoom(self.zoom_index + 1)
        if self.following and self.at_max_zoom() and self.follow_id < 0 and not self.waiting():
            self._follow_member_near_center(world)
        return True

    def zoom_out(self, world):
        """One level out. Leaving the highest magnification while following
        an individual switches to following its species."""
        if self.zoom_index == 0:
            return False
        self._set_zoom(self.zoom_index - 1)
        self._leave_individual(world)
        return True

    def _leave_individual(self, world):
        if self.follow_id >= 0 and not self.at_max_zoom():
            self._unwatch(world)
            self.follow_id = -1
            self._aim_in = 0.0

    def manual_pan(self, dir_x, dir_y, dt):
        """Touch D-pad: move the camera (each axis -1..1, so a light touch
        pans slowly). While it's held, species follow stops steering the
        camera; on release the camera glides back to the group."""
        if dir_x == 0.0 and dir_y == 0.0:
            return
        self._manual = True
        scale = PAN_SPEED * self.screen_width * dt / self.zoom
        self.pan_x += dir_x * scale
        self.pan_y += dir_y * scale
        self._clamp_pan()

    # --- follow mode -----------------------------------------------------

    def waiting(self):
        return self.next_follow_in > 0.0

    def species_mode(self):
        """Following a species (rather than an individual) right now --
        or, at the everyone level, everyone (see everyone_mode)."""
        return self.following and self.follow_id < 0 and not self.waiting()

    def everyone_level(self):
        """At the first level in, with at least three zoomed levels, follow
        means "follow everyone" (EVERYONE_*)."""
        return self.zoom_index == 1 and len(self.levels) >= 4

    def everyone_mode(self):
        """Following everyone right now."""
        return self.species_mode() and self.everyone_level()

    def focus_matters(self):
        """Whether the focus species means anything at this zoom: not in
        the All view or at the everyone level, where LEFT / RIGHT do
        nothing and the census bar doesn't mark it."""
        return self.zoom_index > 0 and not self.everyone_level()

    def toggle_follow(self, world):
        """SELECT: follow the focus species (an individual of it, nearest
        the screen center, at max zoom) -- or stop following."""
        if self.following:
            self._unwatch(world)
            self.stop_follow()
            return
        pool = world.pool
        sid = self.follow_species
        if pool.counts[sid] == 0:
            sid = next_species(pool.counts, sid, 1)
            if sid < 0:
                return
        self.follow_species = sid
        if self.at_max_zoom():
            self._follow_member_near_center(world)
        else:
            self._follow_species(sid)

    def step_species(self, world, step):
        """LEFT / RIGHT: the previous / next species in census order
        (skipping extinct ones, wrapping around) becomes the focus; if
        following, follow it -- at max zoom, its member nearest the one
        being followed (or the screen center). Does nothing (returns
        False) where the focus doesn't matter (focus_matters)."""
        if not self.focus_matters():
            return False
        pool = world.pool
        base = self.lost_species if self.waiting() else self.follow_species
        want = next_species(pool.counts, base, step)
        if want < 0:
            return False
        old = self.follow_species
        self.follow_species = want
        if not self.following:
            return True
        if not self.at_max_zoom():
            self._follow_species(want)
            return True
        if want == old and self.follow_id >= 0:
            self.next_member(world)   # the only species left: another of its kind
            return True
        if self.follow_id >= 0:
            fx, fy = pool.x[self.follow_id], pool.y[self.follow_id]
        else:
            fx, fy = self.pan_x, self.pan_y
        target = world.nearest_to(fx, fy, want)
        if target >= 0:
            self._follow_individual(world, target)
        return True

    def next_member(self, world):
        """Select pad, while following an individual: switch to another
        member of its species that's on screen -- the one picked longest
        ago (never-picked ones first, nearest first), so repeated taps go
        through all of them before coming back around."""
        if self.follow_id < 0:
            return
        pool = world.pool
        sid = self.follow_species
        x0, y0, x1, y1 = self.view_bounds()
        fx, fy = pool.x[self.follow_id], pool.y[self.follow_id]
        best = -1
        best_key = None
        for i in range(pool.capacity):
            if i == self.follow_id or not pool.alive[i] or pool.species[i] != sid:
                continue
            x, y = pool.x[i], pool.y[i]
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                continue
            key = (self._picked.get(pool.serial[i], 0), (x - fx) ** 2 + (y - fy) ** 2)
            if best_key is None or key < best_key:
                best, best_key = i, key
        if best >= 0:
            self._follow_individual(world, best)

    def reset(self, world):
        """Back to the whole-world view, following nothing."""
        if self.follow_id >= 0:
            self._unwatch(world)
        self.stop_follow()
        self._set_zoom(0)

    def stop_follow(self):
        self.following = False
        self.follow_id = -1
        self.next_follow_in = 0.0
        self.lost_text = None

    def _follow_individual(self, world, i):
        pool = world.pool
        if self.follow_id >= 0 and self.follow_id != i:
            self._unwatch(world)
        self._pick_count += 1
        self._picked[pool.serial[i]] = self._pick_count
        if len(self._picked) > 64:   # forget the oldest picks (long dead, mostly)
            for serial in sorted(self._picked, key=self._picked.get)[:32]:
                del self._picked[serial]
        self.following = True
        self.follow_id = i
        self.follow_serial = pool.serial[i]
        self.follow_number = pool.number[i]
        self.follow_species = pool.species[i]
        pool.watch = i
        pool.watch_died = 0
        self.next_follow_in = 0.0
        self.lost_text = None

    def _follow_species(self, sid):
        self._species_secs = 0.0
        self.following = True
        self.follow_id = -1
        self.follow_species = sid
        self.next_follow_in = 0.0
        self.lost_text = None
        self._aim_in = 0.0

    def _unwatch(self, world):
        if world.pool.watch == self.follow_id:
            world.pool.watch = -1
        world.pool.watch_died = 0

    def _follow_member_near_center(self, world):
        sid = self.follow_species
        target = world.nearest_to(self.pan_x, self.pan_y, sid) if world.pool.counts[sid] else -1
        if target >= 0:
            self._follow_individual(world, target)
        else:
            self._start_wait(world.pool, sid, "no %s left" % sp.PLURAL_BY_ID[sid])

    def _start_wait(self, pool, lost_sid, text):
        self.lost_text = text
        self.lost_species = lost_sid
        self.next_species = next_species(pool.counts, lost_sid, 1)
        self.follow_id = -1
        self.next_follow_in = AUTO_FOLLOW_DELAY

    def waiting_text(self):
        """Overlay lines while waiting to pick a new target, else None."""
        if not self.waiting():
            return None
        secs = int(self.next_follow_in + 0.999)
        if self.next_species < 0:
            return (self.lost_text, "waiting for survivors... %ds" % secs)
        if self.at_max_zoom():
            name = sp.NAMES[self.next_species]
            article = "an" if name[0] in "aeiou" else "a"
            return (self.lost_text, "following %s %s in %ds" % (article, name, secs))
        return (self.lost_text, "following %s in %ds" % (
            sp.PLURAL_BY_ID[self.next_species], secs))

    def update(self, world, dt, lead):
        """Call once per rendered frame before drawing. `lead` is the time
        since the last sim step, used to track the creature's interpolated
        (drawn) position rather than its last stepped one."""
        pool = world.pool
        glided = False
        if self.following and self.follow_id < 0 and not self.focus_matters():
            # Following everyone (or, in the All view, nothing in
            # particular): no species to lose, nothing to wait for, no
            # 10-minute turn.
            self.next_follow_in = 0.0
            self.lost_text = None
            if self.zoom_index == 0:
                pass                 # the whole world is in view already
            elif self._manual:
                self._aim_in = 0.0   # re-aim from wherever the user leaves it
            else:
                self._glide_to_species(world, dt)
                glided = True
        elif not self.following:
            pass
        elif self.waiting():
            # If the species lined up next dies out during the wait, move
            # on to the one after it.
            if self.next_species < 0 or pool.counts[self.next_species] == 0:
                start = self.next_species if self.next_species >= 0 else self.lost_species
                self.next_species = next_species(pool.counts, start, 1)
            self.next_follow_in -= dt
            if self.next_follow_in <= 0.0:
                self._resume(world)
        elif self.follow_id >= 0:
            i = self.follow_id
            if pool.watch_died or not pool.alive[i] or pool.serial[i] != self.follow_serial:
                # It died (its slot may already hold a newborn). Stay on the
                # spot for a while, then follow the next species.
                cause = world_mod.DEATH_NAMES.get(pool.watch_died, "died")
                self._start_wait(pool, self.follow_species, "%s #%d %s" % (
                    sp.NAMES[self.follow_species], self.follow_number, cause))
            else:
                tx = pool.x[i] + pool.vx[i] * lead
                ty = pool.y[i] + pool.vy[i] * lead
                self._glide(tx, ty, dt, FOLLOW_EASE, FOLLOW_MAX_SPEED * self.screen_width)
        else:
            sid = self.follow_species
            if pool.counts[sid] == 0:
                self._start_wait(pool, sid, "%s died out" % sp.PLURAL_BY_ID[sid])
            else:
                self._species_secs += dt
                if self._species_secs >= SPECIES_FOLLOW_SECS:
                    nxt = next_species(pool.counts, sid, 1)
                    if nxt >= 0 and nxt != sid:
                        self._follow_species(nxt)   # glides over to them
                    else:
                        self._species_secs = 0.0    # the only one left: stay
                if self._manual:
                    self._aim_in = 0.0   # re-aim from wherever the user leaves it
                else:
                    self._glide_to_species(world, dt)
                    glided = True
        self._gliding = glided
        self._manual = False
        self._clamp_pan()

    def _resume(self, world):
        """End of the wait: follow the lined-up species -- an individual of
        it (nearest to here) at max zoom, else the species."""
        pool = world.pool
        sid = self.next_species
        if sid < 0 or pool.counts[sid] == 0:
            self.next_follow_in = 1.0  # nobody alive; check again shortly
            return
        self.follow_species = sid
        if self.at_max_zoom():
            target = world.nearest_to(self.pan_x, self.pan_y, sid)
            if target >= 0:
                self._follow_individual(world, target)
            else:
                self.next_follow_in = 1.0
        else:
            self._follow_species(sid)

    def _glide_to_species(self, world, dt):
        if not self._gliding:
            # Starting (or resuming after the D-pad): from rest, here.
            self._smooth_x, self._smooth_y = self.pan_x, self.pan_y
            self._vel_x = self._vel_y = 0.0
            self._acc_x = self._acc_y = 0.0
        self._aim_in -= dt
        if self._aim_in <= 0.0:
            if self.everyone_level():
                self._aim_in = EVERYONE_AIM_EVERY
                aim = self._everyone_aim(world)
            else:
                self._aim_in = SPECIES_AIM_EVERY
                aim = self._species_aim(world)
            self._aim_x, self._aim_y = self._clamp_point(*aim)
        aim_smooth, w, accel, speed, ease, damp = SPECIES_GLIDE.get(
            self.zoom_index, (SPECIES_AIM_SMOOTH, SPECIES_SPRING, SPECIES_MAX_ACCEL,
                              SPECIES_MAX_SPEED, 0.0, 1.0))
        # The aim point slides rather than jumps...
        k = 1.0 - math.exp(-dt / aim_smooth)
        self._smooth_x += (self._aim_x - self._smooth_x) * k
        self._smooth_y += (self._aim_y - self._smooth_y) * k
        # ...and the camera follows it with a critically damped spring,
        # its acceleration and speed capped (in screen pixels).
        ax = w * w * (self._smooth_x - self.pan_x) - 2.0 * damp * w * self._vel_x
        ay = w * w * (self._smooth_y - self.pan_y) - 2.0 * damp * w * self._vel_y
        a_max = accel * self.screen_width / self.zoom
        a2 = ax * ax + ay * ay
        if a2 > a_max * a_max:
            s = a_max / math.sqrt(a2)
            ax *= s
            ay *= s
        if ease > 0.0:
            # Acceleration comes in gradually (and goes out the same way).
            k = 1.0 - math.exp(-dt / ease)
            self._acc_x += (ax - self._acc_x) * k
            self._acc_y += (ay - self._acc_y) * k
            ax, ay = self._acc_x, self._acc_y
        self._vel_x += ax * dt
        self._vel_y += ay * dt
        v_max = speed * self.screen_width / self.zoom
        v2 = self._vel_x * self._vel_x + self._vel_y * self._vel_y
        if v2 > v_max * v_max:
            s = v_max / math.sqrt(v2)
            self._vel_x *= s
            self._vel_y *= s
        self.pan_x += self._vel_x * dt
        self.pan_y += self._vel_y * dt

    def _glide(self, tx, ty, dt, ease, max_px_per_sec):
        """Ease the view toward (tx, ty), moving at most max_px_per_sec on
        screen, so the camera never jumps."""
        blend = min(1.0, dt * ease)
        mx = (tx - self.pan_x) * blend
        my = (ty - self.pan_y) * blend
        limit = max_px_per_sec / self.zoom * dt
        d2 = mx * mx + my * my
        if d2 > limit * limit:
            s = limit / (d2 ** 0.5)
            mx *= s
            my *= s
        self.pan_x += mx
        self.pan_y += my

    def _species_aim(self, world):
        """Where the camera should head when following a species: the
        position whose focus area (SPECIES_FOCUS of the screen) holds the
        most members, considering only members within SPECIES_SEARCH
        view-sizes of here (so it never jumps across the map), then nudged
        to centre the members it holds. It sticks with the group it's on
        unless another one is strictly bigger, so two equal groups don't
        make it dither. With none nearby, head for the nearest member."""
        pool = world.pool
        sid = self.follow_species
        alive, species, xs, ys = pool.alive, pool.species, pool.x, pool.y
        half_w = self.screen_width / 2.0 / self.zoom
        half_h = self.screen_height / 2.0 / self.zoom
        rx, ry = half_w * SPECIES_SEARCH, half_h * SPECIES_SEARCH
        fx, fy = half_w * SPECIES_FOCUS, half_h * SPECIES_FOCUS
        px, py = self.pan_x, self.pan_y
        near = []
        for i in range(pool.capacity):
            if alive[i] and species[i] == sid:
                x, y = xs[i], ys[i]
                if abs(x - px) <= rx and abs(y - py) <= ry:
                    near.append((x, y))
        if not near:
            j = world.nearest_to(px, py, sid)
            if j >= 0:
                return pool.x[j], pool.y[j]
            return px, py

        def held_by(cx, cy):
            n = 0
            for x, y in near:
                if abs(x - cx) <= fx and abs(y - cy) <= fy:
                    n += 1
            return n

        # Candidate centres: where the camera is aiming now, and each
        # nearby member. Score = members its focus area would hold.
        bx, by = self._aim_x, self._aim_y
        need = held_by(bx, by) + 1        # another group must be bigger
        for x, y in near:
            n = held_by(x, y)
            if n >= need:
                bx, by, need = x, y, n + 1
        # Centre the members that focus area holds.
        sx = sy = 0.0
        n = 0
        for x, y in near:
            if abs(x - bx) <= fx and abs(y - by) <= fy:
                sx += x
                sy += y
                n += 1
        if n == 0:
            return sum(x for x, _ in near) / len(near), sum(y for _, y in near) / len(near)
        return sx / n, sy / n

    def _everyone_aim(self, world):
        """Where the camera should head when following everyone: the spot
        whose window (EVERYONE_FOCUS of the screen) holds the most
        creatures, each weighted 1/sqrt(its species' head count), within
        SPECIES_SEARCH view-sizes of here; then the weighted centre of
        what that window holds. Counted per vegetation square and summed
        with a running-total table, so the cost doesn't grow with the
        population. Stays put unless a spot scores EVERYONE_STICK times
        better."""
        pool, food = world.pool, world.food
        cs, cols, rows = food.cell_size, food.cols, food.rows
        counts = pool.counts
        weight = [1.0 / math.sqrt(c) if c > 0 else 0.0 for c in counts]
        alive, species, xs, ys = pool.alive, pool.species, pool.x, pool.y
        grid = [0.0] * (cols * rows)
        inv = 1.0 / cs
        for i in range(pool.capacity):
            if alive[i]:
                gx = int(xs[i] * inv)
                gy = int(ys[i] * inv)
                if gx >= cols:
                    gx = cols - 1
                if gy >= rows:
                    gy = rows - 1
                grid[gy * cols + gx] += weight[species[i]]
        # Running totals: tot[(gy) * w1 + gx] = sum of squares above-left.
        w1 = cols + 1
        tot = [0.0] * (w1 * (rows + 1))
        for gy in range(rows):
            run = 0.0
            row, above, below = gy * cols, gy * w1, (gy + 1) * w1
            for gx in range(cols):
                run += grid[row + gx]
                tot[below + gx + 1] = tot[above + gx + 1] + run
        half_w = self.screen_width / 2.0 / self.zoom
        half_h = self.screen_height / 2.0 / self.zoom
        nx = min(cols, max(1, int(2.0 * half_w * EVERYONE_FOCUS * inv + 0.5)))
        ny = min(rows, max(1, int(2.0 * half_h * EVERYONE_FOCUS * inv + 0.5)))

        def score(gx, gy):        # window with top-left square (gx, gy)
            return (tot[(gy + ny) * w1 + gx + nx] - tot[gy * w1 + gx + nx]
                    - tot[(gy + ny) * w1 + gx] + tot[gy * w1 + gx])

        def corner(x, y):         # window centred on (x, y)
            gx = int(x * inv - nx * 0.5 + 0.5)
            gy = int(y * inv - ny * 0.5 + 0.5)
            return min(max(gx, 0), cols - nx), min(max(gy, 0), rows - ny)

        bx, by = corner(self._aim_x, self._aim_y)
        here = score(bx, by)
        best = here
        # Candidates: windows centred within SPECIES_SEARCH view-sizes.
        lo_x, lo_y = corner(self.pan_x - half_w * SPECIES_SEARCH, self.pan_y - half_h * SPECIES_SEARCH)
        hi_x, hi_y = corner(self.pan_x + half_w * SPECIES_SEARCH, self.pan_y + half_h * SPECIES_SEARCH)
        cx, cy = bx, by
        for gy in range(lo_y, hi_y + 1):
            for gx in range(lo_x, hi_x + 1):
                v = score(gx, gy)
                if v > best:
                    best, cx, cy = v, gx, gy
        if best > here * EVERYONE_STICK or here <= 0.0:
            bx, by = cx, cy
        # Centre what that window holds (weighted).
        x0, y0 = bx * cs, by * cs
        x1, y1 = x0 + nx * cs, y0 + ny * cs
        sx = sy = sw = 0.0
        for i in range(pool.capacity):
            if alive[i]:
                x, y = xs[i], ys[i]
                if x0 <= x < x1 and y0 <= y < y1:
                    wgt = weight[species[i]]
                    sx += x * wgt
                    sy += y * wgt
                    sw += wgt
        if sw <= 0.0:
            return self.pan_x, self.pan_y
        return sx / sw, sy / sw

    # --- geometry --------------------------------------------------------

    def _clamp_point(self, x, y):
        """(x, y) limited to where the view's centre can actually go."""
        px, py = self.pan_x, self.pan_y
        self.pan_x, self.pan_y = x, y
        self._clamp_pan()
        x, y = self.pan_x, self.pan_y
        self.pan_x, self.pan_y = px, py
        return x, y

    def _clamp_pan(self):
        half_w = (self.screen_width / 2.0) / self.zoom
        half_h = (self.screen_height / 2.0) / self.zoom
        if half_w * 2.0 >= self.world_width:
            self.pan_x = self.world_width / 2.0
        elif self.pan_x < half_w:
            self.pan_x = half_w
        elif self.pan_x > self.world_width - half_w:
            self.pan_x = self.world_width - half_w
        if half_h * 2.0 >= self.world_height:
            self.pan_y = self.world_height / 2.0
        elif self.pan_y < half_h:
            self.pan_y = half_h
        elif self.pan_y > self.world_height - half_h:
            self.pan_y = self.world_height - half_h

    def origin(self):
        """Screen position of world (0, 0): screen = world * zoom + origin."""
        return (self.screen_width / 2.0 - self.pan_x * self.zoom,
                self.screen_height / 2.0 - self.pan_y * self.zoom)

    def world_to_screen(self, wx, wy):
        ox, oy = self.origin()
        return wx * self.zoom + ox, wy * self.zoom + oy

    def view_bounds(self):
        """World-space (x0, y0, x1, y1) rectangle currently visible."""
        half_w = (self.screen_width / 2.0) / self.zoom
        half_h = (self.screen_height / 2.0) / self.zoom
        return (self.pan_x - half_w, self.pan_y - half_h,
                self.pan_x + half_w, self.pan_y + half_h)


def next_species(counts, sid, step):
    """The species after (step 1) or before (step -1) `sid` in census order
    (sp.MOBILE_IDS) that has living members, wrapping around; `sid` itself
    if it's the only one alive; -1 if nothing is alive."""
    ids = sp.MOBILE_IDS
    n = len(ids)
    pos = ids.index(sid) if sid in ids else (-1 if step > 0 else 0)
    for k in range(1, n + 1):
        cand = ids[(pos + step * k) % n]
        if counts[cand] > 0:
            return cand
    return -1
