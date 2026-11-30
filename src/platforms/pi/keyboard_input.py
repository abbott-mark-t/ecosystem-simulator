"""Keyboard -> FrameInput (see core/controller.py). The Pi normally runs
untouched ("aquarium mode"); these keys are for the occasional look
around. Arrow keys pan the camera (there's no steering of creatures).

    + / =      zoom in              -          zoom out
    [ / ]      previous / next species (also , and .)
    f          follow on / off      n          next member on screen
    o          overlays on / off    d          debug panel
    s          shake (scatter)      a          back to the All view, no
                                               follow, no overlays
    Esc / q    quit

The same keys also work from the terminal the app was started in, and
from keys.py in any other terminal (both handy over SSH): see
terminal_keys.py.
"""

import pygame

import terminal_keys

KEYS = {
    pygame.K_PLUS: "zoom_in", pygame.K_EQUALS: "zoom_in", pygame.K_KP_PLUS: "zoom_in",
    pygame.K_MINUS: "zoom_out", pygame.K_KP_MINUS: "zoom_out",
    pygame.K_LEFTBRACKET: "species_prev", pygame.K_COMMA: "species_prev",
    pygame.K_RIGHTBRACKET: "species_next", pygame.K_PERIOD: "species_next",
    pygame.K_f: "follow_toggle", pygame.K_n: "next_member",
    pygame.K_o: "overlay_toggle", pygame.K_d: "debug_toggle",
}
SHAKE_STRENGTH = 0.8


class KeyboardInput:
    def __init__(self, terminal=False):
        """`terminal`: also take keys typed in the terminal the app was
        started from. Keys sent with keys.py always work."""
        self.quit = False
        self.sources = [terminal_keys.PipeKeys()]
        if terminal:
            self.sources.append(terminal_keys.TerminalKeys())
        self.pan = terminal_keys.Pan()

    def close(self):
        for src in self.sources:
            src.close()

    def poll(self):
        intents = set()
        shake = None
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.quit = True
            elif event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    self.quit = True
                elif event.key == pygame.K_s:
                    shake = SHAKE_STRENGTH
                elif event.key == pygame.K_a:
                    intents.add("aquarium")
                elif event.key in KEYS:
                    intents.add(KEYS[event.key])
        for src in self.sources:
            for action in src.read():
                if action == "quit":
                    self.quit = True
                elif action == "shake":
                    shake = SHAKE_STRENGTH
                elif isinstance(action, tuple):
                    self.pan.press(action[1], action[2])
                else:
                    intents.add(action)
        held = pygame.key.get_pressed()
        tx, ty = self.pan.vector()
        x = max(-1.0, min(1.0, float(held[pygame.K_RIGHT]) - float(held[pygame.K_LEFT]) + tx))
        y = max(-1.0, min(1.0, float(held[pygame.K_DOWN]) - float(held[pygame.K_UP]) + ty))
        if x and y:
            x *= 0.7071
            y *= 0.7071
        inp = {"intents": intents, "steer": (x, y)}
        if shake:
            inp["shake"] = shake
        return inp
