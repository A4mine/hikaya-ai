"""
generation/cutout/director.py - the DIRECTOR: reads each scene (the author's Darija words) and decides
how to film it. The decor, the poses and the emotion can come from the director agent
(agent/director_agent.py, a language model); the rules below are its backup, and they always decide
who is on screen, who walks in and the timing:

  where   : the decor, from place words (فالدار -> house, للغابة -> forest, السويقة -> souk; agent/darija_words.py),
            otherwise the scene stays where the previous one was
  who     : the characters on screen (named outside the quotes, the speakers, "his mother")
  enters  : a character named with مشى / جا / خرج walks in at the start of the scene
  shots   : narrator line -> WIDE shot of the decor, everybody in a pose
            character line -> MEDIUM shot of the speaker, lip-synced to the voice
  poses   : from the verbs (غوّت -> point, كتبكي -> sit, قسم -> pick up, ضحك/تبسّم -> talk, "!" -> surprise)

Output: a timeline (saved as cutout_plan.json) that render.py turns into the film.
"""
import re
from pathlib import Path

from agent import darija_words as words
from agent import emotion_model
from agent.darija_source import last_position

MOTHER_WORDS = ["مو", "مّو", "مّي", "مي", "ماما"]
QUOTE = re.compile(r'"[^"]*"|«[^»]*»')

DECORS_DIR = Path(__file__).resolve().parents[2] / "assets" / "decors"
CONFIDENT = 0.35      # chosen by looking at 5 tales: below, the trained model (social media sentences) is often wrong
GAP = 0.35            # silence between two lines
LEAD = 0.5            # before the first line of a scene
TAIL = 0.6            # after the last line
WALK_TIME = 2.6       # seconds to walk in


FLEES = {"هرب", "هربات", "هربت", "هربو", "فلت", "فلتات"}         # ran away, escaped


def _words(text):
    return re.findall(r"[\u0600-\u06FF\u0640]+", text)


def _leaves_at_the_end(text: str) -> bool:
    """"... then he went into his shop" as the last of several sentences: we stay here and watch him leave."""
    sentences = [x for x in re.split(r"[.!؟?]", QUOTE.sub(" ", text)) if x.strip()]
    return (len(sentences) > 1 and bool(words.find(sentences[-1], words.GO_IN))
            and not any(words.place_of(x)[0] for x in sentences[:-1]))


def decor_for(text: str, previous: str, sure_only: bool = False) -> str:
    if _leaves_at_the_end(text):
        return previous
    place, sure = words.place_of(QUOTE.sub(" . ", text))
    return place if place and (sure or not sure_only) else previous


def pose_for(text: str, default="idle") -> str:
    return words.best(text, words.POSES, default)


def emotion_by_words(text: str):
    """Our dictionary: the narrator's words first, then what the characters say. None = no word of emotion."""
    return words.best(QUOTE.sub(" ", text), words.EMOTIONS, None) or words.best(text, words.EMOTIONS, None)


def emotion_for(text: str) -> str:
    """Our dictionary first. When it finds nothing, our TRAINED model (agent/emotion_model.py) answers,
    only when it is confident enough."""
    found = emotion_by_words(text)
    if found:
        return found
    guess = emotion_model.predict(text)
    return guess[0] if guess and guess[1] >= CONFIDENT else "neutral"


def cast_for(scene: dict, bible: dict, decor: str, previous_decor: str, prev_cast: list) -> list:
    """Who is on screen (3 at most)."""
    ids = [c["id"] for c in bible["characters"]]
    mother = next((c["id"] for c in bible["characters"] if c.get("gender") == "female" and c["id"] not in ("ghoula", "ajouza")), None)
    outside = QUOTE.sub(" ", scene.get("source", ""))
    cast = [c for c in scene.get("characters", []) if c in ids]
    if mother and mother not in cast and any(w in _words(outside) for w in MOTHER_WORDS):
        cast.append(mother)                                   # "his mother" = Lalla Zineb
    if not cast:                                              # nobody named: the moral, the crowd...
        cast = prev_cast if decor == previous_decor and prev_cast else ids[:3]
    elif decor == previous_decor and len(cast) < 2 and not set(_words(outside)) & FLEES:
        cast = prev_cast if cast[0] in prev_cast else prev_cast[:1] + cast      # same place: who was there stays
    if decor != previous_decor and len(cast) > 1 and set(_words(outside)) & FLEES:
        speakers = {line.get("speaker") for line in scene.get("dialogue", [])}
        runner = next((c for s in re.split(r"[.!؟?،]", outside) if set(_words(s)) & FLEES for c in [_first_named(s, cast, bible)] if c), None)
        if runner:                                            # he ran away to another place: the others are not there
            cast = [c for c in cast if c == runner or c in speakers]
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

        # who walks in / out (the subject of the sentence, outside the quotes)
        enters, exits, leaving = [], [], _leaves_at_the_end(text)
        for sentence in re.split(r"[.!؟?]", outside):
            going_in = words.find(sentence, words.GO_IN)
            if going_in or words.find(sentence, words.ENTER) or words.find(sentence, words.EXIT):
                who = _first_named(sentence, cast, bible)
                bucket = exits if (going_in and leaving) or words.find(sentence, words.EXIT) else enters
                if who and who not in enters + exits:
                    bucket.append(who)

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


def _first_named(sentence, cast, bible):
    """The subject: in Darija the first person named is the one who acts (حديدان ضحك على الغولة ورجع)."""
    for name in sorted((n for c in cast for n in _names(bible, c)), key=len, reverse=True):
        sentence = sentence.replace(f"ديال {name}", "ديال")                       # "the shop of X": X is not the subject
    spots = {c: [p for p in (last_position(sentence, n) for n in _names(bible, c)) if p >= 0] for c in cast}
    named = {c: min(p) for c, p in spots.items() if p}
    return min(named, key=named.get) if named else None


def _actor(text, cast, bible):
    """Who does the action: the subject of the last sentence that has an action, else of the last sentence with a name."""
    sentences = [(s, _first_named(s, cast, bible)) for s in re.split(r"[.!؟?]", text)]
    acting = [who for s, who in sentences if who and pose_for(s) != "idle"]
    return (acting or [who for _, who in sentences if who] or [None])[-1]
