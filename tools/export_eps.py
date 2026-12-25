"""
tools/export_eps.py - the characters and the decors as EPS files (Illustrator, Affinity, CorelDRAW).

    python tools/export_eps.py [output folder]     -> Personnages/<name>.eps and Decors/<name>.eps

EPS knows neither transparency nor hidden layers. So:
- decors: real vector shapes, read from decors_svg/. Under a transparent shadow or light, the shapes are drawn
  again with the mixed colours, cut to the shadow (this is also how Illustrator flattens transparency).
- characters: the drawings are images, each one cut by a vector outline. All the parts are side by side.
"""
import base64
import re
import sys
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CHARS = ROOT / "assets" / "characters"
RINGS = 12                                                                # steps of a round light


def header(name, w, h):
    return (f"%!PS-Adobe-3.0 EPSF-3.0\n%%Creator: Hikaya AI, tools/export_eps.py\n%%Title: {name}\n%%BoundingBox: 0 0 {w} {h}\n"
            f"%%HiResBoundingBox: 0 0 {w} {h}\n%%LanguageLevel: 3\n%%Pages: 1\n%%EndComments\n%%Page: 1 1\n"
            f"gsave\n1 -1 scale 0 -{h} translate\n/m {{moveto}} bind def /l {{lineto}} bind def /z {{closepath}} bind def\n")


FOOTER = "grestore\nshowpage\n%%Trailer\n%%EOF\n"


# ---------- decors ----------
def rgb(code):
    code = code.lstrip("#")
    code = "".join(c * 2 for c in code) if len(code) == 3 else code
    return tuple(int(code[i:i + 2], 16) / 255 for i in (0, 2, 4))


def outline(points):
    return " ".join(f"{x:g} {y:g} {'l' if i else 'm'}" for i, (x, y) in enumerate(points))


def oval(cx, cy, rx, ry):
    return f"matrix currentmatrix {cx:g} {cy:g} translate {rx:g} {ry:g} scale 1 0 m 0 0 1 0 360 arc z setmatrix"


def box_of(points, margin=0.0):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin


def common(a, b):
    c = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return c if c[0] < c[2] and c[1] < c[3] else None


def read_decor(path):
    """-> width, height, shapes [{path, box, fill, stroke, width, opacity, light, clips}] in the order of the drawing."""
    root = ET.parse(path).getroot()
    tag = lambda e: e.tag.split("}")[-1]                                                    # noqa: E731
    points_of = lambda e: [tuple(map(float, p.split(","))) for p in e.get("points").split()]    # noqa: E731
    gradients, clips, shapes = {}, {}, []
    for e in root.iter():
        if tag(e).endswith("Gradient"):
            stops = [(float(s.get("offset")), rgb(s.get("stop-color")), float(s.get("stop-opacity", 1))) for s in e]
            line = tuple(float(e.get(k, 0)) for k in ("x1", "y1", "x2", "y2")) if tag(e) == "linearGradient" else None
            gradients[e.get("id")] = (line, stops)
        elif tag(e) == "clipPath":
            points = points_of(e[0])
            clips[e.get("id")] = (outline(points) + " z", box_of(points))

    def walk(parent, inside):
        for e in parent:
            kind, get = tag(e), lambda k, d=0: float(e.get(k, d))                           # noqa: B023
            if kind == "g":
                assert set(e.attrib) <= {"clip-path"}, e.attrib
                walk(e, inside + [clips[e.get("clip-path")[5:-1]]])
                continue
            if kind in ("defs", "title", "desc"):
                continue
            stroke, width = e.get("stroke"), get("stroke-width", 1)
            if kind in ("polygon", "polyline"):
                points = points_of(e)
                ps, box = outline(points) + (" z" if kind == "polygon" else ""), box_of(points, width if stroke else 0)
            elif kind == "rect":
                x, y, w, h = get("x"), get("y"), get("width"), get("height")
                points = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
                ps, box = outline(points) + " z", box_of(points)
            elif kind in ("circle", "ellipse"):
                cx, cy = get("cx"), get("cy")
                rx, ry = (get("r"), get("r")) if kind == "circle" else (get("rx"), get("ry"))
                ps, box = oval(cx, cy, rx, ry), (cx - rx, cy - ry, cx + rx, cy + ry)
            else:
                raise ValueError(f"{path.name}: <{kind}> is not known")
            fill, light = e.get("fill", "#000000"), None
            if fill.startswith("url("):
                line, stops = gradients[fill[5:-1]]
                if line is None:
                    light = (cx, cy, rx, stops)
                fill = (line, [(o, c) for o, c, _ in stops])
            else:
                fill = None if fill == "none" else (None, [(0, rgb(fill))])
            shapes.append({"path": ps, "box": box, "fill": fill, "stroke": rgb(stroke) if stroke and stroke != "none" else None,
                           "width": width, "opacity": get("opacity", 1), "light": light, "clips": list(inside)})

    walk(root, [])
    return int(float(root.get("width"))), int(float(root.get("height"))), shapes


