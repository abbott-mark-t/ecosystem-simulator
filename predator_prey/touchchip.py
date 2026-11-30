"""Analog touch strength for the touch D-pad, read from the CAP1208 chip.

badge.touched() is all-or-nothing: it only turns true once a pad's signal
reaches the chip's touch threshold. The chip itself reports a smoothly
varying signal ("delta count") per channel, so a light touch can be
measured. That is read here directly, read-only, over the internal I2C
bus (one 8-byte read per frame). A pad's strength is its channel's signal
relative to the touch threshold: 0 below a small dead zone, 1 at the point
touched() turns true.

The D-pad pads are wired to channels CAP1 (up), CAP2 (right), CAP3 (down)
and CAP4 (left); the display is locked upright, so that never changes.

If the chip can't be reached, everything falls back to badge.touched().
"""

import machine

CAP_ADDR = 0x28
REG_DELTA = 0x10      # 0x10..0x17: signed delta count per channel
REG_THRESH = 0x30     # 0x30..0x37: touch threshold per channel
REG_PRODUCT = 0xFD    # 0x6B for a CAP1208
CHANNELS = 8

# D-pad pad -> chip channel (0-based: CAP1 = 0).
CHANNEL = {"UP": 0, "RIGHT": 1, "DOWN": 2, "LEFT": 3}

DEAD_ZONE = 0.15      # fraction of the threshold treated as no touch (noise)


class TouchChip:
    def __init__(self):
        self.ok = False
        self.error = None
        self.delta = [0] * CHANNELS
        self.thresh = [64] * CHANNELS
        self._buf = bytearray(CHANNELS)
        self._i2c = None
        try:
            board = machine.Pin.board
            sda = getattr(board, "I2C_INTERNAL_SDA", None) or machine.Pin(18)
            scl = getattr(board, "I2C_INTERNAL_SCL", None) or machine.Pin(19)
            self._i2c = machine.I2C(1, sda=sda, scl=scl, freq=400000)
            if self._i2c.readfrom_mem(CAP_ADDR, REG_PRODUCT, 1)[0] != 0x6B:
                raise OSError("no CAP1208 at 0x28")
            th = self._i2c.readfrom_mem(CAP_ADDR, REG_THRESH, CHANNELS)
            self.thresh = [t if t > 0 else 64 for t in th]
            self.ok = True
        except Exception as exc:
            self.error = "%s: %s" % (type(exc).__name__, exc)

    def read(self):
        """Fetch the latest per-channel signals (call once per frame)."""
        if not self.ok:
            return
        try:
            self._i2c.readfrom_mem_into(CAP_ADDR, REG_DELTA, self._buf)
        except Exception as exc:
            self.ok = False
            self.error = "%s: %s" % (type(exc).__name__, exc)
            return
        d = self.delta
        for k in range(CHANNELS):
            b = self._buf[k]
            d[k] = b - 256 if b > 127 else b

    def level(self, name, fully_touched):
        """Touch strength 0..1 of D-pad pad `name` ("UP", ...);
        `fully_touched` is what badge.touched() says for it."""
        if fully_touched or not self.ok:
            return 1.0 if fully_touched else 0.0
        ch = CHANNEL[name]
        v = (self.delta[ch] / self.thresh[ch] - DEAD_ZONE) / (1.0 - DEAD_ZONE)
        if v >= 1.0:
            return 1.0
        return v if v > 0.0 else 0.0

    def describe(self):
        """Debug overlay line: each D-pad pad's live signal."""
        if not self.ok:
            return "chip: " + (self.error or "off")
        return "pad " + "  ".join(
            "%s %d" % (name[0], self.delta[ch]) for name, ch in
            (("UP", 0), ("RIGHT", 1), ("DOWN", 2), ("LEFT", 3)))
