"""
generation/animation.py - Turns a still image into a moving shot.
Plan A (always free, no GPU): Ken Burns effect = smooth zoom / pan with easing.
Plan B: if you put a real AI video in outputs/<project>/videos/scene_XX.mp4 (made on Colab),
it is used instead of the image automatically.
"""
import numpy as np
from PIL import Image
from moviepy import VideoClip, VideoFileClip, vfx

import config


def ken_burns_clip(image_path, duration: float, camera: str = "zoom in"):
    W, H = config.WIDTH, config.HEIGHT
    base = Image.open(image_path).convert("RGB").resize((int(W * 1.25), int(H * 1.25)), Image.LANCZOS)
    BW, BH = base.size

    def frame(t):
        p = min(max(t / duration, 0), 1) if duration else 0
        p = p * p * (3 - 2 * p)                          # ease-in-out
        if camera == "zoom out":
            scale, cx = 0.78 + 0.22 * p, 0.5
        elif camera == "pan left":
            scale, cx = 0.85, 0.58 - 0.16 * p
        elif camera == "pan right":
            scale, cx = 0.85, 0.42 + 0.16 * p
        else:                                             # zoom in (default)
            scale, cx = 1.0 - 0.22 * p, 0.5
        cw, ch = BW * scale, BH * scale
        x0 = min(max(cx * BW - cw / 2, 0), BW - cw)
        y0 = (BH - ch) / 2
        crop = base.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch)))
        return np.array(crop.resize((W, H), Image.BILINEAR))

    return VideoClip(frame, duration=duration)


def video_scene_clip(video_path, duration: float):
    """Plan B: use a real AI-generated video clip, looped or cut to the right length."""
    clip = VideoFileClip(str(video_path)).without_audio().resized((config.WIDTH, config.HEIGHT))
    if clip.duration < duration:
        return clip.with_effects([vfx.Loop(duration=duration)])
    return clip.subclipped(0, duration)
