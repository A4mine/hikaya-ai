"""
generation/elevenlabs_voices.py - Darija voices with the ElevenLabs API (the "API" half of the project).

- The API key is read from the environment (ELEVENLABS_API_KEY). On Colab it comes from the
  Secrets panel (key icon), never from the code or the chat.
- CASTING: each speaker (narrator + every character) gets one Moroccan voice from the ElevenLabs
  voice library, chosen by our code from gender and age (assets/voices/elevenlabs.json keeps the
  choice, so the same character always has the same voice; edit the file to change a voice).
- CREDITS: before speaking, the code checks how many characters are left on the account.
  If the credits are not enough (or the API fails), the remaining lines use edge-tts, so the
  film is always produced.
- The free ElevenLabs plan asks to credit ElevenLabs: credits.txt is written in the project.
"""
import json
import time
from pathlib import Path

import requests

import config

API = "https://api.elevenlabs.io/v1"
CAST_FILE = config.ROOT / "assets" / "voices" / "elevenlabs.json"
MOROCCAN_WORDS = ("moroccan", "morocco", "darija", "maroc")


def _key() -> str:
    import os
    return os.getenv("ELEVENLABS_API_KEY", "").strip()


def _headers() -> dict:
    return {"xi-api-key": _key(), "Content-Type": "application/json"}


def available() -> bool:
    return bool(_key())


def credits_left() -> int:
    """Characters left this month on the account (-1 if unknown)."""
    try:
        r = requests.get(f"{API}/user/subscription", headers=_headers(), timeout=20)
        r.raise_for_status()
        s = r.json()
        return int(s.get("character_limit", 0)) - int(s.get("character_count", 0))
    except Exception as error:
        print(f"[elevenlabs] could not read the credits: {error}")
        return -1


# ------------------------------------------------------------------ casting

def moroccan_voices() -> list:
    """Moroccan / Darija voices of the public voice library."""
    found, seen = [], set()
    for query in ({"search": "moroccan"}, {"search": "darija"}, {"language": "ar", "accent": "moroccan"}):
        try:
            r = requests.get(f"{API}/shared-voices", headers=_headers(),
                             params={"page_size": 100, **query}, timeout=30)
            r.raise_for_status()
        except Exception as error:
            print(f"[elevenlabs] voice search {query} failed: {error}")
            continue
        for v in r.json().get("voices", []):
            text = " ".join(str(v.get(k, "")) for k in ("name", "accent", "description", "descriptive", "language")).lower()
            if v.get("voice_id") in seen or not any(w in text for w in MOROCCAN_WORDS):
                continue
            seen.add(v["voice_id"])
            found.append(v)
    return found


def _score(voice: dict, gender: str, age: str) -> float:
    s = 0.0
    if str(voice.get("gender", "")).lower() == gender:
        s += 10
    va = str(voice.get("age", "")).lower()                         # young / middle_aged / old
    wanted = {"child": "young", "young": "young", "adult": "middle_aged", "old": "old", "elderly": "old"}.get(age, "middle_aged")
    s += 4 if va == wanted else 0
    s += min(float(voice.get("usage_character_count_1y", 0) or 0) / 1e6, 3)   # popular = tested by many
    return s


def _add_to_library(voice: dict) -> str:
    """Shared voices must be added to 'My voices' before use. Returns the usable voice id."""
    try:
        r = requests.post(f"{API}/voices/add/{voice['public_owner_id']}/{voice['voice_id']}", headers=_headers(),
                          json={"new_name": f"Hikaya - {voice.get('name', 'voice')}"}, timeout=30)
        if r.ok:
            return r.json().get("voice_id", voice["voice_id"])
        print(f"[elevenlabs] add voice {voice.get('name')}: {r.status_code} {r.text[:120]}")
    except Exception as error:
        print(f"[elevenlabs] add voice failed: {error}")
    return voice["voice_id"]


MY_PITCH = {"hdidan": 2}          # our own effect in the edit: Hdidan a little higher (2 semitones)


def my_voices() -> dict:
    """The voices of the account ('My voices'): the ones made with Voice Design work on the free plan.
    Name them hikaya_<id>: hikaya_narrator, hikaya_hdidan, hikaya_lalla_zineb, hikaya_si_bouchaib."""
    try:
        r = requests.get(f"{API}/voices", headers=_headers(), timeout=30)
        r.raise_for_status()
        return {v["name"].strip().lower(): v for v in r.json().get("voices", [])}
    except Exception as error:
        print(f"[elevenlabs] could not list your voices: {error}")
        return {}


