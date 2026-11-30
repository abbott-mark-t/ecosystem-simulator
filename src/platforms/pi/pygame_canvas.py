"""Canvas (the drawing interface core/render.py uses; documented in
platforms/badge/badge_canvas.py) on a pygame surface.

Works with pygame 2 and with pygame 1.9 (Raspberry Pi OS Buster), which
only takes whole-number positions and sizes -- hence all the int()s.

Colours are (r, g, b) or (r, g, b, a) tuples; translucent ones (the
overlay panels, the wind compass background) are blended through a small
temporary surface, since pygame's shape drawing doesn't blend. Rendered
text is cached, because the same strings are drawn every frame.
"""

import pygame

TEXT_CACHE_MAX = 400


class _Image:
    """Off-screen image: the food overview, one pixel per food square."""

    def __init__(self, w, h):
        self.surf = pygame.Surface((w, h))
        self.c = (0, 0, 0)
        self.version = 0
        self._set_at = self.surf.set_at

    def set_color(self, c):
        self.c = c[:3]

    def put(self, x, y):
        self._set_at((int(x), int(y)), self.c)
        self.version += 1


class PygameCanvas:
    def __init__(self, surface, font_px):
        self.surf = surface
        self.width, self.height = surface.get_size()
        self.font = pygame.font.Font(None, font_px)
        self.c = (0, 0, 0)
        self.alpha = False
        self._texts = {}
        self._scaled = None
        self._scaled_key = None
        self._fill = surface.fill

    def color(self, rgb):
        rgb = tuple(int(v) for v in rgb)
        if len(rgb) == 4 and rgb[3] >= 255:
            rgb = rgb[:3]
        return rgb

    def set_color(self, c):
        self.c = c
        self.alpha = len(c) == 4

    def clear(self, c):
        self._fill(c[:3])

    def rect(self, x, y, w, h):
        x, y, w, h = int(x), int(y), int(w), int(h)
        # Trim to the screen ourselves: pygame's fill() moves a rect that
        # starts above / left of the screen onto it, whole, rather than
        # cutting it off -- so a part-visible square at the top or left
        # edge would spill over its neighbour.
        if x < 0:
            w += x
            x = 0
        if y < 0:
            h += y
            y = 0
        if w <= 0 or h <= 0:
            return
        if self.alpha:
            layer = pygame.Surface((w, h), pygame.SRCALPHA)
            layer.fill(self.c)
            self.surf.blit(layer, (x, y))
        else:
            self._fill(self.c, (x, y, w, h))

    def _circle(self, x, y, r, width):
        r = int(r + 0.5)
        if r < 1:
            r = 1
        x, y = int(x + 0.5), int(y + 0.5)
        if self.alpha:
            size = 2 * r + 3
            c = size // 2
            layer = pygame.Surface((size, size), pygame.SRCALPHA)
            pygame.draw.circle(layer, self.c, (c, c), r, width)
            self.surf.blit(layer, (x - c, y - c))
        else:
            pygame.draw.circle(self.surf, self.c, (x, y), r, width)

    def circle(self, x, y, r):
        self._circle(x, y, r, 0)

    def ring(self, x, y, r):
        self._circle(x, y, r, 1)

    def line(self, x0, y0, x1, y1):
        pygame.draw.line(self.surf, self.c[:3], (int(x0 + 0.5), int(y0 + 0.5)),
                         (int(x1 + 0.5), int(y1 + 0.5)))

    def text(self, s, x, y):
        if not s:
            return
        key = (s, self.c)
        img = self._texts.get(key)
        if img is None:
            if len(self._texts) > TEXT_CACHE_MAX:
                self._texts.clear()
            img = self.font.render(s, True, self.c[:3])
            self._texts[key] = img
        self.surf.blit(img, (int(x), int(y)))

    def measure_text(self, s):
        return self.font.size(s)

    def new_image(self, w, h):
        return _Image(w, h)

    def blit(self, img, x, y, w, h):
        # Scaling the overview is the costliest call; redo it only when the
        # image or the size has changed.
        key = (id(img), img.version, w, h)
        if key != self._scaled_key:
            scaled = pygame.transform.scale(img.surf, (max(1, int(w)), max(1, int(h))))
            try:
                scaled = scaled.convert()   # display's pixel format: fast blits
            except pygame.error:
                pass
            self._scaled = scaled
            self._scaled_key = key
        self.surf.blit(self._scaled, (int(x), int(y)))
