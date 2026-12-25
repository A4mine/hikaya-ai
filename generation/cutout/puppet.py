"""
generation/cutout/puppet.py - our drawn characters as animation puppets.

Two kinds of drawings, both cut from A'MINE's model sheets:
  - moves/  : walk cycle (16 drawings, 24 fps "on twos") and 8 poses (idle, talk, point, surprise...)
              -> used in WIDE shots (the whole body moves, no lip-sync)
  - talking : the front view + ONE fixed head where only the mouth changes (clean_mouth_*.png)
              -> used in MEDIUM shots when a character speaks (lip-sync from the voice)
"""
import json
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import config

CHARS = config.ROOT / "assets" / "characters"
HEAD_CUT = 1.0          # the whole bust (head + collar), its bottom fades into the chest
BODY_CLEAR = 0.78       # the body's own drawn head is removed above this line (relative to the bust height)
PAD = 40
MOUTHS = ["mouth_closed", "mouth_slight", "mouth_wide", "mouth_round"]
POSES = ["idle", "talk", "point", "surprise", "sit", "run", "stand_up", "pick_up"]


def _rgba(path):
    return Image.open(path).convert("RGBA")


def _defringe(img):
    """Remove the light line left around a drawing that was cut from a beige sheet."""
    a = img.getchannel("A").filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.6))
    img.putalpha(a)
    return img


def scaled(img, s):
    return img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)