def tinted(shape, color, amount, clip, box):
    """The same shape, seen under a transparent colour, only inside `clip`."""
    mix = lambda c: tuple(a + (b - a) * amount for a, b in zip(c, color))                   # noqa: E731
    return {**shape, "box": box, "clips": shape["clips"] + [clip],
            "fill": shape["fill"] and (shape["fill"][0], [(o, mix(c)) for o, c in shape["fill"][1]]),
            "stroke": shape["stroke"] and mix(shape["stroke"])}


def flatten(shapes, page):
    done = []
    for s in shapes:
        for _, box in s["clips"]:
            s["box"] = s["box"] and common(s["box"], box)
        s["box"] = s["box"] and common(s["box"], page)
        if not s["box"]:
            continue
        if s["light"]:
            cx, cy, r, stops = s["light"]
            layers = []
            for k in range(RINGS):                                        # from the largest ring to the centre
                size, middle = r * (1 - k / RINGS), 1 - (k + .5) / RINGS
                amount = float(np.interp(middle, [o for o, _, _ in stops], [a for _, _, a in stops]))
                layers.append((stops[0][1], amount, (oval(cx, cy, size, size), (cx - size, cy - size, cx + size, cy + size))))
        elif s["opacity"] < 1:
            layers = [(s["fill"][1][0][1], s["opacity"], (s["path"], s["box"]))]
        else:
            done.append(s)
            continue
        under = list(done)
        for color, amount, clip in layers:
            for old in under:
                box = common(old["box"], clip[1])
                if box:
                    new = tinted(old, color, amount, clip, box)
                    new["clips"] = new["clips"] + s["clips"]
                    done.append(new)
    return done


def paint(s):
    out = [f"gsave {' '.join(f'newpath {p} clip' for p, _ in s['clips'])}" if s["clips"] else "gsave"]
    number = lambda c: " ".join(f"{v:.4f}".rstrip("0").rstrip(".") for v in c)             # noqa: E731
    if s["fill"]:
        line, stops = s["fill"]
        if line is None or len({c for _, c in stops}) == 1:
            out.append(f"{number(stops[0][1])} setrgbcolor newpath {s['path']} fill")
        else:
            parts = [f"<</FunctionType 2 /Domain [0 1] /C0 [{number(a[1])}] /C1 [{number(b[1])}] /N 1>>" for a, b in zip(stops, stops[1:])]
            function = parts[0] if len(parts) == 1 else (
                f"<</FunctionType 3 /Domain [0 1] /Functions [{' '.join(parts)}] /Bounds [{number([o for o, _ in stops[1:-1]])}] "
                f"/Encode [{'0 1 ' * len(parts)}]>>")
            out.append(f"gsave newpath {s['path']} clip <</ShadingType 2 /ColorSpace /DeviceRGB /Coords [{number(line)}] "
                       f"/Extend [true true] /Function {function}>> shfill grestore")
    if s["stroke"]:
        out.append(f"{number(s['stroke'])} setrgbcolor {s['width']:g} setlinewidth 1 setlinejoin newpath {s['path']} stroke")
    return "\n".join(out + ["grestore"])


