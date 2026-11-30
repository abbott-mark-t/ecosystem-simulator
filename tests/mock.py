"""Minimal badge runtime mock for CPython. Records draw calls into a PIL image.

Buttons: physical switches are Pin objects (`.down` -> value() 0). The
logical state the firmware reports (badge.held/pressed) is `_held`, which
the tests set independently -- so a test can model a touch pad activating a
logical action while the physical switch is up.
"""
import builtins, sys, types
from PIL import Image, ImageDraw


class Color:
    def __init__(s, r, g, b, a=255): s.c = (r, g, b, a)


class _color:
    @staticmethod
    def rgb(r, g, b, a=255): return Color(r, g, b, a)


class Shape:
    def __init__(s, kind, *a): s.kind, s.a = kind, a

    def stroke(s, w):
        s.kind = "ring"
        return s


class _shape:
    @staticmethod
    def circle(x, y, r): return Shape("circle", x, y, r)


class Rect:
    def __init__(s, x, y, w, h): s.x, s.y, s.w, s.h = x, y, w, h


class Img:
    def __init__(s, w, h):
        s.width, s.height = w, h
        s.im = Image.new("RGB", (w, h)); s.d = ImageDraw.Draw(s.im, "RGBA")
        s.pen = Color(0, 0, 0); s.font = None; s.antialias = 0
        s.clip = Rect(0, 0, w, h); s.calls = 0

    def rectangle(s, x, y=None, w=None, h=None):
        s.calls += 1
        if isinstance(x, Rect): x, y, w, h = x.x, x.y, x.w, x.h
        if w <= 0 or h <= 0: return
        s.d.rectangle([x, y, x + w - 1, y + h - 1], fill=s.pen.c)

    def put(s, x, y): s.calls += 1; s.im.putpixel((int(x), int(y)), s.pen.c[:3])

    def shape(s, sh):
        s.calls += 1
        x, y, r = sh.a
        box = [x - r, y - r, x + r, y + r]
        if sh.kind == "ring": s.d.ellipse(box, outline=s.pen.c)
        else: s.d.ellipse(box, fill=s.pen.c)

    def line(s, x0, y0, x1, y1): s.calls += 1; s.d.line([x0, y0, x1, y1], fill=s.pen.c)
    def text(s, t, x, y): s.calls += 1; s.d.text((x, y), t, fill=s.pen.c)
    def measure_text(s, t): return (len(t) * 6, 10)

    def blit(s, img, r):
        s.calls += 1
        scaled = img.im.resize((max(1, int(r.w)), max(1, int(r.h))), Image.NEAREST)
        s.im.paste(scaled, (int(r.x), int(r.y)))


def image(w, h): return Img(w, h)
image.OFF = 0; image.X2 = 1; image.X4 = 2


class Pin:
    def __init__(s, name): s.name, s.down = name, False
    def value(s): return 0 if s.down else 1
    def __repr__(s): return s.name


class Badge:
    def __init__(s):
        s.ticks = 0; s.ticks_delta = 0
        s.imu_val = (0, 0, 16384, 0, 0, 0)
        s._held = set(); s._prev = set()
        s._touch = {}   # action -> touch value (True, or a strength)
        s._auto = True; s._rot = True

    def imu(s): return s.imu_val
    def touched(s, a=None):
        # Like the real firmware: true only once a pad is fully touched.
        if a is not None:
            v = s._touch.get(a, 0)
            return v is True or (not isinstance(v, bool) and v >= 1.0)
        return {k for k in s._touch if s.touched(k)}
    def mode(s, m): pass
    def held(s, a=None): return a in s._held if a is not None else set(s._held)
    def pressed(s, a=None): return (a in s._held and a not in s._prev) if a is not None else s._held - s._prev
    def released(s, a=None): return (a not in s._held and a in s._prev) if a is not None else s._prev - s._held

    def autorotate(s, v=None):
        if v is None: return s._auto
        s._auto = v

    def rotate_180(s, v=None):
        if v is None: return s._rot
        s._rot = v


# Fake CAP1208 on I2C(1): each pad drives one hidden channel (a scrambled
# order, as on real hardware); signal = touch strength x threshold (64).
CHIP = {"ok": True, "map": {}, "noise": 2}
import random as _random
CHIP_RNG = _random.Random(12345)
STATE_STORE = {}


