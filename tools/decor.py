"""decor.py - draws a flat cartoon souk background (1280x720) with cairo, in the style of our drawings."""
import math
import random
import cairocffi as cairo

W, H = 1280, 720
INK = (0.29, 0.18, 0.11)


def hexc(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def fill_stroke(cr, color, lw=3):
    cr.set_source_rgb(*hexc(color)); cr.fill_preserve()
    cr.set_source_rgb(*INK); cr.set_line_width(lw); cr.stroke()


def arch(cr, x, y, w, h):
    """Moroccan horseshoe arch: rectangle with a round top. (x, y) = bottom-left."""
    r = w / 2
    cr.move_to(x, y); cr.line_to(x, y - h + r)
    cr.arc(x + r, y - h + r, r, math.pi, 2 * math.pi)
    cr.line_to(x + w, y); cr.close_path()


def zellige(cr, x, y, w, h, colors=('#1f6f8b', '#2e8b57', '#f4ecd8', '#c0392b')):
    cr.save(); cr.rectangle(x, y, w, h); cr.clip()
    s = h
    for i in range(int(w / s) + 2):
        cx = x + i * s
        cr.set_source_rgb(*hexc(colors[i % len(colors)])); cr.rectangle(cx, y, s, h); cr.fill()
        cr.set_source_rgb(*hexc('#f4ecd8'))
        cr.move_to(cx + s / 2, y + 3); cr.line_to(cx + s - 3, y + h / 2); cr.line_to(cx + s / 2, y + h - 3); cr.line_to(cx + 3, y + h / 2); cr.close_path(); cr.fill()
        cr.set_source_rgb(*hexc(colors[(i + 2) % len(colors)]))
        cr.arc(cx + s / 2, y + h / 2, s / 6, 0, 2 * math.pi); cr.fill()
    cr.restore()
    cr.rectangle(x, y, w, h); cr.set_source_rgb(*INK); cr.set_line_width(2.5); cr.stroke()


def draw(path='decor_souk.png'):
    random.seed(4)
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(surf)
    cr.set_line_join(cairo.LINE_JOIN_ROUND); cr.set_line_cap(cairo.LINE_CAP_ROUND)

    g = cairo.LinearGradient(0, 0, 0, 380)               # sky
    g.add_color_stop_rgb(0, *hexc('#8ecae6')); g.add_color_stop_rgb(1, *hexc('#fbe7c6'))
    cr.set_source(g); cr.paint()

    # far buildings
    for x, w, h, col in [(-20, 260, 330, '#e3b778'), (220, 230, 380, '#d9a066'), (430, 300, 300, '#e8c48f'),
                         (700, 240, 360, '#d4955a'), (920, 380, 320, '#e3b778')]:
        cr.rectangle(x, 560 - h, w, h); fill_stroke(cr, col)
        for wx in range(x + 30, x + w - 40, 75):            # small arched windows
            arch(cr, wx, 560 - h + 110, 34, 60); fill_stroke(cr, '#7a4a2b', 2.5)
        cr.rectangle(x - 6, 560 - h - 14, w + 12, 18); fill_stroke(cr, '#b9784a', 2.5)

    # rope with lanterns
    cr.move_to(0, 70); cr.curve_to(400, 150, 880, 150, W, 70); cr.set_source_rgb(*INK); cr.set_line_width(3); cr.stroke()
    for lx in [170, 420, 660, 900, 1130]:
        t = lx / W
        ly = 70 + 4 * t * (1 - t) * 60
        cr.move_to(lx, ly); cr.line_to(lx, ly + 22); cr.stroke()
        cr.move_to(lx - 16, ly + 30); cr.line_to(lx + 16, ly + 30); cr.line_to(lx + 11, ly + 72); cr.line_to(lx - 11, ly + 72); cr.close_path()
        fill_stroke(cr, '#e0a526', 2.5)
        cr.rectangle(lx - 6, ly + 40, 12, 22); fill_stroke(cr, '#fff1b8', 2)
        cr.move_to(lx - 12, ly + 30); cr.curve_to(lx - 10, ly + 18, lx + 10, ly + 18, lx + 12, ly + 30); fill_stroke(cr, '#c98a12', 2.5)

    # shop on the right: arch door, zellige, striped awning
    cr.rectangle(860, 250, 420, 320); fill_stroke(cr, '#c98656')
    arch(cr, 930, 570, 220, 270); fill_stroke(cr, '#5e3422')
    zellige(cr, 860, 520, 420, 28)
    for i in range(8):                                     # awning stripes
        x0 = 860 + i * 52.5
        cr.move_to(x0, 250); cr.line_to(x0 + 52.5, 250); cr.line_to(x0 + 62, 300); cr.line_to(x0 + 9, 300); cr.close_path()
        fill_stroke(cr, '#c0392b' if i % 2 == 0 else '#f4ecd8', 2.5)
    for k in range(5):                                     # goods inside the shop (pots)
        px = 965 + k * 38
        cr.arc(px, 470, 17, 0, 2 * math.pi); fill_stroke(cr, ['#b5562f', '#2e8b57', '#1f6f8b', '#e0a526', '#b5562f'][k], 2.5)

    # stall on the left: table, tagines, spice mounds
    cr.rectangle(40, 470, 330, 26); fill_stroke(cr, '#8b5a2b')
    for lx in [60, 340]:
        cr.rectangle(lx, 496, 16, 80); fill_stroke(cr, '#6e4420')
    for i, col in enumerate(['#c0392b', '#e0a526', '#d35400', '#7d5a2c']):
        cx = 95 + i * 78
        cr.move_to(cx - 32, 470); cr.curve_to(cx - 26, 420, cx + 26, 420, cx + 32, 470); fill_stroke(cr, col, 2.5)
    cr.move_to(118, 420); cr.line_to(150, 360); cr.line_to(182, 420); cr.close_path(); fill_stroke(cr, '#b5562f')   # tagine
    cr.move_to(108, 420); cr.line_to(192, 420); cr.line_to(184, 432); cr.line_to(116, 432); cr.close_path(); fill_stroke(cr, '#9b4626')
    cr.arc(150, 357, 7, 0, 2 * math.pi); fill_stroke(cr, '#9b4626', 2)

    # ground: paved street
    g = cairo.LinearGradient(0, 560, 0, H)
    g.add_color_stop_rgb(0, *hexc('#e9c995')); g.add_color_stop_rgb(1, *hexc('#d6ad72'))
    cr.rectangle(0, 560, W, H - 560); cr.set_source(g); cr.fill()
    cr.move_to(0, 560); cr.line_to(W, 560); cr.set_source_rgb(*INK); cr.set_line_width(3); cr.stroke()
    for _ in range(70):                                    # cobbles
        x, y = random.uniform(0, W), random.uniform(580, H)
        cr.save(); cr.translate(x, y); cr.scale(1, 0.45)
        cr.arc(0, 0, random.uniform(10, 22), 0, 2 * math.pi); cr.restore()
        cr.set_source_rgba(*hexc('#b98b55'), 0.55); cr.set_line_width(2); cr.stroke()
    surf.write_to_png(path)


if __name__ == '__main__':
    draw()
