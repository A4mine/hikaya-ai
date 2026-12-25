"""
agent/darija_source.py - When the tale is ALREADY written in Darija, we keep the author's words.

The model does not rewrite the text (rewriting is where it made mistakes: wrong speaker,
wrong words). Our code does the work instead:
  - who speaks: each "quote" goes to the character named just before it (… حديدان قال : "…")
  - order: narrator and characters alternate exactly as in the text
  - who is in the scene: the characters whose names appear in the paragraph
The model is still used for what only it can do: describing the picture in English.
"""
import re

from agent.darija_words import COMMON, FEMALE, ROLES
from agent.reviewer import arabic_ratio

QUOTE = re.compile(r'"([^"]+)"|«([^»]+)»|“([^”]+)”')


def is_darija(tale: str) -> bool:
    return arabic_ratio(tale) >= 0.6


def _aliases(char: dict) -> list:
    names = [char.get("name_ar", ""), char.get("name", "")] + list(char.get("aliases", []))
    return sorted({n for n in names if n}, key=len, reverse=True)


def last_position(text: str, name: str) -> int:
    """Where a name appears last in the text (-1 = never). Whole words only, but the small words glued
    to a name in Arabic are accepted: لحديدان، وحديدان، للغولة (= ل + الغولة)."""
    core = re.escape(name.lower())
    if name.startswith("ال"):
        core = f"(?:{core}|لل{re.escape(name[2:])})"
    found = list(re.finditer(rf"(?<![\w\u064B-\u0652])[وفبلك]?{core}(?![\w\u064B-\u0652])", text.lower()))
    return found[-1].start() if found else -1


def characters_in(text: str, bible: dict) -> list:
    return [c["id"] for c in bible["characters"] if any(last_position(text, a) >= 0 for a in _aliases(c))]


def speaker_before(text: str, bible: dict) -> str:
    """The character whose name appears last in the text before a quote."""
    best, best_pos = "narrator", -1
    for c in bible["characters"]:
        for a in _aliases(c):
            pos = last_position(text, a)
            if pos > best_pos:
                best, best_pos = c["id"], pos
    return best


def spoken_lines(paragraph: str, bible: dict) -> list:
    """The paragraph as an ordered list of lines: narrator parts and character quotes."""
    lines, last = [], 0
    for m in QUOTE.finditer(paragraph):
        before = paragraph[last:m.start()].strip(" :،,")
        if before:
            lines.append({"speaker": "narrator", "line": before, "line_fr": "", "emotion": ""})
        sentence_start = max(paragraph.rfind(".", 0, m.start()), paragraph.rfind("!", 0, m.start()),
                             paragraph.rfind("؟", 0, m.start()), 0)
        who = speaker_before(paragraph[sentence_start:m.start()], bible)
        quote = next(g for g in m.groups() if g).strip()
        lines.append({"speaker": who, "line": quote, "line_fr": "", "emotion": ""})
        last = m.end()
    rest = paragraph[last:].strip(" :،,")
    if rest:
        lines.append({"speaker": "narrator", "line": rest, "line_fr": "", "emotion": ""})
    return lines


def present_in_scene(paragraph: str, bible: dict, model_guess=None) -> list:
    """Who is on screen: named outside the quotes (a name inside a quote is only talked about),
    plus everyone who speaks, plus valid guesses of the model (e.g. 'his mother' = Lalla Zineb)."""
    outside = QUOTE.sub(" ", paragraph)
    ids = characters_in(outside, bible)
    for line in spoken_lines(paragraph, bible):
        if line["speaker"] != "narrator" and line["speaker"] not in ids:
            ids.append(line["speaker"])
    valid = {c["id"] for c in bible["characters"]}
    for cid in model_guess or []:
        if cid in valid and cid not in ids:
            ids.append(cid)
    return ids


SPEECH_VERBS = ("قال", "قالت", "قالو", "كيقول", "كتقول", "غوّت", "غوت", "غوّتات", "جاوب", "جاوبات", "جاوبت",
                "سوّل", "سول", "سوّلات", "سولات", "عيّط", "عيط", "عيّطات", "عيطات")