def cast(bible: dict) -> dict:
    """speaker id -> {voice_id, name, pitch}.
    1. a voice of the account named hikaya_<id> (made with Voice Design: free plan OK)
    2. the choice saved earlier in assets/voices/elevenlabs.json
    3. a Moroccan voice of the public library (paid plans only)"""
    casting = json.loads(CAST_FILE.read_text(encoding="utf-8")) if CAST_FILE.exists() else {}
    people = [{"id": "narrator", "gender": "male", "age": "adult"}] + bible["characters"]
    mine = my_voices()
    for p in people:
        v = mine.get(f"hikaya_{p['id']}".lower())
        if v:
            casting[p["id"]] = {"voice_id": v["voice_id"], "name": v["name"], "pitch": MY_PITCH.get(p["id"], 0), "source": "my voice"}
            print(f"[elevenlabs] {p['id']}: your voice {v['name']}")
    if "hikaya_narrator" in mine:                                  # free plan = 3 voices: he shares the narrator's, deeper
        for p in people:
            if p["id"] not in casting and p.get("gender") != "female":
                casting[p["id"]] = {**casting["narrator"], "pitch": -3}
                print(f"[elevenlabs] {p['id']}: the narrator's voice, 3 semitones deeper")
    missing = [p for p in people if p["id"] not in casting]
    if not missing:
        CAST_FILE.parent.mkdir(parents=True, exist_ok=True)
        CAST_FILE.write_text(json.dumps(casting, ensure_ascii=False, indent=1), encoding="utf-8")
        return casting
    print("[elevenlabs] no hikaya_* voice for: " + ", ".join(p["id"] for p in missing)
          + " (free plan: create them with Voice Design, see assets/voices/README_elevenlabs.md)")
    library = moroccan_voices()
    if not library:
        print("[elevenlabs] no Moroccan voice found in the library: edit assets/voices/elevenlabs.json by hand")
        return casting
    print(f"[elevenlabs] {len(library)} Moroccan voices found: " + ", ".join(v.get("name", "?") for v in library[:12]))
    used = {c["voice_id"] for c in casting.values()}
    for p in missing:
        gender = "female" if str(p.get("gender", "")).lower().startswith("f") else "male"
        age = str(p.get("age", "adult")).lower()
        ranked = sorted(library, key=lambda v: -_score(v, gender, age))
        choice = next((v for v in ranked if v["voice_id"] not in used), ranked[0])
        voice_id = _add_to_library(choice)
        used.add(choice["voice_id"])
        # no Moroccan child voice in the library: a young male voice made higher
        pitch = 4 if age == "child" and str(choice.get("age", "")).lower() != "young" else (2 if age == "child" else 0)
        casting[p["id"]] = {"voice_id": voice_id, "name": choice.get("name", ""), "pitch": pitch,
                            "gender": choice.get("gender", ""), "age": choice.get("age", "")}
        print(f"[elevenlabs] {p['id']}: {choice.get('name')} ({choice.get('gender')}, {choice.get('age')})"
              + (f", pitch +{pitch}" if pitch else ""))
    CAST_FILE.parent.mkdir(parents=True, exist_ok=True)
    CAST_FILE.write_text(json.dumps(casting, ensure_ascii=False, indent=1), encoding="utf-8")
    return casting


# ------------------------------------------------------------------ speech

# eleven_v3 and v4 follow a tag written before the sentence; it is never spoken and never shown in the subtitles
EMOTION_TAG = {"happy": "[happy] ", "sad": "[sad] ", "angry": "[angry] ", "surprised": "[surprised] "}


def speak(text: str, out_path: Path, voice_id: str, emotion: str = None) -> Path:
    if config.ELEVEN_MODEL.startswith(("eleven_v3", "eleven_v4")):
        text = EMOTION_TAG.get(emotion, "") + text
    for attempt in range(3):
        r = requests.post(f"{API}/text-to-speech/{voice_id}", headers=_headers(),
                          params={"output_format": "mp3_44100_128"},
                          json={"text": text, "model_id": config.ELEVEN_MODEL,
                                "voice_settings": {"stability": 0.5, "similarity_boost": 0.8}}, timeout=120)
        if r.ok:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(r.content)
            return out_path
        if r.status_code in (429, 500, 502, 503):                 # busy: wait and retry
            time.sleep(5 * (attempt + 1))
            continue
        raise RuntimeError(f"ElevenLabs {r.status_code}: {r.text[:200]}")
    raise RuntimeError("ElevenLabs: too many retries")


def write_credits(project_dir: Path, casting: dict):
    names = ", ".join(sorted({c.get("name", "") for c in casting.values() if c.get("name")}))
    (Path(project_dir) / "credits.txt").write_text(
        f"Voix : ElevenLabs (elevenlabs.io) - {names}\n", encoding="utf-8")
