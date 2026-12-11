"""Drawing: food grid, creatures, follow indicator, and a small UI overlay.

Device-independent: everything is drawn through a Canvas (see
CANVAS.md / platforms/*/..._canvas.py), which owns the display, its font
and its colour format. Colours here are plain (r, g, b[, a]) tuples,
converted once by the canvas when the Renderer is made.

Sizes: world-to-screen scale comes from the camera's zoom; fixed UI sizes
(dots, paddings, the energy bar, the wind compass, ring offsets) are
badge-sized pixels multiplied by `ui_scale` (a whole number: 1 on the
badge, larger on big screens). Text size is the canvas font's.

Smoothness: the simulation steps at a fixed rate that's lower than the
display rate, so creatures are drawn at their extrapolated position
(position + velocity * time since the last step) instead of jumping once
per step.

Cost: in the whole-world overview every food cell is visible (1200 of
them), so the food layer is rendered into a tiny one-pixel-per-cell image
that's refreshed only when the food grid regrows, and blitted scaled up in
one call. At any zoomed level (even one below x1) only part of the world
is visible, and its cells are drawn directly as rectangles. Creatures are drawn as plain rectangles when
they're only a few pixels across, which is far cheaper than vector circles.
"""

import math

import micropython

import species as sp
import world as world_mod

BG = (18, 20, 15)
TEXT = (235, 235, 235)
DIM_TEXT = (160, 160, 160)
PANEL = (0, 0, 0, 150)
FOLLOW_RING = (255, 255, 255)
FOCUS_DIM = (120, 120, 120)
WIND_BG = (0, 0, 0, 140)
WIND_RING = (120, 170, 220)
WIND_ARROW = (200, 230, 255)
WIND_RADIUS = 10            # px (x ui_scale)

# Food shading: a ramp from sparse to lush in FOOD_LEVELS steps; the
# lowest step (under 1/8 full) is bare soil below world.GRAZE_MIN, and
# STUBBLE from there -- grazed nearly bare but still feeding rabbits and
# voles (they graze down to 0.08-0.1), which used to look as barren as
# the bare land around it (v80).
FOOD_LEVELS = 8
SOIL = (42, 35, 26)          # bare and barren: ground that never grows grass
FERTILE_SOIL = (56, 41, 27)  # bare but fertile: grazed out or fallow, will regrow (v95)
STUBBLE = (46, 45, 28)
STUBBLE_MIN = world_mod.GRAZE_MIN
# Landmarks: pebbles on bare soil, so camera movement stays visible when
# there's little vegetation on screen. Positions are fixed per square.
LANDMARK_MIN_ZOOM = 0.8     # drawn at this magnification and closer (Pi x4, x6;
                            # badge x2, x5, x8)
PEBBLE_LIGHT = (50, 43, 33)  # each pebble is light or dark...
PEBBLE_DARK = (34, 28, 19)   # ...at random, about half each
PEBBLES_MIN = 1             # pebbles per bare square: MIN..MAX at random
PEBBLES_MAX = 3
PEBBLE_SIZE = 1.0           # small pebble size, world units (never under 1 px)
PEBBLE_SIZE_BIG = 1.6       # big pebble size; about half are big
PEBBLE_INSET = 1.0          # pebbles stay at least this far inside their square,
                            # world units (so none touch a grassy neighbour)
FOOD_RAMP = [SOIL]
for _i in range(1, FOOD_LEVELS):
    _t = (_i - 1) / (FOOD_LEVELS - 2)
    FOOD_RAMP.append((
        int(46 + (22 - 46) * _t),
        int(58 + (125 - 58) * _t),
        int(30 + (42 - 30) * _t),
    ))
FOOD_RAMP.append(STUBBLE)    # index FOOD_LEVELS
FOOD_RAMP.append(FERTILE_SOIL)  # index FOOD_LEVELS + 1: bare, but its cap reaches GRAZE_MIN
# A square's shade changes only once its food is clearly past the step
# boundary: by FOOD_HYSTERESIS of a step (STUBBLE_HYSTERESIS of full at
# the bare-soil edge, so barren land never sticks as stubble). A square
# being grazed is eaten and regrows at once, and hovering at a boundary
# its shade used to flicker between two steps (v82).
FOOD_HYSTERESIS = 0.25
STUBBLE_HYSTERESIS = 0.005


@micropython.native
def _update_levels(amount, cap, shown, n, lo, hi, scale, top, stubble):
    """The shade (palette index) of every square into `shown`, keeping a
    square's current one while its food stays within lo..hi of it. Bare
    ground is SOIL if barren, FERTILE_SOIL if its cap lets grass regrow."""
    for i in range(n):
        a = amount[i]
        L = shown[i]
        if lo[L] <= a < hi[L]:
            continue
        L = int(a * scale)
        if L > top:
            L = top
        elif L == 0:
            if a >= stubble:
                L = top + 1
            elif cap[i] >= stubble:
                L = top + 2
        shown[i] = L

