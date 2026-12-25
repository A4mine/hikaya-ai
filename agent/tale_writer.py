"""
agent/tale_writer.py - From a short idea ("Hdidan loses his fez in the souk") to a tale in Darija.

The model only proposes the content, as JSON. OUR code checks it (characters we can draw, Arabic letters,
Darija and not fusha, number of scenes), sends the errors back to the model, then writes the final text in the
exact form that darija_source.py reads: one paragraph per scene, each quote after the name of who speaks.
The person can still correct the tale in the interface before the film.
"""
import re

import config
from agent.darija_source import last_position
from agent.llm import ask_gemini_models, ask_json, parse_json
from agent.reviewer import arabic_ratio, darija_score

TRIES = 3
SYSTEM = """You write short funny Moroccan folk tales for a children's cartoon.
Write ONLY in Moroccan Darija with Arabic letters (ديال، كان، بزاف، دابا، غادي، ماشي...). Never in classical Arabic (no سوف، الذي، لقد، هذا).
The person gives an idea, in any language. Follow it. Write {n} short scenes: a beginning, a problem, a trick, a funny or wise end.
You have only these actors (id: usual name, what they look like):
{cast}
Use 2 or 3 actors (4 at most), only those who fit the idea: the Ghoula only in a tale with an ogress.
Each actor plays himself OR another role of a Moroccan tale (جحا، الراعي، الصياد، الحطاب، القاضي، التاجر، الأميرة...).
If the idea names our actors, they keep their usual names. If the idea is about other people, give these roles to the actors who fit
(same gender, close age). Then the usual name of this actor never appears:
write الصياد, not الصياد حديدان. Never more characters than actors. "cast" = the actors used and the name of the role, always written the same way.
Places, only these: السوق (souk), الدار (house), الحانوت (shop), الغابة (forest), الدوار (village), القصر (sultan's palace), الصحرا (desert), البحر (seaside). Name the place in the narration when it changes.
In each scene: "narration" = {narration} words at most) that name the characters present (no "he", no quote inside);
"lines" = {lines} words at most each).
Answer in JSON only:
{"title": "3 to 6 words in Darija", "cast": {"hdidan": "حديدان"}, "scenes": [{"narration": "...", "lines": [{"speaker": "hdidan", "say": "..."}]}]}
"speaker" is always the id of an actor of "cast"."""


def _system(n: int, designs: dict) -> str:
    cast = "\n".join(f'- {k}: {v["name_ar"]} ({v["gender"]}, {v.get("age", "adult")}). {v.get("personality", "")}'
                     for k, v in designs.items())
    narration, lines = ("1 very short sentence (9", "0 or 1 spoken line (7") if n <= 3 else ("1 or 2 short sentences (25", "0, 1 or 2 short spoken lines (15")
    return (SYSTEM.replace("{n}", str(n)).replace("{cast}", cast).replace("{narration}", narration).replace("{lines}", lines)
            + ("\nVERY SHORT film: 45 words at most for the whole tale, and never more than ONE line per scene." if n <= 3 else ""))


def cast_of(story: dict, designs: dict) -> dict:
    """Actor id -> name of the role in this tale (his own name when the model says nothing)."""
    cast = story.get("cast")
    return {k: str(v).strip() for k, v in cast.items()} if isinstance(cast, dict) and cast else {
        k: v["name_ar"] for k, v in designs.items() if any(
            last_position(str(s.get("narration", "")), n) >= 0 or k in [l.get("speaker") for l in s.get("lines") or [] if isinstance(l, dict)]
            for s in story.get("scenes") or [] if isinstance(s, dict) for n in [v["name_ar"]] + v.get("aliases", []))}


def repair(story: dict, designs: dict) -> dict:
    """An actor who plays another role keeps only the name of this role: "الصياد حديدان" -> "الصياد"."""
    cast = cast_of(story, designs) if isinstance(story, dict) else {}
    for actor, name in cast.items():
        who = designs.get(actor)
        if not who or name in [who["name_ar"]] + who.get("aliases", []):
            continue
        usual = sorted({n for n in [who["name_ar"]] + who.get("aliases", []) if not n.isascii()}, key=len, reverse=True)
        one = "|".join(map(re.escape, usual))
        role = re.sub(rf"\s*(?:{one})(?!\w)", "", name).strip() or who["name_ar"]
        cast[actor] = role

        def clean(text, name=name, role=role, one=one):
            text = str(text).replace(name, role)
            text = re.sub(rf"{re.escape(role)}\s+(?:{one})(?!\w)|(?<!\w)(?:{one})\s+{re.escape(role)}(?!\w)", role, text)
            return re.sub(rf"(?<!\w)([وفبلك]?)(?:{one})(?!\w)", rf"\g<1>{role}", text)
        story["title"] = clean(story.get("title", ""))
        for scene in story.get("scenes") or []:
            if isinstance(scene, dict):
                scene["narration"] = clean(scene.get("narration", ""))
                for line in scene.get("lines") or []:
                    if isinstance(line, dict):
                        line["say"] = clean(line.get("say", ""))
    if cast:
        story["cast"] = cast
    return story


