"""
generation/music.py - Finds the background music.
Put a free track (Pixabay Music, YouTube Audio Library...) in assets/music/,
or a file called music.mp3 inside a project folder to use it only for that film.
"""
from pathlib import Path

import config

EXTENSIONS = (".mp3", ".wav", ".ogg", ".m4a")


def find_music(project_dir):
    own = Path(project_dir) / "music.mp3"
    if own.exists():
        return own
    for file in sorted((config.ASSETS / "music").glob("*")):
        if file.suffix.lower() in EXTENSIONS:
            return file
    return None
