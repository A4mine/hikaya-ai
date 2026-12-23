"""
agent/tale_writer.py - From a short idea ("Hdidan loses his fez in the souk") to a tale in Darija.

The model only proposes the content, as JSON. OUR code checks it (characters we can draw, Arabic letters,
Darija and not fusha, number of scenes), sends the errors back to the model, then writes the final text in the
exact form that darija_source.py reads: one paragraph per scene, each quote after the name of who speaks.
The person can still correct the tale in the interface before the film.
"""
import re

import config
from agent.llm import ask_gemini_models, ask_json, parse_json
from agent.reviewer import arabic_ratio, darija_score

TRIES = 3
SYSTEM = """You write short funny Moroccan folk tales for a children's cartoon.
Write ONLY in Moroccan Darija with Arabic letters (ديال، كان، بزاف، دابا، غادي، ماشي...). Never in classical Arabic (no سوف، الذي، لقد، هذا).
The person gives an idea, in any language. Follow it. Write {n} short scenes: a beginning, a problem, a trick, a funny or wise end.
Use only these characters, with their ids, always called by the same name:
{cast}
Places: the souk, the house of Lalla Zineb, the shop of Si Bouchaib.
In each scene: "narration" = {narration} words at most) that name the characters present (no "he", no quote inside);
"lines" = {lines} words at most each).
Answer in JSON only:
{"title": "3 to 6 words in Darija", "scenes": [{"narration": "...", "lines": [{"speaker": "hdidan", "say": "..."}]}]}"""


def _system(n: int, designs: dict) -> str:
    cast = "\n".join(f'- {k}: {v["name_ar"]} ({v["gender"]}, {v.get("age", "adult")}). {v.get("personality", "")}'
                     for k, v in designs.items())
    narration, lines = ("1 very short sentence (9", "0 or 1 spoken line (7") if n <= 3 else ("1 or 2 short sentences (25", "0, 1 or 2 short spoken lines (15")
    return (SYSTEM.replace("{n}", str(n)).replace("{cast}", cast).replace("{narration}", narration).replace("{lines}", lines)
            + ("\nVERY SHORT film: 45 words at most for the whole tale, and never more than ONE line per scene." if n <= 3 else ""))


def problems_of(story: dict, n: int, designs: dict) -> list:
    """Our check. [] = the tale can become a film."""
    found = []
    title, scenes = str(story.get("title", "")).strip(), story.get("scenes")
    if not 3 <= len(title) <= 60:
        found.append("the title is missing or too long")
    if not isinstance(scenes, list) or not max(3, n - 2) <= len(scenes) <= (3 if n <= 3 else n + 2):
        return found + [f"write {n} scenes"]
    everything = title
    for i, scene in enumerate(scenes, 1):
        narration = str(scene.get("narration", "")).strip() if isinstance(scene, dict) else ""
        if not narration:
            found.append(f"scene {i}: narration is missing")
            continue
        if len(narration.split()) > (15 if n <= 3 else 35):
            found.append(f"scene {i}: narration too long")
        everything += " " + narration
        for line in scene.get("lines") or []:
            if not isinstance(line, dict) or line.get("speaker") not in designs or not str(line.get("say", "")).strip():
                found.append(f"scene {i}: speaker must be one of {', '.join(designs)} and say something")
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
    paragraphs = [clean(story["title"]).rstrip(".!?؟: ")]
    for scene in story["scenes"]:
        text = clean(scene["narration"])
        text += "" if text[-1] in ".!؟?" else "."
        for line in scene.get("lines") or []:
            who = designs[line["speaker"]]
            text += f' {who["name_ar"]} {"قالت" if who["gender"] == "female" else "قال"} : "{clean(line["say"])}"'
        paragraphs.append(text)
    return "\n\n".join(paragraphs)


def write_tale(idea: str, designs: dict, scenes: int = 6) -> str:
    system, user, errors = _system(scenes, designs), f"The idea: {idea.strip()}", []
    for _ in range(TRIES):
        again = f"\n\nYour last answer had these errors, correct them: {'; '.join(errors)}" if errors else ""
        story = (parse_json(ask_gemini_models(system, user + again)) if config.GEMINI_API_KEY.strip()
                 else ask_json(system, user + again, retries=1))
        errors = problems_of(story, scenes, designs)
        print(f"[writer] errors: {errors or 'none'}")
        if not errors:
            return as_text(story, designs)
    raise RuntimeError("the tale is not good enough: " + "; ".join(errors))
