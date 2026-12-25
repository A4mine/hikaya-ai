"""tools/cut_generated.py - cuts the pictures of a new character (made with Google Flow, magenta background) into
the parts that our animation needs. Every step below is our own code: keying, cutting, sizes, face parts.

    python tools/cut_generated.py FOLDER ghoula

FOLDER holds ghoula.jpg (front view), ghoula_slight / _wide / _round / _blink.jpg (the same picture, one thing changed),
ghoula_walk.jpg (8 steps, 4 x 2) and ghoula_act.jpg (8 poses, 4 x 2).
-> assets/characters/ghoula/ : front.png, face_*.png (only the changed part), moves/*.png
"""
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ACTIONS = ["idle", "run", "sit", "stand_up", "point", "talk", "surprise", "pick_up"]
FRONT_H, MOVE_H = 1000, 430                      # height in pixels of the front view, and of the standing pose


def key(path):
    """Removes the magenta: transparency from how magenta a pixel is, and the pink light is taken out of the edges."""
    a = np.asarray(Image.open(path).convert("RGB")).astype(np.float32)
    bg = np.median(np.concatenate([a[:12].reshape(-1, 3), a[-12:].reshape(-1, 3)]), axis=0)
    k = np.minimum(a[..., 0], a[..., 2]) - a[..., 1]
    full = max(60.0, min(bg[0], bg[2]) - bg[1])
    alpha = np.clip(1.06 - 1.12 * np.clip((k - 14) / (full - 30), 0, 1), 0, 1)
    rgb = np.where(alpha[..., None] > 0.02, (a - (1 - alpha[..., None]) * bg) / np.maximum(alpha[..., None], 0.02), 0)
    limit = np.maximum(rgb[..., 1:2], 0) + 60    # what is left of the pink on the thin lines
    edge = alpha < 0.98
    for c in (0, 2):
        rgb[..., c] = np.where(edge, np.minimum(rgb[..., c], limit[..., 0]), rgb[..., c])
    return np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8)


def box(alpha, pad=2):
    ys, xs = np.where(alpha > 30)
    return max(0, xs.min() - pad), max(0, ys.min() - pad), xs.max() + pad + 1, ys.max() + pad + 1


