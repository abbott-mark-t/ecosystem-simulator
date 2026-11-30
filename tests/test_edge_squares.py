"""Creatures drawn as squares slide off the screen's edges like circles do,
cut by the canvas, instead of sticking at the edge until their centre
leaves the view (v61) -- but still show whole against the world's boundary
in the All view. usage: test_edge_squares.py"""
import os, sys, types
sys.modules["micropython"] = types.SimpleNamespace(native=lambda f: f, viper=lambda f: f)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "core"))
import species as sp, world as W, camera as C, render as R


class Rec:
    """Canvas stand-in that records rectangles."""
    width, height = 320, 240
    def __init__(self): self.rects = []
    def set_color(self, c): pass
    def rect(self, x, y, w, h): self.rects.append((x, y, w, h))
    def circle(self, x, y, r): pass


def squares_for(world, cam, sid, x, y):
    pool = world.pool
    for i in range(pool.capacity):
        if pool.alive[i]:
            pool.kill(i, 0)
    i = world.spawn_at(sid, x, y)
    pool.vx[i] = pool.vy[i] = 0.0
    cv = Rec()
    ox, oy = cam.origin()
    vx0, vy0, vx1, vy1 = cam.view_bounds()
    m = 4.0
    edges = (int(ox), int(oy), int(world.width * cam.zoom + ox), int(world.height * cam.zoom + oy))
    R._draw_species(cv, None, 2, pool, sid, cam.zoom, ox, oy, 0.0,
                    (vx0 - m, vy0 - m, vx1 + m, vy1 + m), edges)
    return cv.rects


w = W.World(720.0, 540.0, 40)
cam = C.Camera(720.0, 540.0, 320, 240)
sid = sp.IDS["vole"]
problems = []
# The All view: a vole hard against the world's left edge shows whole.
cam._set_zoom(0)
r = squares_for(w, cam, sid, 0.0, 270.0)
if not r or r[0][0] < 0:
    problems.append("All view: a square at the world's edge is cut off: %r" % (r,))
# Zoomed in: a vole whose centre is just past each screen edge is drawn
# partly on screen, partly off it (it used to be pinned whole inside).
cam._set_zoom(1)
cam.pan_x, cam.pan_y = 360.0, 270.0
vx0, vy0, vx1, vy1 = cam.view_bounds()
z = cam.zoom
for name, (x, y), check in (
        ("left", (vx0 - 0.2 / z, 270.0), lambda q: q[0] < 0),
        ("top", (360.0, vy0 - 0.2 / z), lambda q: q[1] < 0),
        ("right", (vx1 + 0.2 / z, 270.0), lambda q: q[0] + q[2] > Rec.width),
        ("bottom", (360.0, vy1 + 0.2 / z), lambda q: q[1] + q[3] > Rec.height)):
    r = squares_for(w, cam, sid, x, y)
    if not r:
        problems.append("%s edge: not drawn at all" % name)
    elif not check(r[0]):
        problems.append("%s edge: square pinned inside the screen: %r" % (name, r[0]))
for p in problems:
    print("FAIL", p)
print("edge squares: %s" % ("OK" if not problems else "%d problem(s)" % len(problems)))
sys.exit(1 if problems else 0)
