"""
generation/cutout/director.py - the DIRECTOR: reads each scene (the author's Darija words) and decides
how to film it. The decor, the poses and the emotion can come from the director agent
(agent/director_agent.py, a language model); the rules below are its backup, and they always decide
who is on screen, who walks in and the timing:

  where   : the decor, from place words (فالدار -> house, فحانوتو -> shop, السويقة -> souk),
            otherwise the scene stays where the previous one was
  who     : the characters on screen (named outside the quotes, the speakers, "his mother")
  enters  : a character named with مشى / جا / خرج walks in at the start of the scene
  shots   : narrator line -> WIDE shot of the decor, everybody in a pose
            character line -> MEDIUM shot of the speaker, lip-synced to the voice
  poses   : from the verbs (غوّت -> point, كتبكي -> sit, قسم -> pick up, ضحك/تبسّم -> talk, "!" -> surprise)

Output: a timeline (saved as cutout_plan.json) that render.py turns into the film.
"""
import re

from agent.darija_source import last_position

PLACE_WORDS = [
    ("shop", ["فحانوت", "في الحانوت", "داخل الحانوت"]),
    ("house", ["فالدار", "في الدار", "الدويرة", "فالدويرة"]),
    ("souk", ["السويقة", "للسويقة", "السوق", "للسوق", "قدام الحانوت", "خرج من حانوت"]),
]
MOTHER_WORDS = ["مو", "مّو", "مّي", "مي", "ماما"]
ENTER_VERBS = ["مشى", "جا", "خرج", "وصل"]
EXIT_VERBS = ["دخل"]
QUOTE = re.compile(r'"[^"]*"|«[^»]*»')

GAP = 0.35            # silence between two lines
LEAD = 0.5            # before the first line of a scene
TAIL = 0.6            # after the last line
WALK_TIME = 2.6       # seconds to walk in


def _words(text):
    return re.findall(r"[\u0600-\u06FF\u0640]+", text)


def decor_for(text: str, previous: str) -> str:
    outside = QUOTE.sub(" ", text)
    for decor, words in PLACE_WORDS:
        if any(w in outside for w in words):
            return decor
    return previous


def pose_for(text: str, default="idle") -> str:
    if "غوّت" in text or "غوت" in text or "كيعيط" in text:
        return "point"
    if "كتبكي" in text or "كيبكي" in text:
        return "sit"
    if "قسم" in text or "طاح" in text or "خبّى" in text:
        return "pick_up"
    if "تبسّم" in text or "تبسم" in text or "ضحك" in text:
        return "talk"
    if "دهشة" in text or "بالدهشة" in text:
        return "surprise"
    return default


def emotion_for(text: str) -> str:
    if any(w in text for w in ("كتبكي", "كيبكي", "حشم")):
        return "sad"
    if any(w in text for w in ("فقصة", "كذوب", "معصب")):
        return "angry"
    if any(w in text for w in ("تبسّم", "تبسم", "ضحك")):
        return "happy"
    if any(w in text for w in ("دهشة", "كيلمعو")):
        return "surprised"
    return "neutral"


def cast_for(scene: dict, bible: dict, decor: str, previous_decor: str, prev_cast: list) -> list:
    """Who is on screen (3 at most)."""
    ids = [c["id"] for c in bible["characters"]]
    mother = next((c["id"] for c in bible["characters"] if c.get("gender") == "female"), None)
    outside = QUOTE.sub(" ", scene.get("source", ""))
    cast = [c for c in scene.get("characters", []) if c in ids]
    if mother and mother not in cast and any(w in _words(outside) for w in MOTHER_WORDS):
        cast.append(mother)                                   # "his mother" = Lalla Zineb
    if not cast:                                              # nobody named: the moral, the crowd...
        cast = prev_cast if decor == previous_decor and prev_cast else ids[:3]
    elif decor == previous_decor and set(cast) < set(prev_cast) and len(cast) < 2:
        cast = prev_cast                                      # same place: who was there stays
    return cast[:3]


