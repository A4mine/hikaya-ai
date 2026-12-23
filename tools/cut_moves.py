"""cut_moves.py - cuts a transparent MOVEMENT model sheet into one PNG per drawing:
walk_01..16 (2 rows of walk cycle) + the 8 actions (third row). Labels and lines are skipped."""
import os, sys
import cv2
import numpy as np
from PIL import Image

ACTIONS = ['idle', 'run', 'sit', 'stand_up', 'point', 'talk', 'surprise', 'pick_up']


def drawings(alpha, y0, y1):
    band = (alpha[y0:y1] > 40).astype(np.uint8)
    band = cv2.morphologyEx(band, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(band)
    boxes = [(st[i], i) for i in range(1, n) if st[i][3] > 0.5 * (y1 - y0) and st[i][2] < 0.3 * alpha.shape[1]]
    return sorted(boxes, key=lambda b: b[0][0]), lab


def main(sheet, out):
    rgba = np.array(Image.open(sheet).convert('RGBA'))
    H = rgba.shape[0]
    os.makedirs(out, exist_ok=True)
    # find the 3 rows of drawings: horizontal bands where many columns are opaque
    rows = [(int(H * 0.06), int(H * 0.345)), (int(H * 0.37), int(H * 0.66)), (int(H * 0.69), int(H * 0.975))]
    pieces = []
    for r, (y0, y1) in enumerate(rows):
        boxes, lab = drawings(rgba[..., 3], y0, y1)
        row = []
        for (x, y, w, h, a), i in boxes:
            keep = (lab[y:y + h, x:x + w] == i)
            keep = cv2.dilate(keep.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
            crop = rgba[y0 + y:y0 + y + h, x:x + w].copy()
            crop[..., 3][~keep] = 0
            m = (crop[..., 3] > 40).astype(np.uint8)              # drop letters glued to the drawing
            k, lb, st2, _ = cv2.connectedComponentsWithStats(m)
            if k > 2:
                big = st2[1:, 4].max()
                for j in range(1, k):
                    if st2[j, 4] < 0.04 * big:
                        crop[..., 3][lb == j] = 0
            row.append(Image.fromarray(crop))
        pieces.append(row)
    walk = pieces[0] + pieces[1]
    for k, f in enumerate(walk, 1):
        f.save(f'{out}/walk_{k:02d}.png')
    for name, f in zip(ACTIONS, pieces[2]):
        f.save(f'{out}/{name}.png')
    print(os.path.basename(out), 'walk', [len(pieces[0]), len(pieces[1])], 'actions', len(pieces[2]))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
