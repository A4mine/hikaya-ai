"""tools/cut_sheet.py - Cut one character model sheet (our drawing) into pieces.

Usage:  python tools/cut_sheet.py "Planche Hdidan.png" assets/characters/hdidan

Cut a character model sheet into: 4 turnaround views, 6 expressions, 4 mouth shapes
(transparent PNGs) + a reference image for the image model.
Background removal = flood fill from the borders, so light clothes (cream djellaba) stay intact."""
import os
import sys

import cv2
import numpy as np
from PIL import Image


def transparent(crop_rgb, tol=22):
    """Remove only the background connected to the crop's borders."""
    img = np.ascontiguousarray(crop_rgb)
    h, w = img.shape[:2]
    mask = np.zeros((h + 2, w + 2), np.uint8)
    flags = 4 | cv2.FLOODFILL_MASK_ONLY | cv2.FLOODFILL_FIXED_RANGE | (255 << 8)
    for x, y in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)]:
        if mask[y + 1, x + 1] == 0:
            cv2.floodFill(img, mask, (x, y), 0, (tol,) * 3, (tol,) * 3, flags)
    bg = mask[1:-1, 1:-1] > 0
    alpha = np.where(bg, 0, 255).astype(np.uint8)
    # drop small stray pieces (title letters, marks): keep pieces >= 5% of the biggest one
    n, lab, st, _ = cv2.connectedComponentsWithStats(alpha)
    if n > 2:
        big = st[1:, 4].max()
        for i in range(1, n):
            if st[i, 4] < 0.05 * big:
                alpha[lab == i] = 0
    alpha = cv2.GaussianBlur(alpha, (3, 3), 0)          # soft edge
    rgba = np.dstack([img, alpha])
    ys, xs = np.where(alpha > 10)
    if len(xs):
        rgba = rgba[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return Image.fromarray(rgba)


def figures(region_rgb, bg, min_area=8000):
    """Bounding boxes of the big drawings in a region (text and small marks are ignored)."""
    d = np.abs(region_rgb.astype(int) - np.array(bg)).sum(-1) > 40
    d = cv2.dilate(d.astype(np.uint8), np.ones((9, 9), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(d)
    boxes = [tuple(stats[i][:4]) for i in range(1, n)
             if stats[i][4] >= min_area and stats[i][3] > 0.5 * region_rgb.shape[0]]   # tall drawings only
    return sorted(boxes, key=lambda b: b[0])


def main(sheet, out_dir):
    im = np.array(Image.open(sheet).convert("RGB"))
    H, W = im.shape[:2]
    bg = tuple(int(v) for v in np.median(im[5:40, W - 60:W - 5].reshape(-1, 3), 0))
    os.makedirs(out_dir, exist_ok=True)
    sy, sx = H / 941, W / 1672

    def save_boxes(y0, y1, x0, x1, names, min_area):
        region = im[int(y0 * sy):int(y1 * sy), int(x0 * sx):int(x1 * sx)]
        boxes = figures(region, bg, min_area)
        boxes = sorted(boxes, key=lambda b: (b[1] // int(150 * sy), b[0]))     # rows, then left to right
        for (x, y, w, h), name in zip(boxes, names):
            crop = region[max(0, y - 4):y + h + 4, max(0, x - 4):x + w + 4]
            transparent(crop).save(f"{out_dir}/{name}.png")
        return len(boxes)

    n_views = save_boxes(4, 452, 330, 1460, ["front", "three_quarter", "side", "back"], int(20000 * sx * sy))
    # expressions and mouths sit in a fixed grid on every sheet: cut by cells
    def save_cell(x0, x1, y0, y1, name):
        crop = im[int(y0 * sy):int(y1 * sy), int(x0 * sx):int(x1 * sx)]
        transparent(crop).save(f"{out_dir}/{name}.png")
    rows = [(498, 702), (702, 912)]
    k = 1
    for r in rows:
        for c in [(52, 322), (322, 592), (592, 862)]:
            save_cell(c[0], c[1], r[0], r[1], f"expr_{k}"); k += 1
    for r, names in zip(rows, [("mouth_closed", "mouth_slight"), ("mouth_wide", "mouth_round")]):
        for c, name in zip([(930, 1168), (1246, 1490)], names):
            save_cell(c[0], c[1], r[0], r[1], name)
    n_expr, n_mouth = 6, 4

    fr = Image.open(f"{out_dir}/front.png")
    ref = Image.new("RGB", (768, 1024), bg)
    s = min(700 / fr.width, 980 / fr.height)
    fr2 = fr.resize((int(fr.width * s), int(fr.height * s)), Image.LANCZOS)
    ref.paste(fr2, ((768 - fr2.width) // 2, 1024 - fr2.height - 20), fr2)
    ref.save(f"{out_dir}/reference.png")
    print(os.path.basename(out_dir), "views", n_views, "expressions", n_expr, "mouths", n_mouth)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
