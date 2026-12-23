"""
render/subtitles.py - Writes .srt subtitle files (Darija and French)
and can burn them into the video with FFmpeg.
"""
import shutil
import subprocess
from pathlib import Path


def _timestamp(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(entries: list, language: str, out_path) -> Path:
    """entries = [{'start': 1.2, 'end': 3.4, 'ar': '...', 'fr': '...'}]"""
    blocks = []
    for i, e in enumerate(entries, start=1):
        text = e.get(language) or ""
        if text:
            blocks.append(f"{len(blocks) + 1}\n{_timestamp(e['start'])} --> {_timestamp(e['end'])}\n{text}\n")
    Path(out_path).write_text("\n".join(blocks), encoding="utf-8")
    return Path(out_path)


def ffmpeg_binary() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg                       # installed with moviepy
    return imageio_ffmpeg.get_ffmpeg_exe()


def burn_subtitles(video_path, srt_path, out_path) -> bool:
    """Burn subtitles into a copy of the video. Returns False if FFmpeg cannot do it."""
    video_path, srt_path, out_path = Path(video_path), Path(srt_path), Path(out_path)
    style = "FontSize=20,Outline=2,Shadow=0,MarginV=28"
    command = [ffmpeg_binary(), "-y", "-i", video_path.name,
               "-vf", f"subtitles={srt_path.name}:force_style='{style}'",
               "-c:a", "copy", out_path.name]
    try:   # run inside the project folder so file paths need no escaping (Windows safe)
        subprocess.run(command, cwd=video_path.parent, check=True, capture_output=True)
        return True
    except Exception as error:
        print(f"[subtitles] burn skipped: {error}")
        return False
