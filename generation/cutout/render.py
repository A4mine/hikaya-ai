"""
generation/cutout/render.py - turns the director's timeline into the film (cut-out animation).

Every frame = decor + characters (walk cycle / poses, or the talking puppet in medium shots)
+ Darija subtitle. Mouths follow the voice (loudness + brightness of the sound -> 4 mouth shapes).
Frames go straight to FFmpeg; the voices are mixed at their exact times. No GPU needed.
"""
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import config
from generation.cutout import director
from render.subtitles import ffmpeg_binary
from generation.cutout.ambience import Ambience
from generation.cutout.puppet import (Sprites, can_talk, face_puppet, has_drawings, has_face, has_rig, rig_puppet,
                                      talking_puppet)

W, H, FPS, SR = 1280, 720, 24, 44100
GROUND = 655
TARGET_H = {"child": 300, "adult": 410}          # standing height on screen, by age
DECORS = config.ROOT / "assets" / "decors"
FONT_PATH = config.ROOT / "assets" / "fonts" / "DejaVuSans-Bold.ttf"      # free font, always there


def arabic_font(weight: str) -> Path:
    """Graphik Arabic if this computer has it (it is a commercial font: we do not ship it), else DejaVu."""
    for folder in (config.ROOT / "assets" / "fonts", Path("C:/Windows/Fonts")):
        if (folder / f"graphik-arabic-{weight}.otf").exists():
            return folder / f"graphik-arabic-{weight}.otf"
    return FONT_PATH


# ------------------------------------------------------------------ audio

