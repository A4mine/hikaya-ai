"""
agent/characters.py - Builds the CHARACTER BIBLE: one fixed identity card per character.
The same description is reused in every image prompt (and later the character's LoRA),
which keeps the characters consistent.

Two small questions instead of one big one (a 2B model copies templates on big questions):
  1. NAMES   who are the main characters?            -> reviewed by check_names
  2. DESIGN  for each one: look, clothes, voice       -> reviewed by check_design
Our code builds the ids from the names and assembles the bible.
"""
import re

import config
from agent.llm import ask_json
from agent.prompts import DESIGN_PROMPT, NAME_AR_PROMPT, NAMES_PROMPT
from agent.reviewer import check_design, check_names, feedback_text, review_loop


def build_bible(tale: str, casting: dict = None) -> dict:
    # A tale written in Darija about OUR drawn characters: the bible comes from our drawings, no model.
    from agent.darija_source import is_darija, known_bible
    from generation.user_characters import CHAR_DIR
    from utils import load_json
    designs_path = CHAR_DIR / "designs.json"
    if is_darija(tale) and designs_path.exists():
        bible = known_bible(tale, load_json(designs_path), casting)
        if bible["characters"]:
            print(f"[characters] Darija tale with our drawn characters: {', '.join(c['id'] for c in bible['characters'])}")
            return bible
    logs = []

    def ask_names(feedback):
        data = ask_json(NAMES_PROMPT + feedback_text(feedback), f"TALE:\n{tale}")
        data["characters"] = [c for c in data.get("characters") or [] if isinstance(c, dict)]
        return data

    names, log = review_loop(ask_names, lambda d: check_names(d, tale), "characters: names")
    logs.append(log)

    characters, seen_ids = [], set()
    for person in names["characters"][:5]:
        name = str(person.get("name", "")).strip()
        gender = "female" if str(person.get("gender", "")).lower().startswith("f") else "male"
        age = str(person.get("age", "adult")).lower()
        prompt = (DESIGN_PROMPT.replace("{name}", name).replace("{gender}", gender).replace("{age}", age))
        design, log = review_loop(lambda fb: ask_json(prompt + feedback_text(fb), f"TALE:\n{tale}"),
                                  check_design, f"characters: design {name}")
        logs.append(log)
        name_ar, log = review_loop(lambda fb: arabic_name(name, fb), check_arabic_name, f"characters: name_ar {name}")
        logs.append(log)
        char_id = make_id(name, seen_ids)
        characters.append({
            "id": char_id, "name": name, "name_ar": name_ar, "gender": gender, "age": age,
            "appearance": str(design.get("appearance", "")).strip(),
            "clothing": str(design.get("clothing", "")).strip(),
            "signature": str(design.get("signature", "")).strip(),
            "personality": str(design.get("personality", "")).strip(),
            "voice_pitch": _signed(design.get("voice_pitch", 0), -20, 20, "Hz"),
            "voice_rate": _signed(design.get("voice_rate", 0), -15, 15, "%"),
        })
    return {"title": "", "characters": characters,
            "review": {"ok": all(l["ok"] for l in logs), "details": logs}}


def arabic_name(name: str, feedback) -> str:
    """The fixed Arabic spelling of a name, reused in every Darija line (a human can correct it)."""
    data = ask_json(NAME_AR_PROMPT + feedback_text(feedback), name)
    return str(data.get("arabic", "")).strip()


def check_arabic_name(name_ar: str) -> list:
    from agent.reviewer import arabic_ratio
    if not name_ar or arabic_ratio(name_ar) < 0.9 or len(name_ar.split()) > 4:
        return ["Give only the name, written with Arabic letters."]
    return []


def make_id(name: str, seen: set) -> str:
    """Our code makes the id from the name: 'Lalla Zineb' -> 'lalla_zineb' (unique)."""
    import unicodedata
    plain = unicodedata.normalize("NFKD", name.lower()).encode("ascii", "ignore").decode()
    char_id = re.sub(r"[^a-z0-9]+", "_", plain).strip("_") or f"char{len(seen) + 1}"
    while char_id in seen:
        char_id += "_2"
    seen.add(char_id)
    return char_id


def describe(char: dict) -> str:
    """The fixed visual description used in EVERY prompt for this character."""
    return (f"{char['name']}, {char['age']} {char['gender']}: {char['appearance']}; "
            f"wearing {char['clothing']}; {char['signature']}")


def reference_prompt(char: dict) -> str:
    return (f"{config.ART_STYLE}. Character model sheet, full body, front view, "
            f"neutral pose, plain light beige background. {describe(char)}")


def _signed(value, low, high, unit) -> str:
    """Turn '+5', '5Hz', 'deep' ... into a safe edge-tts value like '+5Hz'."""
    match = re.search(r"-?\d+", str(value))
    number = int(match.group(0)) if match else 0
    number = max(low, min(high, number))
    return f"{number:+d}{unit}"
