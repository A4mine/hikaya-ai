"""
generation/cutout/ambience.py - the decors are alive: our code moves things in the picture.

Everything is a function of the time t only, so that several programs can draw pieces of the film at the
same time and the pieces still join perfectly.

  outside : clouds that drift BEHIND the houses and the trees (we find the sky by its colour), birds
  sea     : the water moves, the light shines on it
  forest  : leaves that fall          village : petals of the almond trees
  desert  : sand in the wind          inside  : dust in the light, lanterns whose light trembles
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1280, 720
OUTSIDE = {"souk", "village", "desert", "sea", "forest"}
CLOUDS = {"souk", "village", "sea", "desert"}


def _hsv(decor):
    a = np.asarray(decor.convert("HSV")).astype(int)
    return a[..., 0] * 360 / 255, a[..., 1] / 255, a[..., 2] / 255


def sky_mask(decor, name):
    """White where the sky is: the right colour, and joined to the top of the picture."""
    h, s, v = _hsv(decor)
    blue = (h > 165) & (h < 250) & (v > 0.55)
    if name == "desert":                                         # an evening sky: the bright part of the top
        blue |= (v > 0.8) & (h < 60)
    blue |= (s < 0.16) & (v > 0.85)                              # its own white clouds
    blue[int(H * 0.52):] = False
    ok = np.minimum.accumulate(blue.astype(np.uint8), axis=0)    # from the top down, without a hole
    mask = Image.fromarray(ok * 255).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
    return mask if ok[: H // 2].mean() > 0.04 else None


def water_box(decor):
    """The rows of the sea: the first and the last line where the water is most of the width."""
    h, s, v = _hsv(decor)
    water = ((h > 150) & (h < 225) & (s > 0.3)).mean(1)
    rows = [y for y in range(int(H * 0.40), int(H * 0.80)) if water[y] > 0.45]
    return (rows[0], rows[-1]) if len(rows) > 30 else None


def _cloud(seed, width):
    rng = np.random.default_rng(seed)
    im = Image.new("L", (width, width // 2), 0)
    d = ImageDraw.Draw(im)
    for _ in range(9):
        r = rng.uniform(0.10, 0.20) * width
        x, y = rng.uniform(0.22, 0.78) * width, width * 0.33 - rng.uniform(0, 0.10) * width
        d.ellipse((x - r, y - r * 0.8, x + r, y + r * 0.8), fill=255)
    d.rectangle((0, int(width * 0.36), width, width), fill=0)
    return im.filter(ImageFilter.GaussianBlur(3)).point(lambda p: int(p * 0.72))


def _dot(size, color, blur):
    im = Image.new("RGBA", (size * 3, size * 3), (*color[:3], 0))
    ImageDraw.Draw(im).ellipse((size, size, size * 2, size * 2), fill=color)
    return im.filter(ImageFilter.GaussianBlur(blur))


def _leaf(color, size):
    im = Image.new("RGBA", (size * 2, size * 2), (*color, 0))
    ImageDraw.Draw(im).ellipse((2, size * 0.6, size * 2 - 2, size * 1.4), fill=(*color, 255), outline=(60, 45, 25, 255))
    return [im.rotate(a, resample=Image.BICUBIC) for a in range(0, 360, 20)]


class Ambience:
    """One decor that moves. back(t) = the decor, before the characters. front(frame, t) = what flies in front of them."""

    def __init__(self, name, decor):
        self.name, self.decor, rng = name, decor.convert("RGBA"), np.random.default_rng(sum(map(ord, name)))
        self.sky = sky_mask(decor, name) if name in CLOUDS else None
        self.clouds = [(_cloud(k, w), x, y, v) for k, (w, x, y, v) in
                       enumerate([(300, 100, 20, 9), (220, 620, 70, 13), (360, 1050, 5, 7)])] if self.sky else []
        self.water = water_box(decor) if name == "sea" else None
        if self.water:                                           # only the water moves, not the boats
            h, s, v = _hsv(self.decor.crop((0, self.water[0], W, self.water[1])))
            wet = Image.fromarray(((h > 145) & (h < 230) & (s > 0.24)).astype(np.uint8) * 255)
            self.wet = wet.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.GaussianBlur(1.5))
        self.lights = self._lights() if name in ("house", "shop", "palace", "souk") else None
        self.bits, self.speed = [], (0, 0)
        if name in ("forest", "village"):
            colors = [(196, 140, 48), (120, 150, 60), (170, 96, 40)] if name == "forest" else [(250, 214, 222), (255, 236, 240)]
            self.kinds = [_leaf(c, 8 if name == "forest" else 5) for c in colors]
            self.speed = (-26, 48)
        elif name == "desert":
            self.kinds = [[_dot(s, (255, 226, 170, 150), 1.2)] for s in (3, 4, 6)]
            self.speed = (170, 10)
        elif name in ("house", "shop", "palace"):
            self.kinds = [[_dot(s, (255, 240, 200, 120), 1.4)] for s in (3, 4, 5)]
            self.speed = (7, -9)
        else:
            self.kinds = []
        count = {"forest": 14, "village": 12, "desert": 34}.get(name, 26)
        if self.kinds:
            self.bits = [(rng.uniform(0, W + 80), rng.uniform(0, H + 80), rng.uniform(0.6, 1.4), rng.uniform(0, 6.3), k % len(self.kinds))
                         for k in range(count)]

    def _lights(self):
        """The warm glow of the lanterns: the brightest yellow parts of the picture, made large and soft."""
        h, s, v = _hsv(self.decor)
        spots = ((h > 28) & (h < 62) & (v > 0.93) & (s > 0.18) & (s < 0.75)).astype(np.uint8) * 255
        spots[int(H * 0.6):] = 0
        glow = np.asarray(Image.fromarray(spots).filter(ImageFilter.MinFilter(5)).resize((320, 180)).filter(ImageFilter.GaussianBlur(9)))
        if glow.max() < 12:
            return None
        glow = Image.fromarray((glow / glow.max() * 90).astype(np.uint8)).resize((W, H), Image.BILINEAR)
        return glow

    def back(self, t):
        frame = self.decor.copy()
        if self.water:
            y0, y1 = self.water
            sea = np.asarray(self.decor)[y0:y1]
            rows = np.arange(y1 - y0)
            deep = np.minimum(1, rows / 40) * np.minimum(1, (y1 - y0 - rows) / 12)        # still at the horizon and at the quay
            move = np.rint(deep * 5 * np.sin(rows / 7.0 - t * 2.2)).astype(int)
            cols = np.clip(np.arange(W)[None, :] + move[:, None], 0, W - 1)
            moved = sea[rows[:, None], cols]
            frame.paste(Image.fromarray(moved), (0, y0), self.wet)
        if self.clouds:
            layer = Image.new("L", (W, H), 0)
            for im, x, y, v in self.clouds:
                layer.paste(im, (int((x + v * t * 1.6) % (W + im.width)) - im.width, y), im)
            layer = Image.fromarray((np.asarray(layer).astype(np.uint16) * np.asarray(self.sky) // 255).astype(np.uint8))
            frame.paste((255, 250, 240, 255), (0, 0), layer)
        if self.name in CLOUDS and self.sky:                      # three birds, now and then
            self._birds(frame, t)
        if self.lights:
            k = 0.55 + 0.25 * np.sin(t * 5.1) * np.sin(t * 1.7) + 0.2 * np.sin(t * 0.9)
            frame.paste((255, 214, 120, 255), (0, 0), self.lights.point(lambda p: int(p * max(0, k))))
        return frame

    def _birds(self, frame, t):
        d = ImageDraw.Draw(frame)
        for k in range(3):
            x = (t * 62 + 200 - k * 46) % (W + 500) - 100
            y = 92 + 22 * k * (-1) ** k + 12 * np.sin(t * 0.8 + k)
            if not 0 < x < W or self.sky.getpixel((int(x), int(y))) < 200:
                continue
            wing = 6 * np.sin(t * 9 + k * 1.3)
            d.line([(x - 11, y - wing), (x - 4, y - 2), (x, y), (x + 4, y - 2), (x + 11, y - wing)], fill=(60, 50, 50, 255), width=2)

    def front(self, frame, t):
        vx, vy = self.speed
        for x, y, f, phase, k in self.bits:
            shapes = self.kinds[k]
            im = shapes[int(t * 6 * f + phase * 3) % len(shapes)]
            px = (x + vx * f * t + 14 * np.sin(t * 1.3 + phase)) % (W + 80) - 40
            py = (y + vy * f * t + 5 * np.sin(t * 0.9 + phase)) % (H + 80) - 40
            if 0 <= px <= W - im.width and 0 <= py <= H - im.height:
                frame.alpha_composite(im, (int(px), int(py)))
        return frame
