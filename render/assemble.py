"""
render/assemble.py - The VIDEO EDITOR: builds every scene (picture + voices),
joins all scenes, adds music, exports final.mp4 and the subtitles.
"""
from pathlib import Path

from moviepy import AudioFileClip, CompositeAudioClip, afx, concatenate_videoclips, vfx

import config
from generation.animation import ken_burns_clip, video_scene_clip
from generation.music import find_music
from render.subtitles import burn_subtitles, write_srt
from utils import load_json

GAP = 0.35        # silence between two lines
LEAD_IN = 0.5     # silence at the start of a scene


def scene_clip(scene: dict, lines: list, project_dir: Path):
    audio_parts, subs, t = [], [], LEAD_IN
    for line in lines:
        audio = AudioFileClip(str(project_dir / line["path"]))
        audio_parts.append(audio.with_start(t))
        subs.append({"start": t, "end": t + audio.duration, "ar": line["text"], "fr": line.get("text_fr", "")})
        t += audio.duration + GAP
    duration = max(t + 0.5, config.MIN_SCENE_SECONDS)

    ai_video = project_dir / "videos" / f"scene_{scene['id']:02d}.mp4"
    if ai_video.exists():
        clip = video_scene_clip(ai_video, duration)                           # Plan B
    else:
        image = project_dir / "images" / f"scene_{scene['id']:02d}.png"
        clip = ken_burns_clip(image, duration, scene["camera"])               # Plan A

    if audio_parts:
        clip = clip.with_audio(CompositeAudioClip(audio_parts).with_duration(duration))
    clip = clip.with_effects([vfx.FadeIn(0.35), vfx.FadeOut(0.35)])
    return clip, subs, duration


def render(project_dir, progress=None) -> Path:
    project_dir = Path(project_dir)
    scenes = load_json(project_dir / "scenes.json")["scenes"]
    voices = {v["scene"]: v["lines"] for v in load_json(project_dir / "voices.json")}

    clips, all_subs, offset = [], [], 0.0
    for i, scene in enumerate(scenes):
        if progress:
            progress(0.4 * i / len(scenes), f"Editing scene {scene['id']}/{len(scenes)}")
        clip, subs, duration = scene_clip(scene, voices.get(scene["id"], []), project_dir)
        for s in subs:
            s["start"] += offset
            s["end"] += offset
        all_subs += subs
        clips.append(clip)
        offset += duration

    film = concatenate_videoclips(clips, method="compose")

    music_file = find_music(project_dir)
    if music_file:
        music = (AudioFileClip(str(music_file))
                 .with_effects([afx.AudioLoop(duration=film.duration),
                                afx.AudioFadeIn(2), afx.AudioFadeOut(3)])
                 .with_volume_scaled(config.MUSIC_VOLUME))
        film = film.with_audio(CompositeAudioClip([film.audio, music]) if film.audio else music)

    if progress:
        progress(0.45, f"Exporting the film ({film.duration:.0f} s)... this takes a few minutes")
    out = project_dir / "final.mp4"
    film.write_videofile(str(out), fps=config.FPS, codec="libx264", audio_codec="aac",
                         preset="medium", threads=4, logger=None)

    write_srt(all_subs, "ar", project_dir / "subtitles_darija.srt")
    write_srt(all_subs, "fr", project_dir / "subtitles_fr.srt")
    if config.BURN_SUBTITLES in ("fr", "ar"):
        if progress:
            progress(0.9, "Burning subtitles")
        srt = "subtitles_fr.srt" if config.BURN_SUBTITLES == "fr" else "subtitles_darija.srt"
        burn_subtitles(out, project_dir / srt, project_dir / "final_subtitled.mp4")
    return out