def load_audio(path, sr=SR):
    raw = subprocess.run([ffmpeg_binary(), "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def trim_silence(audio, sr=SR, level=0.01, keep=0.06):
    """edge-tts leaves about one second of silence around each line: cut it, the film gets shorter."""
    loud = np.flatnonzero(np.abs(audio) > level)
    if not len(loud):
        return audio
    pad = int(keep * sr)
    return audio[max(0, loud[0] - pad): loud[-1] + pad]


def mouth_track(audio, sr=SR):
    """One mouth shape per video frame from the voice."""
    hop = sr // FPS
    n = max(1, len(audio) // hop)
    rms, cent = np.zeros(n), np.zeros(n)
    freqs = np.fft.rfftfreq(hop * 2, 1 / sr)
    win = np.hanning(hop * 2)
    for i in range(n):
        seg = audio[i * hop: i * hop + hop * 2]
        if len(seg) < hop * 2:
            seg = np.pad(seg, (0, hop * 2 - len(seg)))
        rms[i] = np.sqrt(np.mean(seg ** 2))
        spec = np.abs(np.fft.rfft(seg * win))
        cent[i] = (spec * freqs).sum() / (spec.sum() + 1e-9)
    v = np.convolve(rms / (np.percentile(rms, 95) + 1e-9), [0.25, 0.5, 0.25], "same")
    loud = cent[v > 0.4]
    ref = np.median(loud) if len(loud) else 1
    shapes = ["mouth_closed" if x < 0.15 else "mouth_slight" if x < 0.42 else
              ("mouth_round" if c < 0.8 * ref else "mouth_wide") for x, c in zip(v, cent)]
    for i in range(1, n - 1):                                    # no single-frame flicker
        if shapes[i] != shapes[i - 1] and shapes[i] != shapes[i + 1]:
            shapes[i] = shapes[i - 1]
    return shapes, v


# ------------------------------------------------------------------ text

class Subtitles:
    """Arabic text drawn right-to-left and joined (RAQM if Pillow has it, else reshaper + bidi)."""

    def __init__(self, size=32):
        from PIL import features
        self.raqm = bool(features.check("raqm") and features.check("fribidi"))
        layout = ImageFont.Layout.RAQM if self.raqm else ImageFont.Layout.BASIC
        self.fonts = {s: ImageFont.truetype(str(arabic_font(w)), s, layout_engine=layout)
                      for s, w in ((size, "semibold"), (34, "semibold"), (64, "bold"))}
        self.backup = {s: ImageFont.truetype(str(FONT_PATH), s, layout_engine=layout) for s in self.fonts}
        self.size = size
        self.cache = {}

    def _shape(self, text):
        if self.raqm:
            return text, {"direction": "rtl"}
        import arabic_reshaper
        from bidi.algorithm import get_display
        reshaper = arabic_reshaper.ArabicReshaper({"use_unshaped_instead_of_isolated": True})   # Graphik needs it
        return get_display(reshaper.reshape(text)), {}

    def _font(self, text, size):
        """Our font, or the backup if it has no drawing for one of the letters."""
        font = self.fonts[size]
        empty = bytes(font.getmask("\uffff"))
        missing = any(bytes(font.getmask(c)) == empty for c in set(self._shape(text)[0]) if not c.isspace())
        return self.backup[size] if missing else font

    def image(self, text, size=None, width=W - 120):
        size = size or self.size
        key = (text, size)
        if key in self.cache:
            return self.cache[key]
        font = self._font(text, size)
        d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        words, lines, cur = text.split(), [], []
        for w in words:                                          # wrap (logical order, before shaping)
            trial = " ".join(cur + [w])
            t, kw = self._shape(trial)
            if cur and d.textlength(t, font=font, **kw) > width:
                lines.append(" ".join(cur)); cur = [w]
            else:
                cur.append(w)
        if cur:
            lines.append(" ".join(cur))
        lh = int(size * 1.35)
        img = Image.new("RGBA", (W, lh * len(lines) + 16), (0, 0, 0, 0))
        dr = ImageDraw.Draw(img)
        for i, line in enumerate(lines):
            t, kw = self._shape(line)
            tw = dr.textlength(t, font=font, **kw)
            dr.text(((W - tw) / 2, 8 + i * lh), t, font=font, fill="white", stroke_width=max(3, size // 12),
                    stroke_fill=(32, 24, 18), **kw)
        self.cache[key] = img
        return img


def subtitle_parts(text, duration, max_chars=62):
    """Long narration -> short subtitles shown one after the other: [(start, end, text)]."""
    pieces = [p.strip() for p in re.split(r"(?<=[.!؟?،:])\s+", text) if p.strip(" .:!؟?،")]
    parts = []
    for p in pieces:
        if parts and len(parts[-1]) + len(p) + 1 <= max_chars:
            parts[-1] += " " + p
        else:
            parts.append(p)
    total, t, out = sum(len(p) for p in parts) or 1, 0.0, []
    for p in parts:
        d = duration * len(p) / total
        out.append((t, t + d, p))
        t += d
    return out


# ------------------------------------------------------------------ film

def _positions(n):
    return {1: [640], 2: [420, 880], 3: [270, 640, 1010]}.get(n) or [round(150 + 980 * i / (n - 1)) for i in range(n)]


def _crop_zoom(img, z, cx, cy):
    if abs(z - 1) < 1e-3:
        return img
    cw, ch = W / z, H / z
    x0 = min(max(cx - cw / 2, 0), W - cw); y0 = min(max(cy - ch / 2, 0), H - ch)
    return img.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch))).resize((W, H), Image.BILINEAR)


class Painter:
    """Everything needed to draw any frame of the film. Each worker program makes its own."""

    def __init__(self, job: dict):
        self.job, self.subs = job, Subtitles()
        self.sprites = {}
        designs = json.loads((config.ROOT / "assets" / "characters" / "designs.json").read_text(encoding="utf-8"))
        for cid, age in job["chars"].items():
            idle_h = Image.open(config.ROOT / "assets" / "characters" / cid / "moves" / "idle.png").height
            tall = designs.get(cid, {}).get("height") or TARGET_H["child" if age in ("child", "young") else "adult"]
            self.sprites[cid] = Sprites(cid, tall / idle_h)
        self.decors = {p.stem: Image.open(p).convert("RGBA") for p in DECORS.glob("*.png")}
        self.alive = {}
        self.black = Image.new("RGBA", (W, H), (0, 0, 0, 255))

    def title(self, f):
        if not hasattr(self, "card"):
            first = self.job["timeline"][0]["decor"] if self.job["timeline"] else "souk"
            card = self.decors.get(first, self.decors["souk"]).filter(ImageFilter.GaussianBlur(6))
            self.card = Image.blend(card, Image.new("RGBA", (W, H), (20, 12, 6, 255)), 0.45)
            if self.job["title"]:
                t = self.subs.image(self.job["title"], 64)
                self.card.alpha_composite(t, (0, H // 2 - t.height // 2))
        return Image.blend(self.black, self.card, max(0, min(1, f / 12, (TITLE_S * FPS - f) / 12)))

    def end(self, f):
        """"the end" + the title of the film."""
        if not hasattr(self, "last"):
            self.last = Image.new("RGBA", (W, H), (20, 12, 6, 255))
            e = self.subs.image("النهاية", 64)
            self.last.alpha_composite(e, (0, H // 2 - e.height))
            if self.job["title"]:
                self.last.alpha_composite(self.subs.image(self.job["title"], 34), (0, H // 2 + 30))
            if self.job["credit"]:                               # only when a voice licence asks for it
                d, small = ImageDraw.Draw(self.last), ImageFont.truetype(str(FONT_PATH), 18)
                d.text(((W - d.textlength(self.job["credit"], font=small)) / 2, H - 60), self.job["credit"], font=small,
                       fill=(230, 210, 180))
        return Image.blend(self.black, self.last, min(1, f / 12))

    def frame(self, si, f):
        if si in ("title", "end"):
            return self.title(f) if si == "title" else self.end(f)
        sc, t, tracks = self.job["timeline"][si], f / FPS, self.job["tracks"]
        cast = [c for c in sc["cast"] if c in self.sprites]
        xs = dict(zip(cast, _positions(len(cast))))
        name = sc["decor"] if sc["decor"] in self.decors else "souk"
        if name not in self.alive:
            self.alive[name] = Ambience(name, self.decors[name])
        air = self.alive[name]
        clock = sc.get("clock", 0.0) + t                         # the clouds go on from one scene to the next
        shot = next((s for s in sc["shots"] if s["start"] <= t < s["end"]), sc["shots"][-1])
        line = sc["lines"][shot["line"]] if shot.get("line") is not None else None
        if shot["kind"] == "medium" and can_talk(shot["who"]) and shot["who"] in xs:
            frame = _medium(air, clock, shot, t, line, tracks, xs[shot["who"]], sc["emotion"])
        else:
            frame = _wide(air, clock, sc, shot, t, cast, xs, self.sprites, line, tracks)
        if line:
            lt = t - shot["start"]
            part = next((p for a, b, p in self.job["parts"][line["path"]] if a <= lt < b), None)
            if part:
                s = self.subs.image(part)
                frame.alpha_composite(s, (0, H - s.height - 6))
        if si == 0 and f < 10:                                   # fade in from the title
            frame = Image.blend(self.black, frame, f / 10)
        return frame


TITLE_S, END_S = 3.0, 3.0
PIECE = 48                                                       # frames in one piece of film (2 s)


def _worker(job_file):
    """One worker: takes the pieces of film one after the other until none is left."""
    import pickle
    job_file = Path(job_file)
    painter = Painter(pickle.loads(job_file.read_bytes()))
    for n, si, first, last in painter.job["pieces"]:
        part = job_file.parent / f"{n:04d}.mp4"
        try:
            open(part.with_suffix(".taken"), "x").close()        # only one worker can create it
        except FileExistsError:
            continue
        tmp = part.with_suffix(".tmp.mp4")
        ff = subprocess.Popen([ffmpeg_binary(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                               "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-threads", "1",
                               "-pix_fmt", "yuv420p", str(tmp)], stdin=subprocess.PIPE)
        for f in range(first, last):
            ff.stdin.write(painter.frame(si, f).convert("RGB").tobytes())
        ff.stdin.close()
        if ff.wait():
            raise RuntimeError(f"FFmpeg failed on piece {n}")
        tmp.replace(part)


def _draw_all(job: dict, out_video: Path, progress=None):
    """The pictures of the film, drawn by several programs at the same time, then joined without re-encoding."""
    import pickle
    pieces = []
    for si, frames in [("title", int(TITLE_S * FPS))] + [(i, n) for i, n in enumerate(job["frames"])] + [("end", int(END_S * FPS))]:
        pieces += [(len(pieces) + k, si, a, min(a + PIECE, frames)) for k, a in enumerate(range(0, frames, PIECE))]
    job["pieces"] = pieces
    with tempfile.TemporaryDirectory(dir=out_video.parent, ignore_cleanup_errors=True) as folder:
        folder = Path(folder)
        (folder / "job.pkl").write_bytes(pickle.dumps(job))
        log = open(folder / "log.txt", "w+", encoding="utf-8", errors="replace")
        count = min(config.RENDER_WORKERS, len(pieces))
        workers = [subprocess.Popen([sys.executable, "-m", "generation.cutout.render", str(folder / "job.pkl")], cwd=config.ROOT,
                                    stdout=log, stderr=log) for _ in range(count)]
        try:
            while any(w.poll() is None for w in workers):
                time.sleep(0.3)
                if any(w.poll() for w in workers):
                    break
                if progress:
                    done = sum(1 for p in pieces if (folder / f"{p[0]:04d}.mp4").exists())
                    scenes = len(job["timeline"])
                    progress(0.96 * done / len(pieces), f"Animating scene {min(scenes, 1 + scenes * done // len(pieces))}/{scenes}")
        finally:
            failed = any(w.poll() for w in workers)
            for w in workers:
                if w.poll() is None:
                    w.kill()
                w.wait()
            log.seek(0)
            text = log.read()[-1500:]
            log.close()
        if failed or not all((folder / f"{p[0]:04d}.mp4").exists() for p in pieces):
            raise RuntimeError(f"Animation failed: {text}")
        (folder / "list.txt").write_text("".join(f"file '{p[0]:04d}.mp4'\n" for p in pieces), encoding="utf-8")
        subprocess.run([ffmpeg_binary(), "-v", "error", "-y", "-f", "concat", "-i", str(folder / "list.txt"), "-c", "copy",
                        str(out_video)], check=True)


def render_film(project_dir, title="", progress=None) -> Path:
    project_dir = Path(project_dir)
    bible = json.loads((project_dir / "characters.json").read_text(encoding="utf-8"))
    scenes = json.loads((project_dir / "scenes.json").read_text(encoding="utf-8"))["scenes"]
    voices = json.loads((project_dir / "voices.json").read_text(encoding="utf-8"))
    title = title or json.loads((project_dir / "scenes.json").read_text(encoding="utf-8")).get("title_darija", "")

    audio, durations, tracks = {}, {}, {}
    for v in voices:
        for line in v["lines"]:
            a = trim_silence(load_audio(project_dir / line["path"]))
            audio[line["path"]] = a
            durations[line["path"]] = len(a) / SR
            tracks[line["path"]] = mouth_track(a)
    parts = {line["path"]: subtitle_parts(line["text"], durations[line["path"]]) for v in voices for line in v["lines"]}
    report_path = project_dir / "director_report.json"           # the choices of the director agent
    choices = ({e["scene"]: e for e in json.loads(report_path.read_text(encoding="utf-8"))["scenes"]}
               if report_path.exists() else {})
    timeline = director.plan(scenes, voices, bible, durations, choices)
    (project_dir / "cutout_plan.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=1), encoding="utf-8")

    # the length of a scene is a whole number of pictures, so that the voices never drift
    frames = [int(sc["duration"] * FPS) for sc in timeline]
    total = TITLE_S + sum(frames) / FPS + END_S
    mix = np.zeros(int(total * SR) + SR, np.float32)
    t0 = TITLE_S
    for sc, n in zip(timeline, frames):                          # voices into the mix
        sc["clock"] = t0
        for k, line in enumerate(sc["lines"]):
            shot = next((s for s in sc["shots"] if s.get("line") == k), None)
            if shot:
                a = audio[line["path"]]
                i0 = int((t0 + shot["start"]) * SR)
                mix[i0:i0 + len(a)] += a[: len(mix) - i0]
        t0 += n / FPS

    credits = project_dir / "credits.txt"
    out_video = project_dir / "cutout_video.mp4"
    _draw_all({"title": title, "credit": credits.read_text(encoding="utf-8").strip() if credits.exists() else "",
               "chars": {c["id"]: str(c.get("age", "")).lower() for c in bible["characters"] if has_drawings(c["id"])},
               "timeline": timeline, "frames": frames, "tracks": tracks, "parts": parts}, out_video, progress)
    if progress:
        progress(0.97, "Final mix: voices + pictures")

    wav = project_dir / "cutout_audio.wav"
    peak = np.abs(mix).max() or 1
    pcm = (np.clip(mix / max(peak, 1.0), -1, 1) * 32767).astype(np.int16)
    import wave
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
    final = project_dir / "final_cutout.mp4"
    subprocess.run([ffmpeg_binary(), "-v", "error", "-y", "-i", str(out_video), "-i", str(wav), "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(final)], check=True)
    out_video.unlink(missing_ok=True); wav.unlink(missing_ok=True)
    return final


def _wide(air, clock, sc, shot, t, cast, xs, sprites, line, tracks):
    frame = air.back(clock)
    for cid in sorted(cast, key=lambda c: xs[c]):
        sp = sprites[cid]
        x = xs[cid]
        flip = x > W / 2                                        # everybody faces the middle
        breath = 2 * np.sin(2 * np.pi * t / 2.6 + x)
        if cid in sc["enters"] and t < director.WALK_TIME:      # walking in from the left
            k = t / director.WALK_TIME
            img = sp.walking(int(t * FPS), False)
            cx = -150 + (x + 150) * k
            frame.alpha_composite(img, (int(cx - img.width / 2), int(GROUND - img.height)))
            continue
        if cid in sc["exits"] and t > sc["duration"] - director.WALK_TIME:   # walking out to the right
            k = (t - (sc["duration"] - director.WALK_TIME)) / director.WALK_TIME
            img = sp.walking(int(t * FPS), False)
            cx = x + (W + 200 - x) * k
            frame.alpha_composite(img, (int(cx - img.width / 2), int(GROUND - img.height)))
            continue
        pose = shot.get("poses", {}).get(cid, "idle")
        if line and line["speaker"] == cid:                     # a speaker seen in a wide shot: talk pose
            pose = "talk" if pose == "idle" else pose
        img = sp.pose(pose, flip)
        frame.alpha_composite(img, (int(x - img.width / 2), int(GROUND - img.height + breath)))
    air.front(frame, clock)
    z = 1 + 0.05 * min(1, (t - shot["start"]) / max(0.1, shot["end"] - shot["start"]))
    return _crop_zoom(frame, z, W / 2, H * 0.55)


ZOOM = {"angry": 0.10, "surprised": 0.10, "sad": 0.07}      # the camera moves in more on a strong emotion


def _gesture(shot, t, line, emotion="neutral"):
    """Arms of a rigged character: they change every 1.3 s while talking, and rest at the end."""
    lt = t - shot["start"]
    if not line or lt > shot["end"] - shot["start"] - 0.5:
        return ["arm_left_down", "arm_right_down"]
    beats = [["arm_left_down", "arm_right_talk"], ["arm_left_forward", "arm_right_talk"],
             ["arm_left_forward", "arm_right_forward"]]
    if emotion == "sad":
        beats = [["arm_left_down", "arm_right_down"], ["arm_left_down", "arm_right_talk"]]
    elif emotion == "angry" or "!" in line["text"]:
        beats = [["arm_left_point", "arm_right_down"], ["arm_left_point", "arm_right_talk"],
                 ["arm_left_forward", "arm_right_talk"]]
    return beats[int(lt / 1.3) % len(beats)]


def _close_decor(decor, bx):
    return decor.crop((bx - 400, 110, bx + 400, 560)).resize((W, H), Image.BILINEAR)


def _medium(air, clock, shot, t, line, tracks, stage_x, emotion="neutral"):
    who = shot["who"]
    mouth, v = "mouth_closed", 0.0
    if line:
        shapes, vol = tracks[line["path"]]
        i = int((t - shot["start"]) * FPS)
        if 0 <= i < len(shapes):
            mouth, v = shapes[i], float(vol[i])
    tilt = 3 * np.sin(2 * np.pi * t * 1.5) * min(v * 1.5, 1) if v else 0
    if has_rig(who):
        img = rig_puppet(who).frame(mouth, v, t, _gesture(shot, t, line, emotion), tilt * 0.6)
    elif has_face(who):
        img = face_puppet(who).frame(mouth, t, tilt * 0.25)
    else:
        img = talking_puppet(who).frame(mouth, bob=int(v * 3), tilt=tilt)          # bust fills the frame, legs below
    bx = min(max(stage_x, 400), W - 400)
    frame = _close_decor(air.front(air.back(clock), clock), bx)
    side = -110 if stage_x < W / 2 else 110
    top = 0.02 if has_rig(who) else 0.16
    frame.alpha_composite(img, (int(W / 2 - img.width / 2 + side), int(H * top + 3 * np.sin(2 * np.pi * t / 2.4))))
    z = 1 + ZOOM.get(emotion, 0.04) * min(1, (t - shot["start"]) / max(0.1, shot["end"] - shot["start"]))
    return _crop_zoom(frame, z, W / 2, H * 0.4)


if __name__ == "__main__":                                       # a worker started by _draw_all
    _worker(sys.argv[1])
