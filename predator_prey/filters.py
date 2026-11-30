"""Motion filters: accelerometer -> "wind" (tilt) and shake events.

Platform-independent: both take acceleration in g, so any device with an
accelerometer can feed them (the badge converts its raw readings first).
Devices without one simply don't use them.
"""

import math

WIND_DEADZONE = 0.08       # g of tilt ignored, so a slightly uneven table is calm
WIND_FULL_TILT = 0.35      # g of tilt (about 20 degrees) that gives full wind
TILT_EMA_ALPHA = 0.08      # smoothing applied to the wind-bias vector
REST_RECENTRE_MS = 15000.0  # slow re-centring of the "level" pose (lanyard lean)
REPOSITION_COS = 0.64      # turned more than ~50 deg from level: the badge is
                           # being repositioned (e.g. table -> lanyard), not tilted
AXIS_EMA_ALPHA = 0.02      # slow smoothing used only for mount detection
AXIS_SWITCH_MARGIN = 1.3   # candidate axis must exceed the current one by this ratio
AXIS_MIN_HOLD_MS = 400     # minimum time before the dominant axis can change

SHAKE_SMOOTH_MS = 250.0    # time constant of the shake-energy average
SHAKE_THRESHOLD = 0.4      # averaged frame-to-frame change in acceleration, in g
SHAKE_FULL = 1.2           # score treated as a maximum-strength shake
SHAKE_COOLDOWN_MS = 1200
MIN_PERTURB_FRACTION = 0.5  # share of creatures scattered by the gentlest shake


class TiltFilter:
    """Derives a stable 2D screen-space "wind" vector (each axis -1..1) from
    the accelerometer that works whether the badge is flat on a table
    (gravity on the screen-perpendicular axis, az) or worn on a lanyard
    (gravity on the screen's own vertical axis, ay).

    At either rest pose the *other two* raw axes are roughly 0, so "which
    axis currently carries ~1g" identifies the mount, and the remaining two
    axes are the tilt signal for it: flat -> (ax, ay); worn -> (ax, az).
    A slowly re-centred rest offset absorbs a constant lean (a badge
    hanging against a chest is never perfectly vertical), and a deadzone
    keeps small offsets from producing a permanent drift.

    "Level" starts as however the badge is held when the app starts (the
    first reading also picks the mount), and is reset to the current pose
    whenever the mount changes; while the badge is turned far from its
    mount (being repositioned) there's no wind at all -- so none of these
    start a gust.
    """

    def __init__(self):
        self.axis_mag = [0.0, 0.0, 1.0]
        self.dominant = 2   # replaced by the first reading
        self.dominant_since = 0
        self.rest_x = 0.0
        self.rest_y = 0.0
        self.level_g = (0.0, 0.0, 1.0)   # gravity direction when level
        self.wind_x = 0.0
        self.wind_y = 0.0
        self.last_ms = None

    def update(self, ax, ay, az, now_ms):
        """(ax, ay, az): acceleration in g. Returns the wind vector."""
        first = self.last_ms is None
        dt = 0 if first else min(200, now_ms - self.last_ms)
        self.last_ms = now_ms

        mags = self.axis_mag
        if first:
            mags[0], mags[1], mags[2] = abs(ax), abs(ay), abs(az)
        mags[0] += (abs(ax) - mags[0]) * AXIS_EMA_ALPHA
        mags[1] += (abs(ay) - mags[1]) * AXIS_EMA_ALPHA
        mags[2] += (abs(az) - mags[2]) * AXIS_EMA_ALPHA
        m0, m1, m2 = mags

        if m0 >= m1 and m0 >= m2:
            candidate, candidate_mag = 0, m0
        elif m1 >= m2:
            candidate, candidate_mag = 1, m1
        else:
            candidate, candidate_mag = 2, m2

        relevel = first
        if first:
            self.dominant = candidate
            self.dominant_since = now_ms
        elif candidate != self.dominant:
            current_mag = mags[self.dominant]
            if candidate_mag > current_mag * AXIS_SWITCH_MARGIN and now_ms - self.dominant_since > AXIS_MIN_HOLD_MS:
                self.dominant = candidate
                self.dominant_since = now_ms
                relevel = True

        if self.dominant == 2:
            raw_x, raw_y = ax, ay
        elif self.dominant == 1:
            raw_x, raw_y = ax, az
        else:
            raw_x, raw_y = ay, az
        g = math.sqrt(ax * ax + ay * ay + az * az) or 1.0
        gx, gy, gz = ax / g, ay / g, az / g
        k = 1.0 - math.exp(-dt / REST_RECENTRE_MS)
        if relevel:
            # However it's held now is "level".
            self.rest_x, self.rest_y = raw_x, raw_y
            self.level_g = (gx, gy, gz)
        else:
            lx, ly, lz = self.level_g
            lx += (gx - lx) * k
            ly += (gy - ly) * k
            lz += (gz - lz) * k
            n = math.sqrt(lx * lx + ly * ly + lz * lz) or 1.0
            self.level_g = (lx / n, ly / n, lz / n)

        lx, ly, lz = self.level_g
        if gx * lx + gy * ly + gz * lz < REPOSITION_COS:
            # Turned far from the current mount (e.g. picked up off the
            # table to hang on a lanyard): calm the wind until the mount
            # switch catches up and re-levels, instead of a full gust.
            self.wind_x -= self.wind_x * TILT_EMA_ALPHA
            self.wind_y -= self.wind_y * TILT_EMA_ALPHA
            return self.wind_x, self.wind_y

        self.rest_x += (raw_x - self.rest_x) * k
        self.rest_y += (raw_y - self.rest_y) * k

        tx = _shape_tilt(raw_x - self.rest_x)
        ty = _shape_tilt(raw_y - self.rest_y)
        self.wind_x += (tx - self.wind_x) * TILT_EMA_ALPHA
        self.wind_y += (ty - self.wind_y) * TILT_EMA_ALPHA
        return self.wind_x, self.wind_y


