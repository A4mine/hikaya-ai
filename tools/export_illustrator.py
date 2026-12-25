"""tools/export_illustrator.py - files to open and change in Illustrator (or Inkscape, Figma):

    python tools/export_illustrator.py      -> Characters/Illustrator/<character>.svg, one named layer per part

The drawings are pictures (PNG) inside named layers: Illustrator can move, hide or replace each part, and
Object > Image Trace makes vectors of them. The decors are real vectors: tools/make_decors.py --svg.
"""
import base64
import io
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CHARS, OUT = ROOT / "assets" / "characters", ROOT / "Characters" / "Illustrator"
SHOWN = {"body", "arm_left_down", "arm_right_down", "head", "eyes_open", "mouth_X", "front"}     # the other parts are hidden layers
RIG = ["head", "eyes_", "mouth_", "body", "arm_"]                                                # from back to front
HEAD_DOWN = 32                                                                                    # like RigPuppet: a shorter neck


def layer(name, inside, shown=True):
    hidden = "" if shown else ' style="display:none"'
    return f'<g id="{name}" inkscape:groupmode="layer" inkscape:label="{name}"{hidden}>{inside}</g>'


def picture(path, x=0, y=0):
    """The picture without its empty border, put back at its place."""
    im = Image.open(path).convert("RGBA")
    box = im.getbbox()
    out = io.BytesIO()
    im.crop(box).save(out, "PNG")
    code = base64.b64encode(out.getvalue()).decode()
    return f'<image x="{x + box[0]}" y="{y + box[1]}" width="{box[2] - box[0]}" height="{box[3] - box[1]}" xlink:href="data:image/png;base64,{code}"/>', im.size


def export(name):
    folder, layers = CHARS / name, []
    rig = folder / "rig"
    files = sorted(rig.glob("*.png"), key=lambda p: next(i for i, k in enumerate(RIG) if p.stem.startswith(k))) if rig.exists() \
        else [folder / "front.png", *sorted(folder.glob("face_*.png"))]
    width = height = 0
    for path in files:
        code, size = picture(path, 0, HEAD_DOWN if rig.exists() and path.stem.startswith(("head", "eyes_", "mouth_")) else 0)
        width, height = max(width, size[0]), max(height, size[1])
        layers.append(layer(path.stem, code, path.stem in SHOWN))
    moves = sorted((folder / "moves").glob("*.png"))
    x, y, row = width + 60, 0, 0
    for i, path in enumerate(moves):                                     # the poses and the walk, on the right
        code, size = picture(path, x, y)
        layers.append(layer(path.stem, code))
        x, row = x + size[0] + 40, max(row, size[1])
        if i % 8 == 7:
            right = x if i == 7 else max(right, x)
            x, y, row = width + 60, y + row + 40, 0
    W, H = max(right, x), max(height, y + row)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
        + "\n".join(layers) + "</svg>", encoding="utf-8")
    print(f"{name}: {len(layers)} layers, {W} x {H}")


if __name__ == "__main__":
    for name, design in json.loads((CHARS / "designs.json").read_text(encoding="utf-8")).items():
        if isinstance(design, dict):
            export(name)
