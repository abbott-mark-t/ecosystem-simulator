"""Canvas (see platforms/badge/badge_canvas.py) drawing into a PIL image,
at any size -- for testing the core at other resolutions on CPython."""
from PIL import Image, ImageDraw, ImageFont


class _Image:
    def __init__(self, w, h):
        self.im = Image.new("RGB", (w, h)); self.c = (0, 0, 0)
    def set_color(self, c): self.c = c
    def put(self, x, y): self.im.putpixel((int(x), int(y)), self.c[:3])


class PILCanvas:
    def __init__(self, w, h, font_px=10):
        self.width, self.height = w, h
        self.im = Image.new("RGB", (w, h)); self.d = ImageDraw.Draw(self.im, "RGBA")
        try: self.font = ImageFont.load_default(size=font_px)
        except TypeError: self.font = ImageFont.load_default()
        self.c = (0, 0, 0, 255); self.calls = 0
    def color(self, rgb): return tuple(rgb) + ((255,) if len(rgb) == 3 else ())
    def set_color(self, c): self.c = c
    def clear(self, c): self.d.rectangle([0, 0, self.width, self.height], fill=c[:3])
    def rect(self, x, y, w, h):
        self.calls += 1
        if w > 0 and h > 0: self.d.rectangle([x, y, x + w - 1, y + h - 1], fill=self.c)
    def circle(self, x, y, r): self.calls += 1; self.d.ellipse([x - r, y - r, x + r, y + r], fill=self.c)
    def ring(self, x, y, r): self.calls += 1; self.d.ellipse([x - r, y - r, x + r, y + r], outline=self.c)
    def line(self, x0, y0, x1, y1): self.d.line([x0, y0, x1, y1], fill=self.c)
    def text(self, s, x, y): self.d.text((x, y), s, fill=self.c, font=self.font)
    def measure_text(self, s):
        l, t, r, b = self.font.getbbox(s + "Ag")
        return (int(self.font.getlength(s)), b)
    def new_image(self, w, h): return _Image(w, h)
    def blit(self, img, x, y, w, h):
        self.im.paste(img.im.resize((max(1, w), max(1, h)), Image.NEAREST), (x, y))