class FakeI2C:
    def __init__(s, *a, **k):
        if not CHIP["ok"]: raise OSError("ETIMEDOUT")

    def _deltas(s):
        # Own random source, so chip noise never disturbs the simulation's.
        d = [CHIP_RNG.randint(-CHIP["noise"], CHIP["noise"]) for _ in range(8)]
        for action, v in builtins.badge._touch.items():
            ch = CHIP["map"].get(action)
            if ch is not None:
                d[ch] = int(64 * (1.0 if v is True else min(float(v), 1.6)))
        return bytes(x & 0xFF for x in d)

    def readfrom_mem(s, addr, reg, n):
        if not CHIP["ok"]: raise OSError("EIO")
        if reg == 0xFD: return bytes([0x6B])
        if reg == 0x30: return bytes([64] * n)
        if reg == 0x10: return s._deltas()[:n]
        return bytes(n)

    def readfrom_mem_into(s, addr, reg, buf):
        buf[:] = s.readfrom_mem(addr, reg, len(buf))


def install():
    m = types.ModuleType("micropython"); m.native = m.viper = lambda f: f
    sys.modules["micropython"] = m
    mach = types.ModuleType("machine")
    mach.I2C = FakeI2C
    mach.Pin = type("Pin", (), {"board": type("board", (), {}), "__init__": lambda s, n: None})
    sys.modules["machine"] = mach
    bw = types.ModuleType("badgeware")
    class State:
        @staticmethod
        def save(app, data): STATE_STORE[app] = dict(data)
        @staticmethod
        def load(app, defaults):
            if app in STATE_STORE: defaults.update(STATE_STORE[app]); return True
            return False
    bw.State = State
    sys.modules["badgeware"] = bw
    b = builtins
    b.color = _color; b.shape = _shape; b.image = image; b.rect = Rect
    b.font = type("F", (), {"sins": None})
    b.screen = Img(320, 240)
    b.badge = Badge()
    for n in ("UP", "DOWN", "LEFT", "RIGHT", "SELECT", "HOME"):
        setattr(b, "BUTTON_" + n, Pin("BUTTON_" + n))
    class Action:   # touch-only pads: no physical switch
        def __init__(s, n): s.name = n
        def __repr__(s): return s.name
    b.BUTTON_BACK = Action("BUTTON_BACK"); b.BUTTON_MENU = Action("BUTTON_MENU")
    # The real wiring for the D-pad (CAP1 up, CAP2 right, CAP3 down, CAP4 left);
    # the other four are a guess -- only their badge.touched() matters.
    CHIP["map"] = {b.BUTTON_UP: 0, b.BUTTON_RIGHT: 1, b.BUTTON_DOWN: 2, b.BUTTON_LEFT: 3,
                   b.BUTTON_SELECT: 4, b.BUTTON_BACK: 5, b.BUTTON_HOME: 6, b.BUTTON_MENU: 7}
    b.HIRES = 1; b.VSYNC = 2
    b.run = lambda f: None


def load_app(app, seed):
    """Run the app's __init__ under the mock; returns (update, globals)."""
    import os, random
    random.seed(seed)
    holder = {}
    builtins.run = lambda f: holder.setdefault("u", f)
    os.chdir = lambda p: None
    sys.path.insert(0, app)
    src = open(app + "/__init__.py").read().replace(
        'APP_DIR = "/system/apps/predator_prey"', 'APP_DIR = %r' % app)
    g = {"__name__": "app"}
    exec(compile(src, app + "/__init__.py", "exec"), g)
    return holder["u"], g


PHYSICAL = ("UP", "DOWN", "LEFT", "RIGHT", "SELECT")


def frame(update, held=(), touch=(), imu=None, dt_ms=83):
    """One frame. `held`: physical presses (pins down and logical held);
    `touch`: touch pads -- a set (full touch) or {action: strength}; they
    show in badge.touched() and the logical held state, never the pins."""
    b = builtins.badge
    b._prev = set(b._held)
    touch = touch if isinstance(touch, dict) else {a: True for a in touch}
    b._touch = dict(touch)
    b._held = set(held) | set(touch)
    for n in PHYSICAL:
        p = getattr(builtins, "BUTTON_" + n)
        p.down = p in held
    if imu is not None:
        b.imu_val = imu
    b.ticks += dt_ms; b.ticks_delta = dt_ms
    update()
