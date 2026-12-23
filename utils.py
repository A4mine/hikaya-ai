"""utils.py - Small helpers to save and load JSON files (UTF-8, so Arabic text stays readable)."""
import json
from pathlib import Path


def save_json(data, path):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))
