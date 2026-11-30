"""Canvas for the badge display (the `screen` image, font.sins).

The Canvas interface the core renderer draws through (core/render.py):

    width, height             display size in pixels
    color(rgb) -> c           convert an (r, g, b[, a]) tuple, once, to the
                              device's colour value (a = 0..255 opacity)
    set_color(c)              colour for the following draw calls
    clear(c)                  fill the whole display
    rect(x, y, w, h)          filled rectangle (ints)
    circle(x, y, r)           filled circle
    ring(x, y, r)             1 px circle outline
    line(x0, y0, x1, y1)
    text(s, x, y)             top-left anchored
    measure_text(s) -> (w, h)
    new_image(w, h) -> img    off-screen image with img.set_color(c) and
                              img.put(x, y) (one pixel)
    blit(img, x, y, w, h)     draw img scaled to w x h (nearest neighbour)

Hot paths look the bound methods up once, so `rect`, `text`, `line` and
`measure_text` are the display's own methods here, not wrappers.
"""


class _Image:
    def __init__(self, w, h):
        img = image(w, h)
        img.antialias = image.OFF
        self.img = img
        self.put = img.put

    def set_color(self, c):
        self.img.pen = c


class BadgeCanvas:
    def __init__(self):
        screen.font = font.sins
        screen.antialias = image.OFF
        self.width = screen.width
        self.height = screen.height
        self.rect = screen.rectangle
        self.line = screen.line
        self.text = screen.text
        self.measure_text = screen.measure_text

    def color(self, rgb):
        return color.rgb(*rgb)

    def set_color(self, c):
        screen.pen = c

    def clear(self, c):
        screen.pen = c
        screen.rectangle(screen.clip)

    def circle(self, x, y, r):
        screen.shape(shape.circle(x, y, r))

    def ring(self, x, y, r):
        screen.shape(shape.circle(x, y, r).stroke(1))

    def new_image(self, w, h):
        return _Image(w, h)

    def blit(self, img, x, y, w, h):
        screen.blit(img.img, rect(x, y, w, h))