NOT_NAMES = {"كان", "كانت", "هو", "هي", "هوما", "و", "ومن", "من", "بعد", "عاد", "ملي", "ليه", "ليها", "ليهم", "لو"}


def other_characters(tale: str, designs: dict) -> list:
    """Names in the tale that are NOT one of our drawings: who speaks ("X قال :") and who is
    introduced ("سميتو X"). Simple rules, so the person can correct the list in the interface."""
    ours = [{"id": k, **v} for k, v in designs.items() if isinstance(v, dict)]
    found = []

    def keep(words, last=False):
        words = [w for w in words if w not in NOT_NAMES]
        role = next((r for r in ROLES if last_position(" ".join(words), r) >= 0), None)
        name = role or " ".join(words[-2:] if last else words[:2])
        if name and not characters_in(name, {"characters": ours}) and name not in found:
            found.append(name)

    for sentence in re.split(r"[.!؟?،\n:]", QUOTE.sub(" . ", tale)):
        words = re.findall(r"[\w\u064B-\u0652]+", sentence)
        for i, w in enumerate(words):
            if w in SPEECH_VERBS:
                keep(words[:i], last=True) if words[:i] else keep(words[i + 1:])
                break
            if w in ("سميتو", "سميتها", "اسمو", "اسمها") and words[i + 1:]:
                keep(words[i + 1:])
    # known roles of folk tales, even if they never speak; "the man", "the girl" only when we know nobody else
    count = lambda name: len(re.findall(rf"(?<!\w)[وفبلك]?{name}(?!\w)", tale))      # noqa: E731
    known = characters_in(tale, {"characters": ours})
    for role in list(ROLES) + ([] if known or found else list(COMMON)):
        if count(role) >= 2 and role not in found and not any(role in f for f in found):
            found.append(role)
    return found


def suggest_roles(names: list, designs: dict, busy: list) -> dict:
    """Which of our drawings can play each unknown character: same gender, then same age. One role each."""
    free, roles = [k for k in designs if k not in busy], {}
    for name in names:
        words = name.split()
        gender, age = {**ROLES, **COMMON}.get(name) or (
            "female" if words[0] in FEMALE or words[-1] in FEMALE or words[-1].endswith("ة") else "male", "adult")
        made_for = [k for k in free if name in designs[k].get("plays", [])]          # e.g. the judge -> the Sultan's drawing
        same = made_for or [k for k in free if designs[k]["gender"] == gender and not designs[k].get("only_plays")]
        if same:
            roles[name] = max(same, key=lambda k: designs[k].get("age", "adult") == age)
            free.remove(roles[name])
    return roles


def known_bible(tale: str, designs: dict, casting: dict = None) -> dict:
    """Bible made only of OUR drawn characters that appear in the tale (no model needed).
    casting: {"name in the tale": id of our character who plays this role} (chosen in the interface)."""
    chars = []
    for cid, d in designs.items():
        if cid.startswith("_") or not isinstance(d, dict):
            continue
        roles = [name for name, actor in (casting or {}).items() if actor == cid]
        own_name = characters_in(tale, {"characters": [{"id": cid, **d}]})
        d = {**d, "aliases": list(d.get("aliases", [])) + roles}
        if roles and not own_name:                       # he only plays somebody else: he takes the role's name
            d["name_ar"] = roles[0]
        card = {"id": cid, **d}
        if characters_in(tale, {"characters": [card]}):
            chars.append({"id": cid, "name": d.get("name", cid), "name_ar": d.get("name_ar", ""),
                          "aliases": d.get("aliases", []), "gender": d.get("gender", "male"),
                          "age": d.get("age", "adult"), "appearance": d.get("appearance", ""),
                          "clothing": d.get("clothing", ""), "signature": d.get("signature", ""),
                          "personality": d.get("personality", ""),
                          "voice_pitch": d.get("voice_pitch", "+0Hz"), "voice_rate": d.get("voice_rate", "+0%"),
                          "design_source": "our drawing"})
    return {"title": "", "characters": chars,
            "review": {"ok": True, "details": [{"step": "characters: our drawings", "attempts": 0, "ok": True,
                                                "remaining_problems": [], "history": []}]}}