EXTINCT = (90, 90, 90)
LEGEND_MS = 10000   # species names under the census for this long after start
CENSUS_DOT = 5      # px (x ui_scale)
CIRCLE_MIN_RADIUS = 2.5  # px: smaller creatures are drawn as squares
# A creature that starves fades into the ground under it over this long,
# shrinking to STARVE_FADE_SHRINK of its size (v80; it used to blink out).
# The shade changes every frame (v83; 6 steps looked jerky), and it's drawn
# under the living, so it never hides another creature.
STARVE_FADE_MS = 1500
STARVE_FADE_SHRINK = 0.5
# The smallest a creature is drawn: this many badge pixels across per unit
# of its species' radius (x creature_min_scale), so the minimum keeps the
# species' sizes in order (a vole stays smaller than a sheep). Below
# 2 x CIRCLE_MIN_RADIUS across it's a square of the same area as that
# circle (SQUARE_SIDE of its width; a square as wide as a circle looks
# bigger), at least SQUARE_MIN_PX.
CREATURE_MIN_PER_RADIUS = 1.1
SQUARE_SIDE = 0.886
SQUARE_MIN_PX = 2
FOOD_IMAGE_REFRESH_STEPS = 2  # food.version changes between overview refreshes

INFO_BAR_W = 60     # px (x ui_scale)
ENERGY_TRACK = (70, 70, 70)
ENERGY_LOW = (220, 80, 60)
ENERGY_OK = (120, 200, 90)

# Species activity summary: a slowly averaged share of members in each
# state, turned into a phrase that changes at most every SUMMARY_EVERY_MS.
SUMMARY_SMOOTH_MS = 4000.0
SUMMARY_EVERY_MS = 3000
MOSTLY = 0.6      # one activity at least this share: "mostly grazing"...
MOSTLY_KEEP = 0.5  # ...and it stays "mostly" until it drops below this