def _shape_tilt(v):
    """Deadzone + linear ramp to +/-1 at WIND_FULL_TILT."""
    a = abs(v)
    if a <= WIND_DEADZONE:
        return 0.0
    t = (a - WIND_DEADZONE) / (WIND_FULL_TILT - WIND_DEADZONE)
    if t > 1.0:
        t = 1.0
    return t if v > 0 else -t


class ShakeDetector:
    """Detects a shake from how much the acceleration *vector* changes
    between frames (in g), smoothed over a fraction of a second. Using the
    full vector catches side-to-side shakes, which mostly change the
    direction of the reading rather than its size; gravity and slow
    tilting barely register. Smoothing is time-based so it behaves the
    same at any frame rate. A cooldown turns one physical shake gesture
    into one discrete event.

    `score` is exposed for the debug overlay, to tune the threshold."""

    def __init__(self):
        self.last = None
        self.last_ms = 0
        self.score = 0.0
        self.cooldown_until = 0

    def update(self, ax, ay, az, now_ms):
        """(ax, ay, az): acceleration in g. Returns a scatter fraction when
        a shake is detected, else None."""
        if self.last is None:
            self.last = (ax, ay, az)
            self.last_ms = now_ms
            return None
        lx, ly, lz = self.last
        self.last = (ax, ay, az)
        dx, dy, dz = ax - lx, ay - ly, az - lz
        change = math.sqrt(dx * dx + dy * dy + dz * dz)
        dt = now_ms - self.last_ms
        self.last_ms = now_ms
        if dt <= 0:
            return None
        k = 1.0 - math.exp(-dt / SHAKE_SMOOTH_MS)
        self.score += (change - self.score) * k

        if now_ms < self.cooldown_until or self.score < SHAKE_THRESHOLD:
            return None
        strength = (self.score - SHAKE_THRESHOLD) / (SHAKE_FULL - SHAKE_THRESHOLD)
        if strength > 1.0:
            strength = 1.0
        self.cooldown_until = now_ms + SHAKE_COOLDOWN_MS
        self.score = 0.0  # the cooldown ends on fresh data
        return MIN_PERTURB_FRACTION + (1.0 - MIN_PERTURB_FRACTION) * strength
