"""
tools/make_decors.py - draws ALL the decors of the films with our own code (Pillow only).

    python tools/make_decors.py                  -> assets/decors/*.png (1280x720)
    python tools/make_decors.py forest sea       -> only these ones
    python tools/make_decors.py --svg            -> vector files in decors_svg/ (Illustrator, Inkscape, Figma)

Every decor keeps the same floor: the horizon of the ground is near y = 560 and the characters stand at y = 655.
Everything is drawn twice as big, then reduced: smooth lines. Any PNG with the same name can replace a decor.
"""
import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

W, H, S = 1280, 720, 2
INK = (74, 46, 28)
OUT = Path(__file__).resolve().parents[1] / "assets" / "decors"
WOOD, DARK, GOLD, CREAM, RED, GREEN, BLUE = "#8b5a2b", "#5e3422", "#e0a526", "#f4ecd8", "#c0392b", "#2e8b57", "#1f6f8b"


def rgb(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5)) if isinstance(color, str) else color


def hexa(color):
    return "#%02x%02x%02x" % tuple(rgb(color))


def path(points):
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(rgb(a), rgb(b)))


def rect(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def oval(cx, cy, rx, ry, a=0, b=360, n=48):
    return [(cx + rx * math.cos(math.radians(a + (b - a) * i / n)), cy + ry * math.sin(math.radians(a + (b - a) * i / n)))
            for i in range(n + 1)]


def arch(x, y, w, h, horseshoe=False):
    """Moroccan arch, (x, y) = bottom left."""
    r = w / 2
    top = oval(x + r, y - h + r, r * (1.08 if horseshoe else 1), r, 165 if horseshoe else 180, 375 if horseshoe else 360)
    return [(x, y)] + top + [(x + w, y)]


def dome(cx, y, r):
    return oval(cx, y, r, r * 1.08, 180, 360)


def right_of(points, cut):
    """The part of a form on the right of a vertical line (for the shadow side)."""
    out = []
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
        if x0 >= cut:
            out.append((x0, y0))
        if (x0 >= cut) != (x1 >= cut):
            out.append((cut, y0 + (y1 - y0) * (cut - x0) / (x1 - x0)))
    return out


class Scene:
    def __init__(self, top, bottom, seed=1):
        random.seed(seed)
        self.im = self.shade(top, bottom, 0, 600)
        self.svg, self.defs = [], []                               # the same drawing as vector shapes
        self.svg.append(f'<rect width="{W}" height="{H}" fill="{self.gradient(top, bottom, 0, 600)}"/>')

    def gradient(self, top, bottom, y0, y1):
        name = f"g{len(self.defs)}"
        self.defs.append(f'<linearGradient id="{name}" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="{y0:.1f}" y2="{max(y1, y0 + 1):.1f}">'
                         f'<stop offset="0" stop-color="{hexa(top)}"/><stop offset="1" stop-color="{hexa(bottom)}"/></linearGradient>')
        return f"url(#{name})"

    def spot(self, x, y, r, color, power):
        """A soft light as a radial gradient."""
        name = f"g{len(self.defs)}"
        self.defs.append(f'<radialGradient id="{name}"><stop offset="0" stop-color="{hexa(color)}" stop-opacity="{power}"/>'
                         f'<stop offset="1" stop-color="{hexa(color)}" stop-opacity="0"/></radialGradient>')
        self.svg.append(f'<circle cx="{x}" cy="{y}" r="{r:.1f}" fill="url(#{name})"/>')

    @staticmethod
    def shade(top, bottom, y0, y1):
        strip = Image.new("RGB", (1, H * S))
        for y in range(H * S):
            strip.putpixel((0, y), mix(top, bottom, min(1, max(0, (y / S - y0) / max(1, y1 - y0)))))
        return strip.resize((W * S, H * S))

    def mask(self, points):
        m = Image.new("L", self.im.size)
        ImageDraw.Draw(m).polygon([(x * S, y * S) for x, y in points], fill=255)
        return m

    def shape(self, points, color, line=3, light=0.14, dark=0.16, shadow=0, side=0.0):
        """A form with an ink outline, lighter at the top, darker at the bottom. side: shadow on its right part."""
        ys, xs = [p[1] for p in points], [p[0] for p in points]
        m = self.mask(points)
        ink = hexa(INK)
        if shadow:
            self.svg.append(f'<polygon points="{path([(x + shadow, y + shadow / 2) for x, y in points])}" fill="{ink}" opacity="0.2"/>')
            soft = ImageChops.offset(m, shadow * S, shadow * S // 2).filter(ImageFilter.GaussianBlur(shadow * S * 0.6))
            self.im.paste(Image.new("RGB", self.im.size, INK), (0, 0), soft.point(lambda v: int(v * 0.3)))
        self.im.paste(self.shade(mix(color, "#fff4d6", light), mix(color, "#4a2e1c", dark), min(ys), max(ys)), (0, 0), m)
        self.svg.append(f'<polygon points="{path(points)}" fill="{self.gradient(mix(color, "#fff4d6", light), mix(color, "#4a2e1c", dark), min(ys), max(ys))}"/>')
        if side:
            cut = min(xs) + (max(xs) - min(xs)) * (1 - side)
            band = ImageChops.multiply(m, self.mask(rect(cut, min(ys), max(xs) - cut, max(ys) - min(ys))))
            self.im.paste(Image.new("RGB", self.im.size, INK), (0, 0), band.point(lambda v: int(v * 0.16)))
            self.svg.append(f'<polygon points="{path(right_of(points, cut))}" fill="{ink}" opacity="0.16"/>')
        if line:
            self.line(points + points[:1], line)

    def line(self, points, width=3, color=INK):
        self.svg.append(f'<polyline points="{path(points)}" fill="none" stroke="{hexa(color)}" stroke-width="{width}" stroke-linejoin="round"/>')
        ImageDraw.Draw(self.im).line([(x * S, y * S) for x, y in points], fill=rgb(color), width=round(width * S), joint="curve")

    def glow(self, x, y, r, color="#ffe9a8", power=0.55):
        self.spot(x, y, r, color, power)
        m = Image.new("L", self.im.size)
        ImageDraw.Draw(m).ellipse([(x - r / 2) * S, (y - r / 2) * S, (x + r / 2) * S, (y + r / 2) * S], fill=int(255 * power))
        self.im.paste(Image.new("RGB", self.im.size, rgb(color)), (0, 0), m.filter(ImageFilter.GaussianBlur(r * S / 4)))

    def ground(self, top, bottom, y=560, line=True):
        self.im.paste(self.shade(top, bottom, y, H), (0, 0), self.mask(rect(0, y, W, H - y)))
        self.svg.append(f'<rect y="{y}" width="{W}" height="{H - y}" fill="{self.gradient(top, bottom, y, H)}"/>')
        soft = self.mask(rect(0, y, W, 16)).filter(ImageFilter.GaussianBlur(8 * S))
        self.im.paste(Image.new("RGB", self.im.size, INK), (0, 0), soft.point(lambda v: int(v * 0.22)))
        if line:
            self.line([(0, y), (W, y)])

    def pebbles(self, color, n=60, y0=580):
        for _ in range(n):
            y = random.uniform(y0, H)
            r = random.uniform(8, 13) * (0.6 + (y - 560) / 160)
            self.line(oval(random.uniform(0, W), y, r, r * 0.42), 1.6, color)

    def zellige(self, x, y, w, h):
        self.shape(rect(x, y, w, h), CREAM, 0, 0, 0)
        colors = [BLUE, GREEN, GOLD, RED]
        d = ImageDraw.Draw(self.im)
        for i in range(math.ceil(w / h)):
            cx, cy, r = x + (i + 0.5) * h, y + h / 2, h * 0.44
            if cx + r > x + w:
                break
            star = [(cx + (r if k % 2 == 0 else r * 0.62) * math.cos(k * math.pi / 8),
                     cy + (r if k % 2 == 0 else r * 0.62) * math.sin(k * math.pi / 8)) for k in range(16)]
            d.polygon([(a * S, b * S) for a, b in star], fill=rgb(colors[i % 4]))
            self.svg.append(f'<polygon points="{path(star)}" fill="{colors[i % 4]}"/><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * .28:.1f}" fill="{colors[(i + 2) % 4]}"/>')
            d.ellipse([(cx - r * .28) * S, (cy - r * .28) * S, (cx + r * .28) * S, (cy + r * .28) * S], fill=rgb(colors[(i + 2) % 4]))
        self.line(rect(x, y, w, h) + [(x, y)], 2.4)

    def lantern(self, x, y, k=1.0):
        self.glow(x, y + 35 * k, 150 * k)
        self.shape(oval(x, y + 10 * k, 12 * k, 12 * k, 180, 360), "#c98a12", 2.2)
        self.shape([(x - 17 * k, y + 10 * k), (x + 17 * k, y + 10 * k), (x + 11 * k, y + 56 * k), (x - 11 * k, y + 56 * k)], GOLD, 2.4)
        self.shape(rect(x - 6 * k, y + 19 * k, 12 * k, 27 * k), "#fff1b8", 1.8, 0, 0)

    def cloud(self, x, y, k=1.0, color="#fdf6e6"):
        layer = Image.new("L", self.im.size)
        d = ImageDraw.Draw(layer)
        for dx, dy, r in ((-60, 8, 26), (-25, -8, 36), (20, -14, 42), (62, 6, 28)):
            self.svg.append(f'<ellipse cx="{x + dx * k:.1f}" cy="{y + dy * k:.1f}" rx="{r * k:.1f}" ry="{r * k * .7:.1f}" fill="{hexa(color)}"/>')
            d.ellipse([(x + (dx - r) * k) * S, (y + (dy - r * .7) * k) * S, (x + (dx + r) * k) * S, (y + (dy + r * .7) * k) * S], fill=200)
        self.im.paste(Image.new("RGB", self.im.size, rgb(color)), (0, 0), layer.filter(ImageFilter.GaussianBlur(2 * S)))

    def hills(self, y, height, color, step=0.006, shift=0.0, line=2.4):
        top = [(x, y - height * (0.5 + 0.32 * math.sin(x * step + shift) + 0.18 * math.sin(x * step * 2.3 + shift * 2))) for x in range(-10, W + 20, 10)]
        self.shape([(-10, H)] + top + [(W + 10, H)], color, line, 0.1, 0.12)

    def palm(self, x, y, h, k=1.0):
        lean = h * 0.10
        trunk = [(x - 11 * k, y), (x - 6 * k + lean, y - h), (x + 6 * k + lean, y - h), (x + 12 * k, y)]
        self.shape(trunk, "#9a6a3a", 2.6, side=0.4)
        for i in range(1, int(h / 20)):
            t = i * 20 / h
            self.line([(x - 9 * k + lean * t, y - h * t), (x + 9 * k + lean * t, y - h * t + 5)], 1.6)
        cx, cy = x + lean, y - h
        for a in (-172, -140, -108, -72, -40, -8, 22, 158):
            r = 92 * k
            ax, ay = math.cos(math.radians(a)), math.sin(math.radians(a))
            tip = (cx + ax * r, cy + ay * r * 0.7 + 34 * k)
            mid = (cx + ax * r * .55, cy + ay * r * 0.75 - 6 * k)
            self.shape([(cx, cy), (mid[0], mid[1] - 9 * k), tip, (mid[0], mid[1] + 9 * k)], "#4c9a4a", 2)
        for dx in (-9, 0, 9):
            self.shape(oval(cx + dx * k, cy + 9 * k, 6 * k, 7 * k), "#a8571f", 1.6)

    def tree(self, x, y, h, k=1.0, color="#3f8f4f"):
        self.shape([(x - 17 * k, y), (x - 9 * k, y - h), (x + 9 * k, y - h), (x + 19 * k, y)], "#7a4a2b", 2.6, side=0.4)
        for dx, dy, r in ((-46, 8, 46), (46, 10, 46), (0, -34, 60), (-22, 22, 38), (24, 24, 38)):
            self.shape(oval(x + dx * k, y - h + dy * k, r * k, r * k * 0.86), color, 2.6, 0.2, 0.2)

    def house(self, x, y, w, h, color, windows=True, door=False):
        self.shape(rect(x, y - h, w, h), color, side=0.16)
        self.shape(rect(x - 6, y - h - 14, w + 12, 18), mix(color, "#8a4a26", 0.45), 2.4)
        if windows:
            for wx in range(int(x + 30), int(x + w - 50), 78):
                self.shape(arch(wx, y - h + 108, 34, 60), "#6b3f25", 2.4)
                self.line([(wx - 5, y - h + 110), (wx + 39, y - h + 110)], 4, "#f0d9b0")
        if door:
            self.shape(arch(x + w / 2 - 34, y, 68, 118), "#7a4a2b", 2.8)

    def save(self, name, folder=OUT):
        folder.mkdir(parents=True, exist_ok=True)
        if SVG:
            (folder / f"{name}.svg").write_text(
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}"><title>{name}</title>'
                f'<desc>Hikaya AI - generated by our code, tools/make_decors.py</desc><defs>{"".join(self.defs)}</defs>\n'
                + "\n".join(self.svg) + "\n</svg>\n", encoding="utf-8")
            return
        self.im.resize((W, H), Image.LANCZOS).save(folder / f"{name}.png", optimize=True)


def souk():
    s = Scene("#79c1e8", "#fbe7c6", 4)
    s.cloud(300, 90, 1.1); s.cloud(980, 60, .8)
    s.shape(rect(596, 95, 74, 330), "#d9a878", side=.3)                                  # minaret
    s.zellige(596, 130, 74, 24); s.shape(rect(588, 88, 90, 12), "#b9784a", 2.4); s.shape(rect(614, 48, 38, 40), "#d9a878", 2.4)
    s.shape(dome(633, 50, 20), GREEN, 2.4); s.line([(633, 28), (633, 8)], 3); s.shape(oval(633, 14, 4, 4), GOLD, 1.5)
    for x, w, h, c in ((-20, 260, 330, "#e6bb7c"), (430, 270, 290, "#ecca97"), (220, 226, 375, "#dba46c"), (690, 230, 340, "#d6985e")):
        s.house(x, 560, w, h, c)
    s.shape(rect(860, 235, 440, 326), "#cb8a5a", shadow=8)                                  # the shop
    s.shape(rect(850, 222, 460, 16), "#a8623a", 2.4)
    s.shape(arch(930, 562, 220, 268, True), DARK, dark=.35)
    for row, y in enumerate((405, 470)):
        s.shape(rect(945, y, 190, 8), WOOD, 2)
        for k in range(5):
            s.shape(oval(965 + k * 38, y - 17, 15, 17), [RED, GREEN, BLUE, GOLD, "#b5562f"][(k + row * 2) % 5], 2)
    s.zellige(860, 528, 70, 32); s.zellige(1150, 528, 130, 32)
    for i in range(9):
        x = 850 + i * 50
        s.shape([(x, 262), (x + 50, 262), (x + 54, 312), (x + 29, 326), (x + 4, 312)], RED if i % 2 == 0 else CREAM, 2.2, shadow=4 if i == 0 else 0)
    for k, c in enumerate((RED, BLUE, GOLD)):                                               # carpets for sale
        s.shape(rect(1172 + k * 34, 372, 30, 120), c, 2.2); s.line([(1187 + k * 34, 384), (1187 + k * 34, 480)], 3, CREAM)
    rope = [(x, 58 + 90 * 4 * (x / W) * (1 - x / W) * .75) for x in range(0, W + 1, 20)]
    s.line(rope, 2.6)
    for i, x in enumerate((170, 420, 660, 900, 1130)):
        s.lantern(x, 58 + 270 * (x / W) * (1 - x / W) + 8)
    s.ground("#ecce9c", "#cfa066"); s.pebbles("#b58a56", 75)
    for x in (62, 340):
        s.shape(rect(x, 494, 16, 92), "#6e4420", 2.4)
    for i, c in enumerate((RED, GOLD, "#d35400", "#7d8a2c")):                                 # spices
        s.shape([(63 + i * 78, 472)] + [(95 + i * 78 + 34 * math.cos(math.radians(a)), 472 + 52 * math.sin(math.radians(a))) for a in range(180, 361, 12)], c, 2.4)
    s.shape(rect(40, 470, 330, 26), WOOD, shadow=6)
    s.shape(oval(1215, 590, 46, 18), "#b98548", 2.4); s.shape([(1169, 590), (1178, 545), (1252, 545), (1261, 590)], "#c99a5c", 2.4)
    for dx in (-24, 0, 24):
        s.shape(oval(1215 + dx, 541, 17, 15), "#e8892c", 2)                                       # oranges
    s.save("souk", FOLDER)


def house():
    s = Scene("#f0d8ac", "#e2bf8c", 7)
    for i in range(9):
        s.shape(rect(i * 160 - 20, 0, 26, 44), WOOD, 2.2)                                   # beams
    s.shape(rect(0, 34, W, 14), "#7a4a2b", 2.2)
    s.shape(arch(110, 392, 190, 262, True), "#7fc4ea", 3.4, .3, 0)                                # window and its light
    s.shape(dome(170, 392, 34), "#e6bb7c", 2); s.shape(rect(222, 330, 34, 62), "#dba46c", 2)
    for k in range(1, 4):
        s.line([(110 + k * 47.5, 392), (110 + k * 47.5, 150)], 2.6)
    s.line([(110, 270), (300, 270)], 2.6); s.shape(rect(96, 390, 218, 14), WOOD, 2.4)
    s.shape([(150, 390), (156, 362), (186, 362), (192, 390)], "#b5562f", 2.2)
    for dx, dy in ((-18, -22), (0, -34), (18, -22)):
        s.shape(oval(171 + dx, 362 + dy * .7, 13, 17), GREEN, 2)                             # mint pot
    s.zellige(0, 430, W, 44); s.shape(rect(0, 474, W, 90), "#f6e8cd", 0)
    s.shape(rect(470, 170, 190, 12), WOOD, 2.4, shadow=6)                                       # shelf
    for k, c in enumerate((BLUE, "#b5562f", GOLD, GREEN)):
        s.shape(oval(495 + k * 46, 150, 17, 19), c, 2.2); s.shape(rect(488 + k * 46, 126, 14, 10), c, 2)
    s.shape(oval(800, 215, 46, 46), BLUE, 2.8); s.shape(oval(800, 215, 30, 30), CREAM, 2); s.shape(oval(800, 215, 14, 14), GOLD, 2)
    s.shape(arch(970, 566, 220, 345, True), "#d9a060", 2.8); s.shape(arch(986, 566, 188, 318, True), "#7a4a2b", 2.8, side=.5)
    s.line([(1080, 566), (1080, 250)], 2.6)
    for i in range(4):
        for j in range(5):
            s.shape(oval(1010 + i * 47, 320 + j * 50, 4, 4), GOLD, 1.2)
    s.shape(oval(1062, 440, 9, 9), GOLD, 2.4)
    s.line([(640, 40), (640, 72)], 2.6); s.lantern(640, 70, 1.5)
    s.ground("#cb8a5a", "#9c5f36", 564)
    for k in range(1, 9):
        s.line([(W / 2 + (k - 4.5) * 170, 564), (W / 2 + (k - 4.5) * 300, H)], 1.4, "#a56a40")
    s.shape(oval(640, 652, 330, 58), "#b03a2e", 3, .1, .1); s.shape(oval(640, 652, 285, 46), GOLD, 2, 0, 0)
    s.shape(oval(640, 652, 272, 42), "#8f2a24", 2, .1, .1)
    for k in range(-4, 5):
        s.shape([(640 + k * 52, 634), (658 + k * 52, 652), (640 + k * 52, 670), (622 + k * 52, 652)], GOLD if k % 2 else CREAM, 1.6)
    s.shape(rect(-5, 470, 290, 100), GREEN, shadow=8); s.shape(rect(-5, 470, 290, 20), GOLD, 2.4)
    for k, c in enumerate((RED, BLUE, "#d35400")):
        s.shape(rect(10 + k * 90, 428, 78, 48), c, 2.4); s.line([(22 + k * 90, 452), (76 + k * 90, 452)], 3, CREAM)
    s.shape(rect(338, 522, 120, 44), WOOD, shadow=6)                                              # table, bread, teapot
    for k in range(3):
        s.shape(oval(362 + k * 24, 512, 16, 10), "#d08a3c", 2)
    s.shape(oval(432, 502, 16, 18), "#cfd6d8", 2.2); s.line([(446, 500), (460, 486)], 5); s.shape([(424, 486), (432, 472), (440, 486)], "#cfd6d8", 2)
    s.save("house", FOLDER)


def shop():
    s = Scene("#dca06a", "#c07d48", 9)
    for i in range(1, 9):
        s.line([(i * 150, 0), (i * 150, 505)], 1.4, "#b87440")
    for row in range(3):
        y, x = 150 + row * 122, 84
        s.shape(rect(60, y - 92, W - 120, 92), "#9a5f34", 0, 0, .25)
        while x < W - 150:
            c = random.choice(("#b5562f", GREEN, BLUE, GOLD, RED, CREAM))
            kind = random.choice(("pot", "jar", "box", "tajine", "cloth"))
            if kind == "pot":
                s.shape(oval(x + 24, y - 24, 23, 24), c, 2.3); s.shape(rect(x + 14, y - 56, 20, 11), c, 2)
            elif kind == "jar":
                s.shape(rect(x + 5, y - 58, 36, 58), c, 2.3); s.shape(rect(x + 2, y - 66, 42, 10), WOOD, 2); s.shape(rect(x + 10, y - 38, 26, 18), CREAM, 1.5)
            elif kind == "box":
                s.shape(rect(x, y - 42, 52, 42), c, 2.3); s.line([(x + 26, y - 42), (x + 26, y)], 3, GOLD)
            elif kind == "tajine":
                s.shape([(x + 4, y - 14), (x + 26, y - 66), (x + 48, y - 14)], "#b5562f", 2.3); s.shape(rect(x, y - 14, 52, 13), "#9b4626", 2.2)
            else:
                for k in range(4):
                    s.shape(rect(x, y - 13 * (k + 1), 54, 13), (RED, GOLD, BLUE, GREEN)[k], 1.8)
            x += 68
        s.shape(rect(50, y, W - 100, 14), "#6e4420", 2.6, shadow=8)
    s.zellige(0, 500, W, 42); s.ground("#8f5c2e", "#5f3a1c", 542)
    for k in range(1, 6):
        s.line([(0, 542 + k * k * 7), (W, 542 + k * k * 7)], 1.5, "#6e4420")
    for x, c in ((70, "#c9a063"), (170, "#d2ab70")):                                                    # sacks
        s.shape([(x - 46, 604), (x - 52, 540), (x - 30, 506), (x + 30, 506), (x + 52, 540), (x + 46, 604)], c, 2.8, shadow=6)
        s.shape(oval(x, 508, 32, 12), RED if x < 100 else GOLD, 2.2)
    s.shape(rect(880, 470, 370, 130), WOOD, shadow=10); s.shape(rect(868, 452, 394, 24), "#6e4420", 2.8)
    for k in range(3):
        s.shape(rect(905 + k * 116, 495, 92, 82), "#a06a36", 2.2)
    s.line([(1070, 452), (1070, 372)], 5); s.line([(1010, 384), (1130, 384)], 4); s.shape(oval(1070, 372, 7, 7), GOLD, 2)    # scale
    for x in (1010, 1130):
        s.line([(x, 384), (x - 20, 420)], 1.6); s.line([(x, 384), (x + 20, 420)], 1.6); s.shape(oval(x, 420, 25, 13, 0, 180), GOLD, 2.2)
    for k in range(4):
        s.shape(oval(935 + (k % 2) * 16, 446 - (k // 2) * 8, 13, 5), GOLD, 1.6)
    for x in (300, 760):
        s.line([(x, 0), (x, 26)], 2.6); s.lantern(x, 24, 1.3)
    s.save("shop", FOLDER)


def forest():
    s = Scene("#9fd3c7", "#e6f0c0", 11)
    s.glow(640, 210, 420, "#fff6c9", .7)
    for k in range(12):                                                                              # far trees
        s.shape(oval(k * 118 - 10, 330 + (k % 3) * 16, 92, 150), mix("#8dbf8e", "#a9cf9f", (k % 4) / 4), 0, .1, .1)
    s.hills(560, 90, "#7fb573", .009, 1, 0)
    for x, h, k in ((215, 230, 1.0), (1010, 240, 1.05), (430, 190, .72), (815, 185, .7)):
        s.tree(x, 575, h, k, "#5aa35a")
    s.ground("#8fbf62", "#5f9445", 565)
    path = [(560, 566), (700, 566), (930, H), (330, H)]
    s.shape(path, "#d9b87e", 2.2, .1, .1)
    s.tree(60, 600, 330, 1.55); s.tree(1225, 600, 340, 1.6, "#37824a")
    s.shape(rect(330, 556, 74, 40), "#8b5a2b", 2.6, side=.3); s.shape(oval(367, 556, 37, 12), "#d9a96a", 2.4); s.line(oval(367, 556, 20, 6), 1.6)
    for x, y in ((185, 640), (470, 610), (865, 605), (1090, 640), (985, 690), (290, 695)):
        for a in (-24, -8, 8, 24):
            s.line([(x, y), (x + a * .8, y - 24 + abs(a) * .4)], 3, "#3f7a35")
    for x, y in ((150, 672), (900, 660), (1130, 690)):
        s.shape(rect(x - 5, y - 14, 10, 17), CREAM, 2); s.shape(oval(x, y - 14, 19, 15, 180, 360), RED, 2.2)
        for dx in (-9, 3):
            s.shape(oval(x + dx, y - 21, 3, 3), CREAM, 0)
    s.save("forest", FOLDER)


def village():
    s = Scene("#6fbbe6", "#fdebc8", 13)
    s.cloud(260, 95); s.cloud(700, 70, 1.2); s.cloud(1080, 120, .8)
    peaks = [(-20, 560), (90, 300), (190, 380), (340, 215), (480, 370), (640, 250), (800, 390), (960, 230), (1110, 370), (1220, 290), (1310, 400), (1310, 560)]
    s.shape(peaks, "#a58ba0", 2.4)
    for x, y in ((340, 215), (640, 250), (960, 230)):                                                    # snow of the Atlas
        s.shape([(x, y), (x - 38, y + 44), (x - 14, y + 34), (x, y + 52), (x + 16, y + 34), (x + 40, y + 46)], "#ffffff", 1.6, 0, .05)
    s.hills(570, 170, "#a9b76a", .005, 2); s.hills(580, 95, "#c3b36c", .008, 4)
    for x, w, h, c in ((90, 190, 150, "#c98a58"), (255, 150, 205, "#d79c68"), (900, 170, 185, "#cf9260"), (1050, 220, 140, "#dda873")):
        s.house(x, 562, w, h, c, h > 160, h < 160)
        for k in range(4):
            s.shape(rect(x + 8 + k * (w - 26) / 3, 562 - h - 26, 13, 13), c, 2)
    s.ground("#dcc07f", "#b8944f", 562)
    s.shape([(560, 563), (680, 563), (860, H), (360, H)], "#ecd6a2", 2, .05, .08); s.pebbles("#a98548", 30)
    s.palm(500, 575, 185, .95); s.palm(815, 570, 150, .8)
    s.shape(rect(1150, 560, 104, 58), "#b9a78e", 2.8, shadow=6)                                            # well
    for k in range(3):
        s.line([(1150, 575 + k * 15), (1254, 575 + k * 15)], 1.5)
    s.shape(oval(1202, 560, 52, 15), "#3b6f86", 2.6)
    for x in (1158, 1246):
        s.line([(x, 560), (x, 478)], 6)
    s.shape([(1140, 482), (1202, 446), (1264, 482)], "#a8623a", 2.8); s.line([(1202, 482), (1202, 535)], 2); s.shape(rect(1191, 530, 22, 20), WOOD, 2)
    for x in (40, 300):
        for a in range(-24, 25, 8):
            s.line([(x + a / 3, 640), (x + a, 594 + abs(a) / 3)], 3, "#7d8a3a")
    s.save("village", FOLDER)


def palace():
    s = Scene("#f3dcb0", "#e4bd86", 15)
    s.shape(rect(0, 0, W, 60), GREEN, 2.6); s.zellige(0, 60, W, 46)
    for x in (40, 370, 700, 1030):                                                                          # arcades on a garden
        s.shape(arch(x, 562, 210, 400, True), "#8fd0ea", 3, .1, 0)
        clip, before = s.mask(arch(x, 562, 210, 400, True)), s.im.copy()
        s.defs.append(f'<clipPath id="c{x}"><polygon points="{path(arch(x, 562, 210, 400, True))}"/></clipPath>')
        s.svg.append(f'<g clip-path="url(#c{x})">')
        s.shape(rect(x - 20, 440, 260, 130), "#6fae5e", 2.2); s.palm(x + 95, 500, 130, .62)
        s.svg.append("</g>")
        s.im = Image.composite(s.im, before, clip); s.line(arch(x, 562, 210, 400, True), 3.4)
        s.line(arch(x - 14, 562, 238, 418, True), 3, GOLD)
    for x in (0, 310, 640, 970, 1262):
        s.shape(rect(x - 16, 250, 34, 314), CREAM, 2.6, side=.35); s.shape(rect(x - 26, 236, 54, 20), GOLD, 2.4); s.shape(rect(x - 26, 544, 54, 22), GOLD, 2.4)
    for x in (145, 475, 805, 1135):
        s.line([(x, 106), (x, 124)], 2.4); s.lantern(x, 122, 1.0)
    s.ground("#e9d3b0", "#bd8d5e", 564)
    for k in range(-9, 10):
        s.line([(W / 2 + k * 80, 564), (W / 2 + k * 190, H)], 1.5, "#b5875a")
    for y in (584, 616, 664):
        s.line([(0, y), (W, y)], 1.5, "#b5875a")
    s.shape([(520, 566), (760, 566), (900, H), (380, H)], "#a8322a", 2.8, .1, .1); s.line([(538, 566), (412, H)], 4, GOLD); s.line([(742, 566), (868, H)], 4, GOLD)
    s.shape(arch(565, 566, 150, 235), "#a8322a", 3.2, shadow=8); s.shape(arch(585, 520, 110, 165), "#7b1f3a", 2.4)         # throne
    s.shape(rect(550, 500, 180, 40), GOLD, 2.8); s.shape(rect(562, 484, 156, 22), RED, 2.6)
    for x in (550, 712):
        s.shape(rect(x, 450, 18, 118), GOLD, 2.6); s.shape(oval(x + 9, 446, 12, 12), RED, 2.2)
    s.shape(oval(640, 326, 13, 13), GOLD, 2.2)
    s.save("palace", FOLDER)


def desert():
    s = Scene("#f6a35c", "#fde6b0", 17)
    s.glow(930, 230, 330, "#fff3bd", .8); s.shape(oval(930, 230, 52, 52), "#ffe28a", 0, .3, 0)
    s.hills(520, 190, "#eab871", .0045, .5); s.hills(560, 150, "#e2a85c", .006, 2.4); s.hills(590, 90, "#d89a4d", .008, 4.4)
    for k, x in enumerate((520, 600, 680)):                                                                  # caravan far away
        y = 402 - k * 2
        s.shape(oval(x, y, 24, 11), "#8a5530", 1.6); s.shape(oval(x, y - 11, 9, 9), "#8a5530", 1.6)
        s.line([(x + 20, y - 3), (x + 32, y - 24), (x + 42, y - 24)], 5, "#8a5530")
        for dx in (-15, -8, 9, 16):
            s.line([(x + dx, y + 6), (x + dx, y + 30)], 3, "#8a5530")
    s.ground("#e8b568", "#c98a42", 575, False)
    for k in range(9):
        y = 592 + k * 15
        s.line([(x, y + 4 * math.sin(x * .013 + k * 1.7)) for x in range(random.randint(0, 200), random.randint(900, W), 14)], 1.6, "#bf823c")
    s.shape([(905, 590), (1040, 405), (1210, 590)], "#8f2f28", 3, shadow=9)                                       # tent
    s.shape([(1040, 405), (1210, 590), (1265, 575), (1085, 398)], "#6d221e", 2.8)
    s.shape([(1005, 590), (1040, 470), (1080, 590)], DARK, 2.6)
    for t in (.35, .62):
        s.line([(1040 - 135 * t, 405 + 185 * t), (1040 + 170 * t, 405 + 185 * t)], 5, GOLD) if t < .4 else None
    s.shape(oval(160, 598, 150, 18), "#5ea9bd", 2.2, .2, 0)                                                     # oasis
    s.palm(60, 598, 220, 1.1); s.palm(250, 592, 160, .85)
    for x in (30, 130, 290):
        for a in range(-18, 19, 9):
            s.line([(x, 604), (x + a, 580 + abs(a) / 2)], 3, "#5f8a3a")
    s.save("desert", FOLDER)


def sea():
    s = Scene("#58b4e6", "#e9f6f4", 19)
    s.cloud(200, 100, 1.2); s.cloud(620, 70); s.cloud(1010, 130, 1.1)
    s.shape(rect(0, 330, W, 240), "#2f8fb3", 2.2, .18, .05)
    for k in range(46):
        x, y = random.uniform(0, W), random.uniform(350, 520)
        w = 14 + (y - 340) * .22
        s.line([(x, y), (x + w / 2, y - 4), (x + w, y)], 2, "#a8dbe6")
    s.shape([(980, 334), (980, 230), (1010, 230), (1010, 200), (1090, 200), (1090, 240), (1180, 240), (1180, 215), (1290, 215), (1290, 420), (1130, 390), (1040, 350)], "#d9a878", 2.8)  # old walls
    for x in range(984, 1280, 26):
        s.shape(rect(x, (218 if x < 1010 else 188 if x < 1086 else 228 if x < 1176 else 203), 13, 14), "#d9a878", 1.8)
    s.shape(arch(1205, 372, 50, 92), DARK, 2.4)
    for x, y, k, c in ((270, 415, 1.0, BLUE), (700, 385, .66, RED)):                                                 # boats
        s.line([(x, y), (x, y - 125 * k)], 4)
        s.shape([(x + 5, y - 120 * k), (x + 5, y - 16 * k), (x + 74 * k, y - 26 * k)], CREAM, 2.4)
        s.shape([(x - 84 * k, y - 10 * k), (x + 90 * k, y - 10 * k), (x + 60 * k, y + 26 * k), (x - 58 * k, y + 26 * k)], c, 2.8)
        s.line([(x - 78 * k, y), (x + 82 * k, y)], 4, GOLD)
    shore = [(x, 556 + 9 * math.sin(x * .012)) for x in range(-10, W + 20, 10)]
    s.shape([(-10, H)] + [(x, y - 13) for x, y in shore] + [(W + 10, H)], "#f7fbf7", 0, 0, 0)
    s.shape([(-10, H)] + shore + [(W + 10, H)], "#ecd09a", 2, .1, .16); s.pebbles("#c9a368", 34, 600)
    s.shape(rect(1040, 556, 110, 66), WOOD, 2.6, shadow=6); s.line([(1040, 589), (1150, 589)], 2.4)                          # crate, net, shells
    for x in (1060, 1095, 1130):
        s.shape(oval(x, 552, 22, 8), "#b9c7cc", 2); s.shape([(x - 20, 552), (x - 32, 545), (x - 32, 559)], "#b9c7cc", 1.8)
    for x, y in ((150, 660), (420, 690), (860, 672)):
        s.shape(oval(x, y, 15, 13, 180, 360), "#f2b8a0", 2); s.line([(x, y), (x, y - 12)], 1.5); s.line([(x, y), (x - 9, y - 9)], 1.5); s.line([(x, y), (x + 9, y - 9)], 1.5)
    s.save("sea", FOLDER)


ALL = {f.__name__: f for f in (souk, house, shop, forest, village, palace, desert, sea)}
SVG = "--svg" in sys.argv
FOLDER = OUT.parents[1] / "decors_svg" if SVG else OUT

if __name__ == "__main__":
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    FOLDER = next((Path(a[6:]) for a in sys.argv[1:] if a.startswith("--out=")), FOLDER)
    for name in names or ALL:
        ALL[name]()
        print(name)
