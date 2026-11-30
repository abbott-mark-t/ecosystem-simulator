"""usage: test_pi_strict.py PI_APP_DIR
Run the Pi canvas with pygame-1.9-style strictness: every position,
size and radius handed to pygame must be an int."""
import os, sys, random
os.environ["SDL_VIDEODRIVER"] = "dummy"
sys.path.insert(0, sys.argv[1])
import pygame
def ints(name, *vals):
    for v in vals:
        if isinstance(v, (tuple, list)): ints(name, *v)
        elif not isinstance(v, int): raise TypeError("%s got non-int %r" % (name, v))
class Strict:
    def __init__(s, surf): s.s = surf
    def get_size(s): return s.s.get_size()
    def fill(s, c, r=None):
        if r is not None: ints("fill", r)
        return s.s.fill(c, r) if r is not None else s.s.fill(c)
    def blit(s, img, pos): ints("blit", pos); return s.s.blit(img.s if isinstance(img, Strict) else img, pos)
    def set_at(s, pos, c): ints("set_at", pos); return s.s.set_at(pos, c)
_circle, _line, _Surface = pygame.draw.circle, pygame.draw.line, pygame.Surface
def circle(surf, c, pos, r, w=0):
    ints("circle", pos, r, w)
    if w > r: raise ValueError("width greater than radius")
    return _circle(surf.s if isinstance(surf, Strict) else surf, c, pos, r, w)
def line(surf, c, a, b, w=1): ints("line", a, b); return _line(surf.s, c, a, b, w)
def Surface(size, *a): ints("Surface", size); return Strict(_Surface(size, *a))
pygame.draw.circle, pygame.draw.line = circle, line
import pygame_canvas, controller, main as pi_main
pygame_canvas.pygame.Surface = Surface
_scale = pygame.transform.scale
pygame.transform.scale = lambda img, size: (ints("scale", size), _scale(img.s if isinstance(img, Strict) else img, size))[1]
pygame.display.init(); pygame.font.init()
real = pygame.display.set_mode((1360, 768))
profile, font_px = pi_main.make_profile(1360, 768)
random.seed(9)
app = controller.App(pygame_canvas.PygameCanvas(Strict(real), font_px), profile)
seq = {30: "debug_toggle", 60: "overlay_toggle", 100: "zoom_in", 120: "follow_toggle", 300: "zoom_in", 400: "zoom_in",
       500: "next_member", 700: "species_next", 900: "zoom_out", 1000: "aquarium"}
for k in range(1500):
    inp = {"intents": {seq[k]} if k in seq else set(), "steer": (1.0, 0.5) if 800 < k < 850 else (0.0, 0.0)}
    if k == 650: inp["shake"] = 0.8
    app.frame(k * 33, 33, inp)
print("strict (pygame 1.9 rules): 1500 frames OK")