class Sprites:
    """Walk cycle + poses of one character, at one scale (cached)."""

    def __init__(self, char: str, scale: float):
        d = CHARS / char / "moves"
        self.walk = [scaled(_rgba(p), scale) for p in sorted(d.glob("walk_*.png"))]
        self.walk_flip = [w.transpose(Image.FLIP_LEFT_RIGHT) for w in self.walk]
        self.poses = {p: scaled(_rgba(d / f"{p}.png"), scale) for p in POSES if (d / f"{p}.png").exists()}
        self.poses_flip = {p: im.transpose(Image.FLIP_LEFT_RIGHT) for p, im in self.poses.items()}

    def pose(self, name: str, flip: bool):
        name = name if name in self.poses else "idle"
        return (self.poses_flip if flip else self.poses)[name]

    def walking(self, frame_index: int, flip: bool):
        frames = self.walk_flip if flip else self.walk
        hold = 2 * 16 // len(frames)                             # 16 drawings: 2 frames each, 8 drawings: 4 frames
        return frames[(frame_index // max(2, hold)) % len(frames)]


def _head(char, name, scale):
    h = _rgba(CHARS / char / f"clean_{name}.png")
    h = scaled(h, scale)
    h = h.crop((0, 0, h.width, int(h.height * HEAD_CUT)))
    a = np.array(h)
    fade = max(4, int(a.shape[0] * 0.22))                        # soft bottom edge into the chest
    for i in range(fade):
        a[-(i + 1), :, 3] = (a[-(i + 1), :, 3] * (i / fade) ** 1.5).astype(np.uint8)
    return Image.fromarray(a)


class TalkingPuppet:
    """Front body + fixed head; only the mouth drawing changes."""

    def __init__(self, char: str):
        al = json.loads((CHARS / "puppet_align.json").read_text())[char]
        body = _defringe(_rgba(CHARS / char / "front.png"))
        canvas = Image.new("RGBA", (body.width + 2 * PAD, body.height), (0, 0, 0, 0))
        canvas.alpha_composite(body, (PAD, 0))
        src = _rgba(CHARS / char / "clean_mouth_closed.png")
        bust_h, head_w = src.height * al["scale"], src.width * al["scale"]
        a = np.array(canvas)
        hx0 = max(0, int(al["x"] + PAD - 0.05 * head_w))
        hx1 = int(al["x"] + PAD + 1.05 * head_w)
        a[: int(al["y"] + bust_h * BODY_CLEAR), hx0:hx1, 3] = 0   # the body loses its drawn head
        zoom = 850 / a.shape[0]                                   # its size on screen, once for all
        self.body = scaled(Image.fromarray(a), zoom)
        self.pos = (round((al["x"] + PAD) * zoom), round(al["y"] * zoom))
        self.heads = {m: scaled(_head(char, m, al["scale"]), zoom) for m in MOUTHS}

    def frame(self, mouth="mouth_closed", bob=0, tilt=0.0):
        img = self.body.copy()
        h = self.heads.get(mouth, self.heads["mouth_closed"])
        if tilt:
            h = h.rotate(tilt, resample=Image.BICUBIC, center=(h.width / 2, h.height))
        img.alpha_composite(h, (self.pos[0], self.pos[1] + bob))
        return img


class FacePuppet:
    """A new character (tools/cut_generated.py): front.png + face_*.png, the same size, that hold only what changes."""
    PARTS = {"mouth_slight": "slight", "mouth_wide": "wide", "mouth_round": "round"}

    def __init__(self, char: str):
        zoom = 850 / Image.open(CHARS / char / "front.png").height
        self.body = scaled(_rgba(CHARS / char / "front.png"), zoom)
        self.face = {p: scaled(_rgba(CHARS / char / f"face_{p}.png"), zoom) for p in ("slight", "wide", "round", "blink")}

    def frame(self, mouth="mouth_closed", t=0.0, tilt=0.0):
        img = self.body.copy()
        if mouth in self.PARTS:
            img.alpha_composite(self.face[self.PARTS[mouth]])
        if t % 3.1 < 0.13:
            img.alpha_composite(self.face["blink"])
        wide = Image.new("RGBA", (img.width + 2 * PAD, img.height), (0, 0, 0, 0))
        wide.alpha_composite(img, (PAD, 0))
        return wide.rotate(tilt, resample=Image.BICUBIC, center=(wide.width / 2, wide.height)) if abs(tilt) > 0.05 else wide


@lru_cache(maxsize=None)
def face_puppet(char):
    return FacePuppet(char)


def has_face(char: str) -> bool:
    return (CHARS / char / "face_blink.png").exists()


class RigPuppet:
    """A real rig: every part is a PNG on the same 1000x1600 canvas, so parts stack with no alignment.
    rig/ : head, body, arm_left_{down,forward,point}, arm_right_{down,forward,talk},
           eyes_{open,half,closed}, mouth_{A..H,X} (Rhubarb Lip Sync names)."""
    SCALE = 0.8
    HEAD_DOWN = 32                                               # the neck of the drawing is too long: the head comes down
    COLLAR = [(462, 560), (544, 560), (544, 583), (503, 612), (462, 583)]      # inside of the collar, behind the neck
    MOUTH = {"mouth_closed": "X", "mouth_slight": "B", "mouth_wide": "D", "mouth_round": "E"}

    def __init__(self, char):
        self.size = (round(1000 * self.SCALE), round(1000 * self.SCALE))      # head to waist
        self.part = {p.stem: _rgba(p).crop((0, 0, 1000, 1000)).resize(self.size, Image.LANCZOS)
                     for p in (CHARS / char / "rig").glob("*.png")}
        big = Image.new("L", (1000, 1000), 0)                    # the collar is cut in two: its back goes behind the neck
        ImageDraw.Draw(big).polygon(self.COLLAR, fill=255)
        inside = big.resize(self.size, Image.LANCZOS)
        body, empty = self.part["body"], Image.new("RGBA", self.size, (0, 0, 0, 0))
        self.part["collar_back"] = Image.composite(body, empty, inside)
        line = Image.new("RGBA", (3000, 3000), (0, 0, 0, 0))      # the line of the collar on the neck, drawn large then reduced
        edge = [(x * 3, y * 3) for x, y in (self.COLLAR[4], self.COLLAR[3], self.COLLAR[2])]
        ImageDraw.Draw(line).line(edge, fill=(20, 14, 12, 255), width=13, joint="curve")
        self.part["body"] = Image.composite(empty, body, inside)
        self.part["body"].alpha_composite(line.resize(self.size, Image.LANCZOS))
        self.down = round(self.HEAD_DOWN * self.SCALE)
        x0, y0, x1, y1 = self.part["head"].getbbox()
        self.box = (max(0, x0 - 60), max(0, y0 - 60), min(self.size[0], x1 + 60), min(self.size[1], y1 + 60))   # room to turn

    def frame(self, mouth, volume, t, arms, tilt=0.0):
        blink = t % 3.1
        eyes = "eyes_closed" if blink < 0.10 else "eyes_half" if blink < 0.18 else "eyes_open"
        shape = self.MOUTH[mouth]
        if shape == "D" and volume < 0.7:
            shape = "C"                                          # medium loudness: half-open mouth
        head = self.part["head"].copy()
        head.alpha_composite(self.part[eyes])
        head.alpha_composite(self.part[f"mouth_{shape}"])
        if tilt:                                                 # turn around the neck
            x0, y0 = self.box[:2]
            turned = head.crop(self.box).rotate(tilt, resample=Image.BICUBIC, center=(500 * self.SCALE - x0, 590 * self.SCALE - y0))
            head = Image.new("RGBA", self.size, (0, 0, 0, 0))
            head.paste(turned, (x0, y0))
        img = self.part["collar_back"].copy()
        img.alpha_composite(head, (0, self.down))
        img.alpha_composite(self.part["body"])                   # the front of the collar is in front of the neck
        for arm in arms:
            img.alpha_composite(self.part[arm])
        return img


@lru_cache(maxsize=None)
def rig_puppet(char):
    return RigPuppet(char)


def has_rig(char: str) -> bool:
    return (CHARS / char / "rig" / "body.png").exists()


@lru_cache(maxsize=None)
def talking_puppet(char):
    return TalkingPuppet(char)


def has_drawings(char: str) -> bool:
    return (CHARS / char / "moves" / "idle.png").exists()


def can_talk(char: str) -> bool:
    if has_rig(char) or has_face(char):
        return True
    return (CHARS / char / "clean_mouth_closed.png").exists() and \
        char in json.loads((CHARS / "puppet_align.json").read_text())
