"""Run the built Pi app headless (SDL dummy video) at 1360x768, press
keys, save screenshots and report frame timings.
usage: test_pi.py PI_APP_DIR OUTDIR [MINUTES]"""
import os, sys, time
os.environ["SDL_VIDEODRIVER"] = "dummy"
app_dir, out = sys.argv[1], sys.argv[2]
minutes = float(sys.argv[3]) if len(sys.argv) > 3 else 3
os.makedirs(out, exist_ok=True)
sys.path.insert(0, app_dir)
import random; random.seed(5)
import pygame, controller, pygame_canvas, keyboard_input, main as pi_main
pygame.display.init(); pygame.font.init()
surface = pygame.display.set_mode((1360, 768))
profile, font_px = pi_main.make_profile(1360, 768)
app = controller.App(pygame_canvas.PygameCanvas(surface, font_px), profile)
keys = keyboard_input.KeyboardInput()
K = pygame
script = {200: K.K_d, 400: K.K_EQUALS, 420: K.K_f, 700: K.K_RIGHTBRACKET, 900: K.K_EQUALS,
          1000: K.K_EQUALS, 1300: K.K_n, 1500: K.K_o, 1600: K.K_s, 1700: K.K_a, 1800: K.K_MINUS}
shots = {150: "all", 600: "x1_follow_species", 800: "x1_next_species", 1200: "x4_individual",
         1550: "x4_overlays_off", 1750: "aquarium_reset"}
n = int(minutes * 60 * 30)
draw = []
now = 0
for k in range(n):
    if k in script:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=script[k], mod=0, unicode=""))
    inp = keys.poll()
    now += 33
    t = time.perf_counter()
    app.frame(now, 33, inp)
    draw.append((time.perf_counter() - t) * 1000)
    pygame.display.flip()
    if k in shots: pygame.image.save(surface, "%s/%s.png" % (out, shots[k]))
    if k == 1750:
        c = app.camera
        assert c.is_overview() and not c.following and not app.show_overlays and not app.show_debug
assert not keys.quit
draw.sort()
print("%d frames (%.1f sim-min): frame cost median %.1f ms, 95%% %.1f ms, max %.1f ms; populations %s" % (
    n, minutes, draw[len(draw) // 2], draw[int(len(draw) * 0.95)], draw[-1], list(app.world.pool.counts)))
