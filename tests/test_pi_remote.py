"""Keys over SSH: typed in the app's terminal (a pseudo-terminal here) and
sent with keys.py through the key pipe. usage: test_pi_remote.py PI_APP_DIR"""
import os, sys, subprocess, time, pty
os.environ["SDL_VIDEODRIVER"] = "dummy"
app_dir = sys.argv[1]
sys.path.insert(0, app_dir)
import random; random.seed(2)
import pygame, controller, pygame_canvas, keyboard_input, terminal_keys, main as pi_main
# parser
p = terminal_keys.KeyParser()
assert p.feed(b"+o\x1b[A\x1b") == ["zoom_in", "overlay_toggle", ("pan", 0, -1)]
assert p.feed(b"[Cq") == [("pan", 1, 0), "quit"], "split escape sequence"
assert p.feed(b"\x1bxF") == ["follow_toggle"], "lone Esc dropped"
pygame.display.init(); pygame.font.init()
surface = pygame.display.set_mode((1360, 768))
profile, font_px = pi_main.make_profile(1360, 768)
app = controller.App(pygame_canvas.PygameCanvas(surface, font_px), profile)
master, slave = pty.openpty()
keys = keyboard_input.KeyboardInput(False)
keys.sources.append(terminal_keys.TerminalKeys(slave))
assert keys.sources[1].fd == slave, "terminal not taken"
def run(n=3):
    for _ in range(n):
        app.frame(pygame.time.get_ticks(), 33, keys.poll())
run()
cam = app.camera
# typed in the app's own terminal
os.write(master, b"+"); time.sleep(0.05); run()
assert not cam.is_overview(), "zoom from terminal"
os.write(master, b"o"); time.sleep(0.05); run()
assert app.show_overlays, "overlays from terminal"
x0 = cam.pan_x
for _ in range(10):
    os.write(master, b"\x1b[C"); time.sleep(0.03); run(1)
assert cam.pan_x > x0, "arrow pans"
# keys.py from another terminal: one-shot
kp = os.path.join(app_dir, "keys.py")
r = subprocess.run([sys.executable, kp, "a"], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
time.sleep(0.05); run()
assert cam.is_overview() and not app.show_overlays, "aquarium via keys.py"
r = subprocess.run([sys.executable, kp, "d"]); time.sleep(0.05); run()
assert app.show_debug, "debug via keys.py"
r = subprocess.run([sys.executable, kp, "q"]); time.sleep(0.05); run()
assert keys.quit, "quit via keys.py"
keys.close()
assert not os.path.exists(terminal_keys.KEYS_PIPE), "pipe removed on exit"
r = subprocess.run([sys.executable, kp, "o"], capture_output=True, text=True)
assert r.returncode != 0 and "isn't running" in r.stderr, r.stderr
print("remote keys: terminal + keys.py OK;", r.stderr.strip())
