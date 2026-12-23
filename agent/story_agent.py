"""
agent/story_agent.py - OUR STORY AGENT. It turns the tale into scenes in 4 stages:

  1. PLAN    (our code)  segmenter.py cuts the tale into N parts of similar length
  2. SEE     (model)     for each part: setting, action, characters, camera  (English)
  3. HEAR    (model)     for each part: narration + dialogue in Darija + French
  4. REVIEW  (our code)  reviewer.py checks each answer and sends it back to be fixed

The model (Atlas-Chat, local) only answers small questions; our code plans, checks and
assembles. A review report is saved so a human can see what was fixed or still needs a look.
"""
import config
from agent.llm import ask_json
from agent.prompts import DARIJA_PROMPT, TITLE_PROMPT, VISUAL_PROMPT
from agent.reviewer import check_darija_scene, check_visual_scene, feedback_text, review_loop
from agent.segmenter import segment
from agent.darija_source import is_darija, present_in_scene, spoken_lines

CAMERAS = ("zoom in", "zoom out", "pan left", "pan right")


def write_scenes(tale: str, bible: dict, n_scenes: int = None, progress=None) -> dict:
    progress = progress or (lambda fraction, message: None)
    n_scenes = n_scenes or config.TARGET_SCENES
    ids = {c["id"] for c in bible["characters"]}
    cast = ", ".join(f"{c['id']} ({c['name']})" for c in bible["characters"])
    glossary = {c["name"]: c.get("name_ar", "") for c in bible["characters"] if c.get("name_ar")}
    names_line = ("NAMES IN ARABIC LETTERS: " + ", ".join(f"{k} = {v}" for k, v in glossary.items()) + "\n"
                  if glossary else "")

    darija_source = is_darija(tale)        # the author's Darija is kept word for word (see darija_source.py)
    plan = segment(tale, n_scenes, by_paragraph=darija_source)         # 1. PLAN
    chunks = plan["chunks"]
    scenes, report = [], []

    for i, chunk in enumerate(chunks):
        progress(i / len(chunks), f"Scene {chunk['id']}/{len(chunks)}: writing and reviewing")
        # Only THIS scene: with the previous scene in the context, a real run narrated the
        # previous scene again (scene 2 repeated scene 1, etc.)
        language = "Darija" if darija_source else "French"
        context = f"CHARACTERS: {cast}\n{names_line}SCENE TEXT ({language}): {chunk['text']}"
        if chunk["quotes"]:
            context += "\nSPEECH IN QUOTES: " + " | ".join(chunk["quotes"])

        if darija_source and config.ANIMATION == "cutout":
            # cut-out film: the director (generation/cutout/director.py) stages the scene from the
            # Darija text itself, so no picture description is needed from the model
            visual, log_v = {}, {"step": f"scene {chunk['id']} visual", "attempts": 0, "ok": True,
                                 "remaining_problems": [], "history": []}
        else:
            visual, log_v = review_loop(                               # 2. SEE + 4. REVIEW
                lambda fb: ask_json(VISUAL_PROMPT.replace("{ids}", ", ".join(ids)) + feedback_text(fb), context),
                lambda r: check_visual_scene(r, ids), f"scene {chunk['id']} visual")

        if darija_source:                                              # 3. HEAR = the author's own words
            visual["characters"] = present_in_scene(chunk["text"], bible, visual.get("characters"))
            scenes.append({
                "id": chunk["id"], "source": chunk["text"],
                "setting": str(visual.get("setting", "")), "action": str(visual.get("action", "")),
                "camera": str(visual.get("camera", CAMERAS[i % 4])), "characters": visual["characters"],
                "narration": "", "narration_fr": "", "dialogue": spoken_lines(chunk["text"], bible),
            })
            report.append(log_v)
            continue

        darija_prompt = (DARIJA_PROMPT.replace("{ids}", ", ".join(ids))
                         .replace("{max_words}", str(config.MAX_WORDS_PER_SCENE)))
        spoken, log_d = review_loop(                                   # 3. HEAR + 4. REVIEW
            lambda fb: _clean_spoken(ask_json(darija_prompt + feedback_text(fb), context)),
            lambda r: check_darija_scene(r, ids, chunk["text"], glossary), f"scene {chunk['id']} darija")

        scenes.append({
            "id": chunk["id"],
            "source": chunk["text"],
            "setting": str(visual.get("setting", "")),
            "action": str(visual.get("action", "")),
            "camera": str(visual.get("camera", CAMERAS[i % 4])),
            "characters": visual.get("characters", []),
            "narration": spoken["narration"],
            "narration_fr": spoken["narration_fr"],
            "dialogue": spoken["dialogue"],
        })
        report += [log_v, log_d]

    title_darija = (plan["title"] if darija_source and plan["title"]
                    else _title_darija(plan["title"] or bible.get("title", "")))
    needs_review = [r["step"] for r in report if not r["ok"]]
    model = config.LOCAL_MODEL if config.LLM_PROVIDER == "local" else config.LLM_PROVIDER
    if darija_source and config.ANIMATION == "cutout":
        model = None                                    # the author's words are kept: nothing was written by a model
    return {"title_darija": title_darija, "scenes": scenes,
            "review_report": {"model": model,
                              "scenes": len(scenes), "needs_human_review": needs_review, "details": report}}


def _clean_spoken(data: dict) -> dict:
    dialogue = []
    for line in data.get("dialogue") or []:
        if isinstance(line, dict) and str(line.get("line", "")).strip():
            dialogue.append({"speaker": str(line.get("speaker", "narrator")),
                             "line": str(line["line"]).strip(),
                             "line_fr": str(line.get("line_fr", "")).strip(),
                             "emotion": str(line.get("emotion", ""))})
    return {"narration": str(data.get("narration", "")).strip(),
            "narration_fr": str(data.get("narration_fr", "")).strip(),
            "dialogue": dialogue}


def _title_darija(title: str) -> str:
    if not title:
        return ""
    try:
        return str(ask_json(TITLE_PROMPT, title).get("title_darija", "")).strip() or title
    except Exception:
        return title