def cells(rgba):
    """The 8 drawings of a 4 x 2 sheet, each piece given to the cell where its middle is."""
    H, W = rgba.shape[:2]
    solid = cv2.morphologyEx((rgba[..., 3] > 60).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lab, st, mid = cv2.connectedComponentsWithStats(solid)
    biggest, groups = max(st[1:, 4]), {}
    for i in range(1, n):
        if st[i, 4] > 0.004 * biggest:
            groups.setdefault((min(1, int(mid[i][1] / H * 2)), min(3, int(mid[i][0] / W * 4))), []).append(i)
    if len(groups) != 8:
        raise SystemExit(f"{len(groups)} drawings found, not 8")
    out = []
    for cell in sorted(groups):
        keep = cv2.dilate(np.isin(lab, groups[cell]).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        part = rgba.copy()
        part[..., 3] = np.where(keep, part[..., 3], 0)
        x0, y0, x1, y1 = box(part[..., 3])
        out.append(Image.fromarray(part[y0:y1, x0:x1]))
    return out


def small(im, k):
    return im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)


def main(folder, name):
    src, out = Path(folder), Path(__file__).resolve().parents[1] / "assets" / "characters" / name
    (out / "moves").mkdir(parents=True, exist_ok=True)
    front = key(src / f"{name}.jpg")
    x0, y0, x1, y1 = box(front[..., 3])
    k = FRONT_H / (y1 - y0)
    small(Image.fromarray(front[y0:y1, x0:x1]), k).save(out / "front.png")

    base = cv2.cvtColor(cv2.imread(str(src / f"{name}.jpg")), cv2.COLOR_BGR2RGB)
    gray = cv2.cvtColor(base, cv2.COLOR_RGB2GRAY)
    top = slice(y0, y0 + int((y1 - y0) * 0.45))                      # the head is in this part
    for part in ("slight", "wide", "round", "blink"):
        path = src / f"{name}_{part}.jpg"
        new = cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2RGB)
        if new.shape != base.shape:                                 # another size of picture: same height, same middle
            bx0, by0, bx1, by1 = box(key(path)[..., 3])
            z = (y1 - y0) / (by1 - by0)
            place = np.float32([[z, 0, (x0 + x1) / 2 - z * (bx0 + bx1) / 2], [0, z, y0 - z * by0]])
            new = cv2.warpAffine(new, place, (base.shape[1], base.shape[0]), borderValue=(255, 0, 255))
        move = np.eye(2, 3, dtype=np.float32)                       # the new picture is laid exactly on the first one
        s = 0.25
        a, b = (cv2.resize(cv2.cvtColor(p, cv2.COLOR_RGB2GRAY)[top], None, fx=s, fy=s) for p in (base, new))
        _, move = cv2.findTransformECC(a, b, move, cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 80, 1e-6))
        full = move.copy(); full[:, 2] /= s
        full[:, 2] += full[:, :2] @ np.array([0, -top.start]) + np.array([0, top.start])
        new = cv2.warpAffine(new, full, (base.shape[1], base.shape[0]), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
        diff = np.abs(new.astype(int) - base).max(-1).astype(np.uint8)
        diff[front[..., 3] < 250] = 0
        diff[: y0] = 0; diff[top.stop:] = 0
        blink = part == "blink"
        raw = (cv2.GaussianBlur(diff, (9, 9), 0) > 34).astype(np.uint8)
        thick = cv2.morphologyEx(raw, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
        around = np.ones((45, 45) if blink else (9, 9), np.uint8)         # the line of the chin is close to an open mouth
        spot = cv2.dilate(thick if blink else cv2.morphologyEx(raw, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)), around)
        n, lab, st, mid = cv2.connectedComponentsWithStats(spot)
        # the eyes are the two biggest changes; the mouth is the thickest one, with the ends of the old smile next to it
        weight = st[:, 4] if blink else np.bincount(lab[cv2.erode(thick, np.ones((7, 7), np.uint8)) > 0], minlength=n)
        order = sorted(range(1, n), key=lambda i: -weight[i])[: 2 if blink else 1]
        keep = [i for i in order if weight[i] > 0.35 * weight[order[0]]]
        if not blink:
            tall, (mx, my, mw, mh) = y1 - y0, st[order[0], :4]
            keep += [i for i in range(1, n) if abs(mid[i][0] - mx - mw / 2) < 0.09 * tall and mid[i][1] > my - 0.012 * tall
                     and st[i, 1] + st[i, 3] < my + mh + 0.004 * tall]
        mask = np.isin(lab, keep).astype(np.uint8)
        if not blink:
            mask = cv2.dilate(mask, np.ones((11, 11), np.uint8))
        hull = np.zeros_like(mask)
        for c in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            cv2.fillPoly(hull, [cv2.convexHull(c)], 255)
        soft = cv2.GaussianBlur(cv2.erode(hull, np.ones((9, 9) if blink else (5, 5), np.uint8)), (21, 21) if blink else (9, 9), 0)
        soft = np.minimum(soft, front[..., 3])
        small(Image.fromarray(np.dstack([new, soft])[y0:y1, x0:x1]), k).save(out / f"face_{part}.png")
        bx = box(hull)
        if bx[2] - bx[0] > 0.6 * (x1 - x0) or bx[3] - bx[1] > 0.25 * (y1 - y0):
            raise SystemExit(f"{path.name}: more than the {'eyes' if part == 'blink' else 'mouth'} changed, make this picture again")
        print(f"{name} {part}: moved {full[0, 2]:.1f},{full[1, 2]:.1f} px, changed zone {[int(v) for v in bx]}")

    act = cells(key(src / f"{name}_act.jpg"))
    k = MOVE_H / act[0].height
    for action, im in zip(ACTIONS, act):
        small(im, k).save(out / "moves" / f"{action}.png")
    walk = cells(key(src / f"{name}_walk.jpg"))
    k = MOVE_H * 0.985 / np.median([w.height for w in walk])
    for i, im in enumerate(walk, 1):
        small(im, k).save(out / "moves" / f"walk_{i:02d}.png")
    print(name, "ready:", len(walk), "steps,", len(act), "poses")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
