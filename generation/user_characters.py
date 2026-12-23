"""
user_characters.py - Use OUR OWN drawn characters instead of generated ones.

assets/characters/<id>/reference.png  -> copied to outputs/<project>/references/<id>.png
assets/characters/designs.json        -> English appearance/clothing written into characters.json

The agent still finds the characters and their names in the tale; when a character id
matches one of our drawings, our drawing wins (same face and clothes in every scene).
The other files of each folder (views, expressions, mouth shapes) are kept for the
cut-out animation stage. tools/cut_sheet.py makes them from one model sheet.
"""
import shutil

import config
from utils import load_json, save_json

CHAR_DIR = config.ROOT / "assets" / "characters"


def apply_user_characters(project_dir) -> list:
    """Copy our references and designs into the project. Returns the ids that were replaced."""
    bible_path = project_dir / "characters.json"
    designs_path = CHAR_DIR / "designs.json"
    if not bible_path.exists() or not CHAR_DIR.exists():
        return []
    bible = load_json(bible_path)
    designs = load_json(designs_path) if designs_path.exists() else {}
    (project_dir / "references").mkdir(parents=True, exist_ok=True)
    used = []
    for char in bible["characters"]:
        ref = CHAR_DIR / char["id"] / "reference.png"
        if not ref.exists():
            continue
        shutil.copy(ref, project_dir / "references" / f"{char['id']}.png")
        for key in ("appearance", "clothing", "signature"):
            if designs.get(char["id"], {}).get(key):
                char[key] = designs[char["id"]][key]
        char["design_source"] = "our drawing"
        used.append(char["id"])
    if used:
        save_json(bible, bible_path)
        print(f"[characters] Using our drawings for: {', '.join(used)}")
    return used