def problems_of(story: dict, n: int, designs: dict) -> list:
    """Our check. [] = the tale can become a film."""
    found = []
    title, scenes = str(story.get("title", "")).strip(), story.get("scenes")
    if not 3 <= len(title) <= 60:
        found.append("the title is missing or too long")
    if not isinstance(scenes, list) or not max(3, n - 2) <= len(scenes) <= (3 if n <= 3 else n + 2):
        return found + [f"write {n} scenes"]
    everything, cast = title, cast_of(story, designs)
    for actor, name in cast.items():
        if actor not in designs:
            found.append(f'"cast": {actor} is not an actor, use only {", ".join(designs)}')
        elif not 2 <= len(name) <= 25 or len(name.split()) > 3 or arabic_ratio(name) < 0.95:
            found.append(f'"cast": the role of {actor} must be a short name in Arabic letters')
        elif not any(last_position(str(s.get("narration", "")), name) >= 0 for s in scenes if isinstance(s, dict)):
            found.append(f"{name} is in the cast but never named in a narration")
    every_word = title + " " + " ".join(str(v) for s in scenes if isinstance(s, dict) for v in (
        s.get("narration", ""), *(line.get("say", "") for line in s.get("lines") or [] if isinstance(line, dict))))
    for actor, name in cast.items():
        who = designs.get(actor, {})
        usual = [who.get("name_ar", "")] + who.get("aliases", [])
        if name not in usual and any(n and last_position(f"{name} {every_word}", n) >= 0 for n in usual):
            found.append(f"{actor} plays {name}: do not write {who['name_ar']} anywhere")
    if len(set(cast.values())) < len(cast):
        found.append('"cast": two actors have the same name')
    for i, scene in enumerate(scenes, 1):
        narration = str(scene.get("narration", "")).strip() if isinstance(scene, dict) else ""
        if not narration:
            found.append(f"scene {i}: narration is missing")
            continue
        if len(narration.split()) > (15 if n <= 3 else 35):
            found.append(f"scene {i}: narration too long")
        everything += " " + narration
        for line in scene.get("lines") or []:
            if not isinstance(line, dict) or line.get("speaker") not in cast or not str(line.get("say", "")).strip():
                found.append(f"scene {i}: speaker must be one of {', '.join(cast)} and say something")
            else:
                everything += " " + str(line["say"])
    if n <= 3 and len(everything.split()) > 62:
        found.append("too long: 45 words at most for the whole tale, one line per scene")
    if arabic_ratio(everything) < 0.95 or re.search("[A-Za-z]", everything):
        found.append("use Arabic letters only")
    score = darija_score(everything)
    if score["fusha"] > score["darija"] or score["darija"] < (1 if n <= 3 else 3):
        found.append("this is classical Arabic: write in Moroccan Darija")
    return found


def as_text(story: dict, designs: dict) -> str:
    """The checked story -> the text of the tale."""
    clean = lambda t: re.sub(r'\s+', " ", re.sub(r'["«»“”]', "", str(t))).strip()      # noqa: E731
    cast = cast_of(story, designs)
    paragraphs = [clean(story["title"]).rstrip(".!?؟: ")]
    for scene in story["scenes"]:
        text = clean(scene["narration"])
        text += "" if text[-1] in ".!؟?" else "."
        for line in scene.get("lines") or []:
            who = designs[line["speaker"]]
            text += f' {cast[line["speaker"]]} {"قالت" if who["gender"] == "female" else "قال"} : "{clean(line["say"])}"'
        paragraphs.append(text)
    return "\n\n".join(paragraphs)


def write_tale(idea: str, designs: dict, scenes: int = 6) -> tuple:
    """-> (the text of the tale, {"role in the tale": id of our drawing that plays it})."""
    system, user, errors = _system(scenes, designs), f"The idea: {idea.strip()}", []
    for _ in range(TRIES):
        again = f"\n\nYour last answer had these errors, correct them: {'; '.join(errors)}" if errors else ""
        story = (parse_json(ask_gemini_models(system, user + again)) if config.GEMINI_API_KEY.strip()
                 else ask_json(system, user + again, retries=1))
        story = repair(story, designs)
        errors = problems_of(story, scenes, designs)
        print(f"[writer] errors: {errors or 'none'}")
        if not errors:
            return as_text(story, designs), {name: actor for actor, name in cast_of(story, designs).items()
                                             if name not in [designs[actor]["name_ar"]] + designs[actor].get("aliases", [])}
    raise RuntimeError("the tale is not good enough: " + "; ".join(errors))