@micropython.native
def _draw_food_cells(cv, palette, world, camera, landmarks, shown):
    food = world.food
    size = food.cell_size
    zoom = camera.zoom
    cell_px = size * zoom
    ox, oy = camera.origin()
    x0, y0, x1, y1 = camera.view_bounds()
    cols, rows = food.cols, food.rows
    gx0 = max(0, int(x0 // size))
    gy0 = max(0, int(y0 // size))
    gx1 = min(cols - 1, int(x1 // size))
    gy1 = min(rows - 1, int(y1 // size))
    set_color = cv.set_color
    rect_ = cv.rect
    # Pixel edges of the visible squares: square k covers [edge k, edge
    # k+1), so they tile with no seams; the last one reaches a pixel past
    # its fractional edge.
    w = int(cell_px) + 1
    xe = [int(gx * cell_px + ox) for gx in range(gx0, gx1 + 1)]
    xe.append(xe[-1] + w)
    ye = [int(gy * cell_px + oy) for gy in range(gy0, gy1 + 1)]
    ye.append(ye[-1] + w)
    # Most squares are bare soil: one fill for all of them, then only the
    # vegetated ones, with a run of same-shade squares in a row as one
    # fill. (Per-call overhead, not area, is what costs on big screens.)
    set_color(palette[0])
    rect_(xe[0], ye[0], xe[-1] - xe[0], ye[-1] - ye[0])
    current = 0
    n = gx1 - gx0 + 1
    for j in range(gy1 - gy0 + 1):
        row = (gy0 + j) * cols + gx0
        sy = ye[j]
        h = ye[j + 1] - sy
        k = 0
        while k < n:
            level = shown[row + k]
            if level == 0:
                k += 1
                continue
            start = k
            k += 1
            while k < n and shown[row + k] == level:
                k += 1
            if level != current:
                current = level
                set_color(palette[level])
            rect_(xe[start], sy, xe[k] - xe[start], h)
    if landmarks is not None:
        _draw_landmarks(cv, landmarks, food, gx0, gy0, gx1, gy1, ox, oy, zoom)


@micropython.native
def _draw_landmarks(cv, shades, food, gx0, gy0, gx1, gy1, ox, oy, zoom):
    """A few pebbles on each bare-soil square, so camera movement stays
    visible when there's little vegetation on screen (only at the closer
    zoom levels, where a view spans just a few squares). Their number,
    places, sizes and shades come from a fixed hash of the square, so they
    never move or flicker and nothing is stored; grass hides them."""
    size = food.cell_size
    cell_px = size * zoom
    amount = food.amount
    cols = food.cols
    bare = food.max_amount * STUBBLE_MIN   # pebbles on bare soil only
    set_color = cv.set_color
    rect_ = cv.rect
    light, dark = shades
    # Light pebbles now, dark ones after: one colour change each, not one
    # per pebble (v92: ~320 a frame at the badge's x2).
    set_color(light)
    darks = []
    for gy in range(gy0, gy1 + 1):
        row = gy * cols
        for gx in range(gx0, gx1 + 1):
            if amount[row + gx] >= bare:
                continue
            h = (gx * 92821 + gy * 68917 + 12345) % 65537
            n = PEBBLES_MIN + h % (PEBBLES_MAX - PEBBLES_MIN + 1)
            bx = gx * cell_px + ox
            by = gy * cell_px + oy
            for _ in range(n):
                h = (h * 75 + 74) % 65537
                fx = (h & 255) / 256.0
                h = (h * 75 + 74) % 65537
                fy = (h & 255) / 256.0
                h = (h * 75 + 74) % 65537
                ps = PEBBLE_SIZE_BIG if h & 1 else PEBBLE_SIZE
                s = int(ps * zoom + 0.5) or 1
                # Place it so the whole pebble fits inside the square, inset.
                span = (size - 2.0 * PEBBLE_INSET - ps) * zoom
                px = int(bx + PEBBLE_INSET * zoom + fx * span)
                py = int(by + PEBBLE_INSET * zoom + fy * span)
                if h & 2:
                    darks.append((px, py, s))
                else:
                    rect_(px, py, s, s)
    if darks:
        set_color(dark)
        for px, py, s in darks:
            rect_(px, py, s, s)


@micropython.native
def _draw_species(cv, col, min_px, pool, sid, zoom, ox, oy, lead, bounds, edges):
    x0, y0, x1, y1 = bounds
    radius = sp.RADIUS[sid] * zoom
    alive = pool.alive
    species = pool.species
    xs, ys, vxs, vys = pool.x, pool.y, pool.vx, pool.vy
    cv.set_color(col)
    d = 2.0 * radius
    if d < min_px:
        d = min_px
    if d >= 2.0 * CIRCLE_MIN_RADIUS:
        radius = d * 0.5
        circle = cv.circle
        for i in range(pool.capacity):
            if not alive[i] or species[i] != sid:
                continue
            x = xs[i] + vxs[i] * lead
            y = ys[i] + vys[i] * lead
            if x < x0 or x > x1 or y < y0 or y > y1:
                continue
            circle(x * zoom + ox, y * zoom + oy, radius)
    else:
        px = int(d * SQUARE_SIDE + 0.5)
        if px < SQUARE_MIN_PX:
            px = SQUARE_MIN_PX
        half = px * 0.5
        ex0, ey0, ex1, ey1 = edges
        floor = math.floor
        rect_ = cv.rect
        for i in range(pool.capacity):
            if not alive[i] or species[i] != sid:
                continue
            x = xs[i] + vxs[i] * lead
            y = ys[i] + vys[i] * lead
            if x < x0 or x > x1 or y < y0 or y > y1:
                continue
            # Round down, not toward zero (int(-0.8) is 0: that pinned
            # squares a pixel inside the left / top edge).
            sx = floor(x * zoom + ox - half)
            sy = floor(y * zoom + oy - half)
            # Keep the square inside the *world* (so one against the
            # boundary shows whole in the All view), not the screen: at
            # the screen's edge it slides off, cut by the canvas, like a
            # circle (clamping to the screen made squares stick there).
            if sx < ex0:
                sx = ex0
            elif sx > ex1 - px:
                sx = ex1 - px
            if sy < ey0:
                sy = ey0
            elif sy > ey1 - px:
                sy = ey1 - px
            rect_(sx, sy, px, px)


class Renderer:
    def __init__(self, canvas, ui_scale=1, creature_min_scale=None):
        self.cv = canvas
        self.s = ui_scale
        c = canvas.color
        self.bg = c(BG)
        self.text = c(TEXT)
        self.dim = c(DIM_TEXT)
        self.panel = c(PANEL)
        self.follow_ring = c(FOLLOW_RING)
        self.focus_dim = c(FOCUS_DIM)
        self.wind_bg = c(WIND_BG)
        self.wind_ring = c(WIND_RING)
        self.wind_arrow = c(WIND_ARROW)
        self.extinct = c(EXTINCT)
        self.energy_track = c(ENERGY_TRACK)
        self.energy_low = c(ENERGY_LOW)
        self.energy_ok = c(ENERGY_OK)
        self.food = [c(rgb) for rgb in FOOD_RAMP]
        self.pebbles = (c(PEBBLE_LIGHT), c(PEBBLE_DARK))
        self.species = [c(rgb) if rgb is not None else None for rgb in sp.COLOR_BY_ID]
        # Minimum on-screen width (pixels) per species, so creatures stay
        # visible in the overview: CREATURE_MIN_PER_RADIUS badge pixels per
        # unit of radius, times creature_min_scale (default: ui_scale).
        m = ui_scale if creature_min_scale is None else creature_min_scale
        self.min_px = [0.0] * sp.COUNT
        for sid in sp.MOBILE_IDS:
            self.min_px[sid] = m * CREATURE_MIN_PER_RADIUS * sp.RADIUS[sid]
        self._food_image = None
        self._food_image_version = -100
        self._shown = None             # each square's shade (food_levels)
        self._shown_version = None
        self._food_image_ok = True
        self._summary = {"sid": -1, "share": None, "text": "", "at": 0, "then": 0,
                         "mostly": -1, "pair": None}

    # --- world ------------------------------------------------------------

    def food_levels(self, food):
        """Every square's shade (palette index), with hysteresis (see
        FOOD_HYSTERESIS); updated once per sim step."""
        n = food.cols * food.rows
        if self._shown is None or len(self._shown) != n:
            self._shown = bytearray(n)          # all soil: recomputed below
            self._shown_version = None
            m = food.max_amount
            step = m / FOOD_LEVELS
            h = step * FOOD_HYSTERESIS
            hs = m * STUBBLE_HYSTERESIS
            stub = STUBBLE_MIN * m
            top = FOOD_LEVELS - 1
            lo = [0.0] * (FOOD_LEVELS + 2)
            hi = [0.0] * (FOOD_LEVELS + 2)
            lo[0], hi[0] = -1.0, stub + hs                  # soil
            lo[top + 1], hi[top + 1] = stub - hs, step + h  # stubble
            lo[top + 2], hi[top + 2] = -1.0, stub + hs      # fertile soil
            for k in range(1, FOOD_LEVELS):
                lo[k] = k * step - h
                hi[k] = (k + 1) * step + h
            hi[top] = 1e9
            self._levels_lo, self._levels_hi = lo, hi
            # First time: every square's shade from scratch (no "keep the
            # current one" -- all start as soil, and a fertile square that's
            # bare would otherwise stay barren-coloured until it regrew).
            nowhere = [1e9] * (FOOD_LEVELS + 2)
            _update_levels(food.amount, food.cap, self._shown, n, nowhere, [-1e9] * (FOOD_LEVELS + 2),
                           FOOD_LEVELS / m, top, stub)
            self._shown_version = food.version
        if food.version != self._shown_version:
            self._shown_version = food.version
            _update_levels(food.amount, food.cap, self._shown, n, self._levels_lo, self._levels_hi,
                           FOOD_LEVELS / food.max_amount, FOOD_LEVELS - 1,
                           STUBBLE_MIN * food.max_amount)
        return self._shown

    def _draw_food_overview(self, world, camera):
        """One scaled blit of a cols x rows image; returns False if the
        canvas can't do it, so the caller can fall back to per-cell
        rectangles."""
        food = world.food
        try:
            if self._food_image is None:
                self._food_image = self.cv.new_image(food.cols, food.rows)
            if food.version - self._food_image_version >= FOOD_IMAGE_REFRESH_STEPS:
                self._food_image_version = food.version
                img = self._food_image
                set_color = img.set_color
                put = img.put
                cols = food.cols
                shown = self.food_levels(food)
                palette = self.food
                current = -1
                for gy in range(food.rows):
                    row = gy * cols
                    for gx in range(cols):
                        level = shown[row + gx]
                        if level != current:
                            current = level
                            set_color(palette[level])
                        put(gx, gy)
            ox, oy = camera.origin()
            span = food.cell_size * camera.zoom
            # Size from the rounded far edges, so a world a fraction of a
            # pixel narrower than the screen still reaches its edges.
            x0, y0 = int(ox), int(oy)
            self.cv.blit(self._food_image, x0, y0,
                         int(ox + food.cols * span + 0.5) - x0,
                         int(oy + food.rows * span + 0.5) - y0)
            return True
        except Exception as exc:
            print("predator_prey: food image disabled:", exc)
            self._food_image_ok = False
            return False

    def _draw_creatures(self, world, camera, lead):
        cv = self.cv
        s = self.s
        pool = world.pool
        zoom = camera.zoom
        ox, oy = camera.origin()
        x0, y0, x1, y1 = camera.view_bounds()
        margin = 6.0 * s / zoom
        bounds = (x0 - margin, y0 - margin, x1 + margin, y1 + margin)
        base_ox, base_oy = ox, oy
        # Everything on screen is being blown by the wind, so include the
        # wind's drift in the between-steps extrapolation too.
        if world.wind_active():
            drift = world.wind_drift * lead
            ox += world.wind_x * drift * zoom
            oy += world.wind_y * drift * zoom
        # The world's edges on screen (without the wind's drift).
        edges = (int(base_ox), int(base_oy), int(world.width * zoom + base_ox),
                 int(world.height * zoom + base_oy))
        colors = self.species
        min_px = self.min_px
        # The just-starved, fading, at the bottom: under every living one.
        if world.starved:
            self._draw_starved(world, zoom, ox, oy, bounds)
        # Grazers first, then hunters, apex last, so hunters are drawn on top.
        for sid in sp.DRAW_ORDER:
            if pool.counts[sid]:
                _draw_species(cv, colors[sid], min_px[sid], pool, sid, zoom,
                              ox, oy, lead, bounds, edges)

        # The followed creature is redrawn on top with its ring. It's immune
        # to wind, so it's placed without the wind's drift.
        follow_id = camera.follow_id
        if follow_id >= 0 and pool.alive[follow_id]:
            sid = pool.species[follow_id]
            sx = (pool.x[follow_id] + pool.vx[follow_id] * lead) * zoom + base_ox
            sy = (pool.y[follow_id] + pool.vy[follow_id] * lead) * zoom + base_oy
            r = max(3.0 * s, sp.RADIUS[sid] * zoom)
            cv.set_color(self.follow_ring)
            if world.is_driven(follow_id):
                # God mode: a second, outer ring while the D-pad steers it.
                cv.ring(sx, sy, r + 7.0 * s)
            cv.circle(sx, sy, r + 3.0 * s)
            cv.set_color(colors[sid])
            cv.circle(sx, sy, r + 1.0 * s)

    def _draw_starved(self, world, zoom, ox, oy, bounds):
        """Creatures that just starved, fading into the ground under them
        (STARVE_FADE_*)."""
        cv = self.cv
        food = world.food
        now = world.now_ms
        x0, y0, x1, y1 = bounds
        for x, y, sid, t in world.starved:
            age = now - t
            if age >= STARVE_FADE_MS or x < x0 or x > x1 or y < y0 or y > y1:
                continue
            f = age / float(STARVE_FADE_MS)     # 0 -> 1, every frame
            gx = min(food.cols - 1, int(x / food.cell_size))
            gy = min(food.rows - 1, int(y / food.cell_size))
            g = FOOD_RAMP[self.food_levels(food)[gy * food.cols + gx]]
            c = sp.COLOR_BY_ID[sid]
            col = cv.color((int(c[0] + (g[0] - c[0]) * f), int(c[1] + (g[1] - c[1]) * f),
                            int(c[2] + (g[2] - c[2]) * f)))
            # Its size as drawn alive (see _draw_species), shrinking.
            d = 2.0 * sp.RADIUS[sid] * zoom
            if d < self.min_px[sid]:
                d = self.min_px[sid]
            d *= 1.0 - (1.0 - STARVE_FADE_SHRINK) * f
            sx = x * zoom + ox
            sy = y * zoom + oy
            cv.set_color(col)
            if d >= 2.0 * CIRCLE_MIN_RADIUS:
                cv.circle(sx, sy, d * 0.5)
            else:
                px = int(d * SQUARE_SIDE + 0.5)
                if px < SQUARE_MIN_PX:
                    px = SQUARE_MIN_PX
                cv.rect(int(sx - px * 0.5), int(sy - px * 0.5), px, px)

    # --- overlays ---------------------------------------------------------

    def _draw_wind(self, world):
        """Small compass in the top-right corner while wind is blowing:
        the arrow points where creatures are being pushed, its length shows
        the strength."""
        if not world.wind_active():
            return
        cv = self.cv
        s = self.s
        wx, wy = world.wind_x, world.wind_y
        mag = math.sqrt(wx * wx + wy * wy)
        r = WIND_RADIUS * s
        cx = cv.width - r - 4 * s
        cy = 22 * s + r  # just under the status bar
        cv.set_color(self.wind_bg)
        cv.circle(cx, cy, r + s)
        cv.set_color(self.wind_ring)
        cv.ring(cx, cy, r + s)
        length = (r - 2 * s) * (0.35 + 0.65 * min(1.0, mag))
        ux, uy = wx / mag, wy / mag
        tx, ty = cx + ux * length, cy + uy * length
        sx, sy = cx - ux * length * 0.6, cy - uy * length * 0.6
        cv.set_color(self.wind_arrow)
        cv.line(sx, sy, tx, ty)
        # Arrowhead: two short strokes swept back from the tip.
        hx, hy = ux * 4.0 * s, uy * 4.0 * s
        cv.line(tx, ty, tx - hx - hy * 0.8, ty - hy + hx * 0.8)
        cv.line(tx, ty, tx - hx + hy * 0.8, ty - hy - hx * 0.8)

    def _draw_census(self, world, line_h, right, legend, marked, following):
        """Status bar: a colored dot and head count per species, in food-web
        order; extinct species are greyed out. Squeezes to fit `right`. With
        `legend`, a second row names each column. The species in `marked`
        (the focus species; at the everyone level, those on screen) get an
        outline, bright if `following`, dim if not. Returns the bar height."""
        cv = self.cv
        s = self.s
        counts = world.pool.counts
        ids = sp.MOBILE_IDS
        slot = (right - 4 * s) // len(ids)
        height = line_h + 6 * s
        if legend:
            cv.set_color(self.panel)
            cv.rect(0, height, cv.width, line_h + 4 * s)
        x = 4 * s
        dot = CENSUS_DOT * s
        pad = 3 * s
        dot_y = pad + (line_h - dot) // 2
        for sid in ids:
            n = counts[sid]
            cv.set_color(self.species[sid] if n else self.extinct)
            cv.rect(x, dot_y, dot, dot)
            if marked[sid]:
                # A thin outline around its dot, like the ring around a
                # followed individual -- dim when not following.
                cv.set_color(self.follow_ring if following else self.focus_dim)
                o = dot + 4 * s
                cv.rect(x - 2 * s, dot_y - 2 * s, o, s)
                cv.rect(x - 2 * s, dot_y + dot + s, o, s)
                cv.rect(x - 2 * s, dot_y - 2 * s, s, o)
                cv.rect(x + dot + s, dot_y - 2 * s, s, o)
            cv.set_color(self.text if n else self.extinct)
            cv.text(str(n), x + dot + 2 * s, pad)
            if legend:
                cv.set_color(self.species[sid])
                cv.text(sp.NAMES[sid][:4], x, height + s)
            x += slot
        return height + (line_h + 4 * s if legend else 0)

    def _draw_overlay(self, world, camera, show_debug, show_overlays, stats, message):
        """Census bar, notices and the follow info panel (all only with
        `show_overlays`), plus the debug panel (its own toggle)."""
        _, line_h = self.cv.measure_text("0")
        # At the everyone level, who's on screen (census marks, info panel).
        seen = self._on_screen(world, camera) if (show_overlays and camera.everyone_level()) else None
        if show_overlays:
            self._draw_top(world, camera, show_debug, message, line_h, seen)
        if show_debug:
            bottom = self._draw_debug(world, stats, line_h)
        else:
            bottom = self.cv.height
        if show_overlays:
            if camera.zoom_index == 0:
                pass   # the All view: no follow info (nothing is followed)
            elif camera.everyone_mode():
                self._draw_everyone_info(world, seen, bottom, line_h)
            elif camera.species_mode():
                self._draw_species_info(world, camera, bottom, line_h)
            else:
                self._draw_info(world, camera.follow_id, bottom, line_h)

    def _on_screen(self, world, camera):
        """Head count per species of the creatures in view."""
        pool = world.pool
        x0, y0, x1, y1 = camera.view_bounds()
        seen = [0] * sp.COUNT
        for i in range(pool.capacity):
            if pool.alive[i] and x0 <= pool.x[i] <= x1 and y0 <= pool.y[i] <= y1:
                seen[pool.species[i]] += 1
        return seen

    def _draw_top(self, world, camera, show_debug, message, line_h, seen=None):
        cv = self.cv
        s = self.s
        width_px = cv.width
        zoom_label = camera.zoom_label()   # "all", or relative to it: "x2.3"
        cv.set_color(self.panel)
        cv.rect(0, 0, width_px, line_h + 6 * s)
        zoom_w, _ = cv.measure_text(zoom_label)
        # Census marks: the focus species where it matters; at the everyone
        # level the species on screen; in the All view none.
        if seen is not None:
            marked = [n > 0 for n in seen]
        else:
            marked = [False] * sp.COUNT
            if camera.focus_matters():
                marked[camera.follow_species] = True
        bar_h = self._draw_census(world, line_h, width_px - zoom_w - 10 * s,
                                  show_debug or world.now_ms < LEGEND_MS,
                                  marked, camera.following)
        cv.set_color(self.dim)
        cv.text(zoom_label, width_px - zoom_w - 4 * s, 3 * s)

        # Under the status bar: after a followed creature dies, what happened
        # and a countdown to the automatic switch; then any short message
        # ("shake!", "wolves are back").
        top = bar_h
        waiting = camera.waiting_text()
        if waiting:
            cv.set_color(self.panel)
            cv.rect(0, top, width_px, len(waiting) * (line_h + s) + 4 * s)
            y = top + 2 * s
            for k, text in enumerate(waiting):
                width, _ = cv.measure_text(text)
                cv.set_color(self.text if k == 0 else self.dim)
                cv.text(text, (width_px - width) // 2, y)
                y += line_h + s
            top = y + 2 * s
        if message:
            width, _ = cv.measure_text(message)
            x = (width_px - width) // 2
            cv.set_color(self.panel)
            cv.rect(x - 6 * s, top, width + 12 * s, line_h + 4 * s)
            cv.set_color(self.text)
            cv.text(message, x, top + 2 * s)

    def _draw_debug(self, world, stats, line_h):
        """Debug panel at the bottom of the screen; returns its top edge."""
        cv = self.cv
        s = self.s
        lines = [
            "fps %.1f  frame %.1fms" % (stats["fps"], stats["frame_ms"]),
            "sim %.1fms x%d  draw %.1fms" % (stats["step_ms"], stats["steps"], stats["draw_ms"]),
            "mem %dk  wind %.2f,%.2f  shake %.2f" % (stats["mem_k"], world.wind_x, world.wind_y, stats["shake"]),
        ]
        if world.light is not None or world.occupied is not None:
            lines.append("light %s  occupied %s" % (
                "-" if world.light is None else "%.2f" % world.light,
                "-" if world.occupied is None else ("yes" if world.occupied else "no")))
        if stats["pad"] is not None:
            lines.append(stats["pad"])
        top = cv.height - len(lines) * (line_h + s) - 4 * s
        cv.set_color(self.panel)
        cv.rect(0, top, cv.width, cv.height - top)
        y = top + 2 * s
        cv.set_color(self.text)
        for text in lines:
            cv.text(text, 4 * s, y)
            y += line_h + s
        return top

    def _activity_summary(self, world, sid, tally, count):
        s = self._summary
        if count <= 0:
            return s["text"] if s["sid"] == sid else ""
        now = world.now_ms
        n = len(tally)
        if s["sid"] != sid or s["share"] is None:
            s["sid"] = sid
            s["share"] = [t / count for t in tally]
            s["at"] = -SUMMARY_EVERY_MS          # describe it right away
            s["mostly"] = -1
            s["pair"] = None
        else:
            k = min(1.0, (now - s["then"]) / SUMMARY_SMOOTH_MS)
            share = s["share"]
            for j in range(n):
                share[j] += (tally[j] / count - share[j]) * k
        s["then"] = now
        if now - s["at"] < SUMMARY_EVERY_MS:
            return s["text"]
        s["at"] = now
        share = s["share"]
        order = sorted(range(n), key=lambda j: -share[j])
        a, b = order[0], order[1]
        names = world_mod.STATE_NAMES
        m = s["mostly"]
        now_top = 0
        for j in range(n):
            if tally[j] > tally[now_top]:
                now_top = j
        if tally[now_top] == count:
            s["mostly"] = -1
            text = names[now_top]                 # all doing the same thing now
        elif count == 2:
            # A pair is never "mostly" anything: name both activities.
            s["mostly"] = -1
            x = now_top
            y = [j for j in range(n) if tally[j] and j != x][0]
            pair = s["pair"]
            if pair is None or set(pair) != {x, y}:
                pair = (x, y)
            s["pair"] = pair
            text = "%s and %s" % (names[pair[0]], names[pair[1]])
        elif m >= 0 and m == a and share[a] >= MOSTLY_KEEP:
            text = "mostly " + names[a]          # still mostly the same thing
        elif share[a] >= MOSTLY:
            s["mostly"] = a
            text = "mostly " + names[a]
        elif share[a] + share[b] >= MOSTLY:
            s["mostly"] = -1
            pair = s["pair"]
            if pair is None or set(pair) != {a, b}:
                pair = (a, b)                     # keep the old order if same pair
            s["pair"] = pair
            text = "%s and %s" % (names[pair[0]], names[pair[1]])
        else:
            s["mostly"] = -1
            text = ""                             # too mixed to sum up
        s["text"] = text
        return text

    def _draw_species_info(self, world, camera, bottom, line_h):
        """Info panel while following a species, just above `bottom`:
            Wolves  4 of 6 on screen
            mostly chasing"""
        cv = self.cv
        s = self.s
        pool = world.pool
        sid = camera.follow_species
        x0, y0, x1, y1 = camera.view_bounds()
        on_screen = 0
        tally = [0] * len(world_mod.STATE_NAMES)
        for i in range(pool.capacity):
            if pool.alive[i] and pool.species[i] == sid:
                tally[pool.state[i]] += 1
                if x0 <= pool.x[i] <= x1 and y0 <= pool.y[i] <= y1:
                    on_screen += 1
        top = bottom - 2 * (line_h + s) - 4 * s
        cv.set_color(self.panel)
        cv.rect(0, top, cv.width, bottom - top)

        y = top + 2 * s
        label = sp.PLURAL_BY_ID[sid]
        name = label[0].upper() + label[1:]
        cv.set_color(self.species[sid])
        cv.text(name, 4 * s, y)
        width, _ = cv.measure_text(name)
        cv.set_color(self.text)
        count = pool.counts[sid]
        if count == 0:
            # The last one died during this frame's sim step; the camera
            # notices on the next frame and starts its "died out" countdown.
            cv.text("none left", 4 * s + width + 8 * s, y)
            return
        cv.text("%d of %d on screen" % (on_screen, count), 4 * s + width + 8 * s, y)

        cv.set_color(self.dim)
        cv.text(self._activity_summary(world, sid, tally, count), 4 * s, y + line_h + s)

    def _draw_everyone_info(self, world, seen, bottom, line_h):
        """Info panel while following everyone, just above `bottom`
        (`seen`: head count per species in view):
            Everyone  7 species on screen
            most: voles 40, rabbits 21, sheep 9"""
        cv = self.cv
        s = self.s
        top = bottom - 2 * (line_h + s) - 4 * s
        cv.set_color(self.panel)
        cv.rect(0, top, cv.width, bottom - top)
        y = top + 2 * s
        cv.set_color(self.text)
        name = "Everyone"
        cv.text(name, 4 * s, y)
        width, _ = cv.measure_text(name)
        kinds = sum(1 for n in seen if n)
        cv.text("%d species on screen" % kinds, 4 * s + width + 8 * s, y)
        most = sorted((sid for sid in range(sp.COUNT) if seen[sid]), key=lambda sid: -seen[sid])[:3]
        cv.set_color(self.dim)
        if most:
            cv.text("most: " + ", ".join("%s %d" % (sp.PLURAL_BY_ID[sid], seen[sid]) for sid in most),
                    4 * s, y + line_h + s)

    def _draw_info(self, world, i, bottom, line_h):
        """Info panel for the followed creature, just above `bottom`:
            Prey #21  grazing
            [energy bar]  age 1:23  kids 2  (kills 3 for predators)"""
        cv = self.cv
        s = self.s
        pool = world.pool
        if i < 0 or not pool.alive[i]:
            return
        sid = pool.species[i]
        econf = sp.ENERGY[sid]
        top = bottom - 2 * (line_h + s) - 4 * s
        cv.set_color(self.panel)
        cv.rect(0, top, cv.width, bottom - top)

        y = top + 2 * s
        label = sp.NAMES[sid]
        name = "%s%s #%d" % (label[0].upper(), label[1:], pool.number[i])
        cv.set_color(self.species[sid])
        cv.text(name, 4 * s, y)
        width, _ = cv.measure_text(name)
        cv.set_color(self.text)
        cv.text(world_mod.STATE_NAMES[pool.state[i]], 4 * s + width + 8 * s, y)

        y += line_h + s
        frac = pool.energy[i] / econf["max"]
        frac = 0.0 if frac < 0.0 else (1.0 if frac > 1.0 else frac)
        bar_w = INFO_BAR_W * s
        bar_h = line_h - 4 * s if line_h > 6 * s else 3 * s
        bar_y = y + (line_h - bar_h) // 2
        cv.set_color(self.energy_track)
        cv.rect(4 * s, bar_y, bar_w, bar_h)
        cv.set_color(self.energy_low if frac < 0.3 else self.energy_ok)
        cv.rect(4 * s, bar_y, max(1, int(bar_w * frac)), bar_h)

        age = (world.now_ms - pool.born_ms[i]) // 1000
        text = "age %d:%02d  kids %d" % (age // 60, age % 60, pool.kids[i])
        if not sp.EATS_FOOD[sid]:
            text += "  kills %d" % pool.kills[i]
        cv.set_color(self.dim)
        cv.text(text, 4 * s + bar_w + 8 * s, y)

    # --- frame ------------------------------------------------------------

    def draw_frame(self, world, camera, lead, show_debug, show_overlays, stats, message):
        cv = self.cv
        mag = camera.magnification()
        drew_food = False
        # The one-blit food image only for the All view: at a zoomed level
        # it would be scaled to bigger than the screen (the whole world),
        # which is slow -- there the visible squares are drawn directly.
        if camera.is_overview() and self._food_image_ok:
            cv.clear(self.bg)
            drew_food = self._draw_food_overview(world, camera)
        if not drew_food:
            cv.clear(self.bg)
            _draw_food_cells(cv, self.food, world, camera,
                             self.pebbles if mag >= LANDMARK_MIN_ZOOM else None,
                             self.food_levels(world.food))
        self._draw_creatures(world, camera, lead)
        self._draw_overlay(world, camera, show_debug, show_overlays, stats, message)
        if show_overlays:
            self._draw_wind(world)
