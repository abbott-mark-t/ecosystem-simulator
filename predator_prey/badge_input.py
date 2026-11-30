"""Badge input -> FrameInput (see core/controller.py).

Control mapping (every control does one thing in every mode):

Physical buttons (press):  UP zoom in, DOWN zoom out, LEFT / RIGHT
previous / next species, SELECT follow on/off.
Touch pads (tap = touch and release within TAP_MAX_MS):  Back pad next
member, Select pad show/hide overlays, Home pad debug overlay. The Menu
pad (easily brushed while using the D-pad) does nothing.
Touch D-pad (held): an analog steering vector, each axis -1..1, with
strengths read from the touch chip (touchchip.py) -- moves the camera or
steers a followed creature.
Accelerometer: tilt (wind) and shake, converted to g for core/filters.py.

The physical switches are read directly (see _down); the touch pads
through badge.touched(), which reports touch only, never a switch.
"""

import math

import touchchip

IMU_GRAVITY = 16384.0      # raw badge.imu() accelerometer counts per 1g

TAP_MAX_MS = 800           # a pad touch shorter than this counts as a tap
PAD_TAP_LEVEL = 0.3        # touch strength that counts as touching a pad
TOUCH_FULL_SCALE = 64.0    # if badge.touched() returns raw counts: full strength


def _down(action):
    """True while the physical switch for `action` is pressed. The
    firmware's logical button state (badge.held/pressed) also includes the
    capacitive touch pads, which a hand gripping the badge -- e.g. to
    shake it -- can trigger by accident, so read the switch itself (a
    machine.Pin whose value() is 0 while pressed) when we can. The display
    is locked upright (see __init__.py), so physical == logical here."""
    value = getattr(action, "value", None)
    if value is not None:
        try:
            return value() == 0
        except Exception:
            pass
    return badge.held(action) or badge.pressed(action)


def _touch_level(action):
    """How firmly a touch pad is touched, 0..1. badge.touched() may return
    a plain yes/no (taken as 0 or 1) or a strength; strengths above 1 are
    taken to be raw sensor counts and scaled by TOUCH_FULL_SCALE."""
    try:
        v = badge.touched(action)
    except Exception:
        return 0.0
    if not v:
        return 0.0
    if v is True:
        return 1.0
    try:
        v = float(v)
    except Exception:
        return 1.0
    if v > 1.0:
        v /= TOUCH_FULL_SCALE
    return 1.0 if v > 1.0 else v


class BadgeInput:
    def __init__(self):
        self._phys = ((BUTTON_UP, "zoom_in"), (BUTTON_DOWN, "zoom_out"),
                      (BUTTON_LEFT, "species_prev"), (BUTTON_RIGHT, "species_next"),
                      (BUTTON_SELECT, "follow_toggle"))
        self._phys_was = [False] * len(self._phys)
        pads = []
        for name, intent in (("BUTTON_BACK", "next_member"), ("BUTTON_SELECT", "overlay_toggle"),
                             ("BUTTON_HOME", "debug_toggle")):
            try:
                pads.append((eval(name), intent))
            except Exception:
                pass   # firmware without this pad: that action is unavailable
        self._pads = pads
        self._pad_since = [None] * len(pads)
        self._dpad = (("UP", BUTTON_UP), ("DOWN", BUTTON_DOWN),
                      ("LEFT", BUTTON_LEFT), ("RIGHT", BUTTON_RIGHT))
        # Analog D-pad strength straight from the touch chip (see touchchip).
        self.chip = touchchip.TouchChip()

    def poll(self, now_ms):
        """This frame's FrameInput."""
        intents = set()

        for k, (action, intent) in enumerate(self._phys):
            down = _down(action)
            if down and not self._phys_was[k]:
                intents.add(intent)
            self._phys_was[k] = down

        for k, (action, intent) in enumerate(self._pads):
            touching = _touch_level(action) >= PAD_TAP_LEVEL
            since = self._pad_since[k]
            if touching and since is None:
                self._pad_since[k] = now_ms
            elif not touching and since is not None:
                if now_ms - since <= TAP_MAX_MS:
                    intents.add(intent)
                self._pad_since[k] = None

        self.chip.read()
        u, d, l, r = [self.chip.level(n, _touch_level(a) >= 1.0) for n, a in self._dpad]
        x = r - l
        y = d - u
        m2 = x * x + y * y
        if m2 > 1.0:
            s = 1.0 / math.sqrt(m2)
            x *= s
            y *= s

        ax, ay, az, _gx, _gy, _gz = badge.imu()
        return {
            "intents": intents,
            "steer": (x, y),
            "accel": (ax / IMU_GRAVITY, ay / IMU_GRAVITY, az / IMU_GRAVITY),
            # Each D-pad pad's live touch-chip signal, or why the chip
            # isn't being used.
            "debug": self.chip.describe(),
        }
