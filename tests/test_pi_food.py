"""Vegetation drawing check for the Pi build: at every zoom level and many
camera positions, each sampled pixel (away from square edges) must show
the shade of the vegetation square under it.
usage: test_pi_food.py PI_APP_DIR"""
import os, sys, random
os.environ["SDL_VIDEODRIVER"] = "dummy"
sys.path.insert(0, sys.argv[1])
import pygame, controller, pygame_canvas, main as pi_main, render
pygame.display.init(); pygame.font.init()
W, H = 1360, 768
surf = pygame.display.set_mode((W, H))
random.seed(4)
profile, fp = pi_main.make_profile(W, H, zoom_levels=(0.5, 1.0, 2.0, 4.0))
app = controller.App(pygame_canvas.PygameCanvas(surf, fp), profile)
for k in range(200): app.frame(k * 33, 33, {})
cam, world, rnd = app.camera, app.world, app.renderer
food = world.food; scale = render.FOOD_LEVELS / food.max_amount
canvas = pygame_canvas.PygameCanvas(surf, fp)
rng = random.Random(1); bad_views = 0; views = 0
for lvl in range(len(cam.levels)):
    cam._set_zoom(lvl)
    for t in range(40 if lvl else 1):
        cam.pan_x = rng.uniform(0, world.width); cam.pan_y = rng.uniform(0, world.height); cam._clamp_pan()
        canvas.clear(rnd.bg)
        if lvl == 0:
            rnd._food_image_version = -100   # it normally lags a regrowth step
            rnd._draw_food_overview(world, cam)
        else:
            render._draw_food_cells(canvas, rnd.food, world, cam, None, rnd.food_levels(world.food))
        ox, oy = cam.origin(); z = cam.zoom; cpx = food.cell_size * z
        wrong = 0
        for px in range(0, W, 7):
            for py in range(0, H, 7):
                fx, fy = (px - ox) / cpx, (py - oy) / cpx
                if min(fx % 1, 1 - fx % 1) * cpx < 1.5 or min(fy % 1, 1 - fy % 1) * cpx < 1.5:
                    continue      # on a square's edge: rounding may go either way
                gx, gy = int(fx), int(fy)
                if not (0 <= gx < food.cols and 0 <= gy < food.rows):
                    continue
                # the shade the renderer settled on (with hysteresis, v82)
                level = rnd.food_levels(food)[gy * food.cols + gx]
                if tuple(surf.get_at((px, py)))[:3] != tuple(rnd.food[level][:3]):
                    wrong += 1
        views += 1
        if wrong:
            bad_views += 1
            if bad_views <= 3:
                print("x%g pan (%.0f, %.0f): %d wrong pixels" % (cam.magnification(), cam.pan_x, cam.pan_y, wrong))
print("vegetation drawing: %d of %d views wrong" % (bad_views, views))
sys.exit(1 if bad_views else 0)
