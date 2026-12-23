"""decors2.py - the house (Lalla Zineb) and the shop (Si Bouchaib), same flat style as decor_souk."""
import math, random
import cairocffi as cairo
from decor import W, H, INK, hexc, fill_stroke, arch, zellige


def house(path='decor_house.png'):
    random.seed(7)
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); cr = cairo.Context(s)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.rectangle(0, 0, W, H); cr.set_source_rgb(*hexc('#e9cfa3')); cr.fill()            # wall
    zellige(cr, 0, 430, W, 46)                                                         # zellige band
    cr.rectangle(0, 476, W, 90); cr.set_source_rgb(*hexc('#f3e2c2')); cr.fill()
    arch(cr, 120, 380, 170, 250); fill_stroke(cr, '#8ecae6')                           # window with sky
    for k in range(1, 4):
        cr.move_to(120 + k * 42.5, 380); cr.line_to(120 + k * 42.5, 160); cr.set_source_rgb(*INK); cr.set_line_width(3); cr.stroke()
    arch(cr, 980, 566, 200, 330); fill_stroke(cr, '#7a4a2b')                           # wooden door
    for k in range(4):
        for j in range(5):
            cr.arc(1005 + k * 50, 300 + j * 50, 4, 0, 2 * math.pi); cr.set_source_rgb(*hexc('#e0a526')); cr.fill()
    cr.move_to(560, 60); cr.line_to(560, 120); cr.set_source_rgb(*INK); cr.set_line_width(3); cr.stroke()   # lantern
    cr.move_to(535, 128); cr.line_to(585, 128); cr.line_to(575, 200); cr.line_to(545, 200); cr.close_path(); fill_stroke(cr, '#e0a526')
    cr.rectangle(550, 145, 20, 38); fill_stroke(cr, '#fff1b8', 2)
    g = cairo.LinearGradient(0, 566, 0, H); g.add_color_stop_rgb(0, *hexc('#c98656')); g.add_color_stop_rgb(1, *hexc('#a86a3d'))
    cr.rectangle(0, 566, W, H - 566); cr.set_source(g); cr.fill()                       # floor
    cr.move_to(0, 566); cr.line_to(W, 566); cr.set_source_rgb(*INK); cr.set_line_width(3); cr.stroke()
    cr.save(); cr.translate(640, 650); cr.scale(1, 0.32); cr.arc(0, 0, 300, 0, 2 * math.pi); cr.restore()  # rug
    fill_stroke(cr, '#b03a2e')
    cr.save(); cr.translate(640, 650); cr.scale(1, 0.32); cr.arc(0, 0, 240, 0, 2 * math.pi); cr.restore()
    cr.set_source_rgb(*hexc('#e0a526')); cr.set_line_width(4); cr.stroke()
    cr.rectangle(330, 520, 110, 46); fill_stroke(cr, '#8b5a2b')                         # low table + bread basket
    cr.save(); cr.translate(385, 510); cr.scale(1, 0.45); cr.arc(0, 0, 48, math.pi, 2 * math.pi); cr.restore(); fill_stroke(cr, '#d9a35b')
    for k in range(3):
        cr.arc(362 + k * 23, 492, 13, 0, 2 * math.pi); fill_stroke(cr, '#c8812f', 2)
    cr.rectangle(0, 470, 260, 96); fill_stroke(cr, '#2e8b57')                           # sedari (bench)
    cr.rectangle(0, 470, 260, 18); fill_stroke(cr, '#e0a526', 2)
    s.write_to_png(path)


def shop(path='decor_shop.png'):
    random.seed(9)
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); cr = cairo.Context(s)
    cr.rectangle(0, 0, W, H); cr.set_source_rgb(*hexc('#d4955a')); cr.fill()
    for row in range(3):                                                                # shelves with goods
        y = 140 + row * 120
        cr.rectangle(60, y, W - 120, 14); fill_stroke(cr, '#6e4420')
        x = 80
        while x < W - 140:
            kind = random.choice(['pot', 'jar', 'box'])
            col = random.choice(['#b5562f', '#2e8b57', '#1f6f8b', '#e0a526', '#c0392b', '#f4ecd8'])
            if kind == 'pot':
                cr.arc(x + 22, y - 24, 22, 0, 2 * math.pi); fill_stroke(cr, col, 2.5); x += 56
            elif kind == 'jar':
                cr.rectangle(x, y - 56, 34, 56); fill_stroke(cr, col, 2.5); x += 46
            else:
                cr.rectangle(x, y - 40, 52, 40); fill_stroke(cr, col, 2.5); x += 64
    zellige(cr, 0, 500, W, 40)
    g = cairo.LinearGradient(0, 566, 0, H); g.add_color_stop_rgb(0, *hexc('#8b5a2b')); g.add_color_stop_rgb(1, *hexc('#6e4420'))
    cr.rectangle(0, 540, W, H - 540); cr.set_source(g); cr.fill()
    cr.move_to(0, 540); cr.line_to(W, 540); cr.set_source_rgb(*INK); cr.set_line_width(3); cr.stroke()
    cr.rectangle(880, 470, 360, 120); fill_stroke(cr, '#8b5a2b')                        # counter
    cr.rectangle(870, 455, 380, 22); fill_stroke(cr, '#6e4420')
    cr.arc(1060, 430, 26, 0, 2 * math.pi); fill_stroke(cr, '#e0a526')                  # coins / scale
    for lx in [300, 760]:                                                               # lanterns
        cr.move_to(lx, 0); cr.line_to(lx, 40); cr.set_source_rgb(*INK); cr.set_line_width(3); cr.stroke()
        cr.move_to(lx - 20, 48); cr.line_to(lx + 20, 48); cr.line_to(lx + 13, 100); cr.line_to(lx - 13, 100); cr.close_path(); fill_stroke(cr, '#e0a526')
    s.write_to_png(path)


if __name__ == '__main__':
    house(); shop()