def export_decor(path, folder):
    w, h, shapes = read_decor(path)
    flat = flatten(shapes, (0, 0, w, h))
    page = f"newpath 0 0 m {w} 0 l {w} {h} l 0 {h} l z clip\n"
    (folder / f"{path.stem}.eps").write_text(header(path.stem, w, h) + page + "\n".join(map(paint, flat)) + "\n" + FOOTER, encoding="ascii")
    print(f"{path.stem}: {len(shapes)} shapes, {len(flat)} after the transparency")


# ---------- characters ----------
def picture(path, x, y):
    """One drawing at (x, y): its vector outline, then the image inside."""
    im = Image.open(path).convert("RGBA")
    im = im.crop(im.getchannel("A").point(lambda v: 255 * (v > 20)).getbbox())
    w, h = im.size
    data = np.array(im)
    alpha = cv2.resize(cv2.copyMakeBorder(data[..., 3], 1, 1, 1, 1, cv2.BORDER_CONSTANT), None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    found, _ = cv2.findContours((alpha > 140).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    lines = [cv2.approxPolyDP(c, 0.8, True)[:, 0] for c in found if cv2.contourArea(c) > 60]
    cut = "\n".join(outline([((px + .5) / 4 - 1, (py + .5) / 4 - 1) for px, py in c]) + " z" for c in lines)
    solid = data[..., 3] > 200                                            # the edge takes the colour of the drawing next to it
    colour = cv2.inpaint(data[..., :3], ((data[..., 3] > 0) & ~solid).astype(np.uint8), 2, cv2.INPAINT_TELEA) if (~solid).any() else data[..., :3]
    code = base64.a85encode(zlib.compress(colour.tobytes(), 9), wrapcol=120).decode()
    code = re.sub(r"(?m)^%", " %", code)                                  # a line must not look like a comment
    return (f"% {path.stem}\ngsave {x} {y} translate\nnewpath\n{cut}\neoclip\n{w} {h} scale /DeviceRGB setcolorspace\n"
            f"<</ImageType 1 /Width {w} /Height {h} /BitsPerComponent 8 /Decode [0 1 0 1 0 1] /ImageMatrix [{w} 0 0 {h} 0 0]\n"
            f"/DataSource currentfile /ASCII85Decode filter /FlateDecode filter>> image\n{code}~>\ngrestore\n"), w, h


def export_character(name, folder):
    gap, parts = 40, []
    code, right, bottom = picture(CHARS / name / "front.png", 0, 0)
    parts.append(code)
    faces, moves = sorted((CHARS / name).glob("face_*.png")), sorted((CHARS / name / "moves").glob("*.png"))
    left, y, width = right + gap, 0, 0
    for row in (moves[:8], moves[8:], faces):
        x, tall = left, 0
        for path in row:
            code, w, h = picture(path, x, y)
            parts.append(code)
            x, tall = x + w + gap, max(tall, h)
        y, width = y + tall + gap, max(width, x - gap)
    W, H = int(width), int(max(bottom, y - gap))
    (folder / f"{name}.eps").write_text(header(name, W, H) + "".join(parts) + FOOTER, encoding="ascii")
    print(f"{name}: {len(parts)} parts, {W} x {H}")


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "Characters" / "Illustrator" / "EPS"
    for sub in ("Personnages", "Decors"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    for svg in sorted((ROOT / "decors_svg").glob("*.svg")):
        export_decor(svg, out / "Decors")
    for front in sorted(CHARS.glob("*/front.png")):
        export_character(front.parent.name, out / "Personnages")