def rule_choice(scene: dict, bible: dict, previous_decor: str, prev_cast: list) -> dict:
    """The rules' answer to the question asked to the director agent."""
    text = scene.get("source", "")
    decor = decor_for(text, previous_decor)
    cast = cast_for(scene, bible, decor, previous_decor, prev_cast)
    actor = _actor(QUOTE.sub(" ", text), cast, bible)
    return {"decor": decor, "cast": cast, "emotion": emotion_for(text),
            "poses": {c: pose_for(text) if c == actor else "idle" for c in cast}}


def plan(scenes: list, voices: list, bible: dict, durations: dict, choices: dict = None) -> list:
    """durations: audio path -> seconds. choices: scene id -> entry of director_report.json (optional).
    Returns one entry per scene with its timed shots."""
    choices = choices or {}
    voice_by_scene = {v["scene"]: v["lines"] for v in voices}
    timeline, decor, prev_cast = [], "souk", []
    for scene in scenes:
        text = scene.get("source", "")
        outside = QUOTE.sub(" ", text)
        entry = choices.get(scene["id"])
        chosen = entry["final"] if entry else None
        by_model = bool(entry) and entry["source"] != "rules"
        if chosen:
            decor, cast = chosen["decor"], entry["cast"]
        else:
            new_decor = decor_for(text, decor)
            cast = cast_for(scene, bible, new_decor, decor, prev_cast)
            decor = new_decor
        emotion = chosen["emotion"] if chosen else emotion_for(text)

        # who walks in / out (the character named last before the verb, outside the quotes)
        enters, exits = [], []
        for sentence in re.split(r"[.!؟?]", outside):
            for verbs, bucket in ((ENTER_VERBS, enters), (EXIT_VERBS, exits)):
                if any(v in _words(sentence) for v in verbs):
                    named = [c for c in cast if any(last_position(sentence, a) >= 0 for a in _names(bible, c))]
                    if named and named[-1] not in bucket:
                        bucket.append(named[-1])

        # timed lines -> shots
        t = LEAD + (0.4 if enters else 0)
        shots = []
        lines = voice_by_scene.get(scene["id"], [])
        for k, line in enumerate(lines):
            dur = durations.get(line.get("path", ""), 2.0)
            speaker = line["speaker"]
            if speaker == "narrator" or speaker not in cast:
                actor = _actor(line["text"], cast, bible)
                poses = (dict(chosen["poses"]) if by_model else           # rules: line by line
                         {c: (pose_for(line["text"]) if c == actor else "idle") for c in cast})
                shots.append({"kind": "wide", "start": t, "end": t + dur, "line": k, "poses": poses})
            else:
                shots.append({"kind": "medium", "who": speaker, "start": t, "end": t + dur, "line": k,
                              "surprise": "!" in line["text"]})
            t += dur + GAP
        end = max(t - GAP + TAIL, (WALK_TIME + 0.8) if enters else 0, 2.5)
        if not shots:
            shots.append({"kind": "wide", "start": 0, "end": end, "line": None, "poses": {c: "idle" for c in cast}})
        # stretch: the first wide shot starts at 0, gaps belong to the shot before
        shots[0]["start"] = 0
        for a, b in zip(shots, shots[1:]):
            a["end"] = b["start"]
        shots[-1]["end"] = end
        # a medium shot needs a wide shot before it to show where we are: add one if the scene starts on a speaker
        if shots[0]["kind"] == "medium":
            first = shots[0]
            shots.insert(0, {"kind": "wide", "start": 0, "end": min(1.2, first["end"]), "line": None,
                             "poses": {c: "idle" for c in cast}})
            first["start"] = shots[0]["end"]
        timeline.append({"scene": scene["id"], "decor": decor, "cast": cast, "enters": enters,
                         "exits": exits, "emotion": emotion, "duration": end, "shots": shots, "lines": lines})
        prev_cast = cast
    return timeline


def _names(bible, cid):
    c = next((c for c in bible["characters"] if c["id"] == cid), {})
    return [n for n in [c.get("name_ar"), c.get("name")] + list(c.get("aliases", [])) if n]


def _actor(text, cast, bible):
    """The character the narrator talks about (named last before the verb)."""
    best, pos = None, -1
    for c in cast:
        for n in _names(bible, c):
            p = last_position(text, n)
            if p > pos:
                best, pos = c, p
    return best
