"""
agent/director_agent.py - OUR DIRECTOR AGENT (cut-out film).

For each scene, Atlas-Chat reads the author's Darija words and chooses, as JSON, among CLOSED lists:
    decor   : where we are                 (DECORS)
    poses   : one pose per character       (POSES)
    emotion : the mood of the scene        (EMOTIONS)

The loop:   ask the model -> our code checks the answer -> ask again with the list of problems
            -> after DIRECTOR_TRIES failures, our rules (generation/cutout/director.py) decide.

The model never writes or changes the tale: it only picks words from our lists.
Everything is saved in director_report.json (model answers, corrections, rules).
Without Ollama the rules decide everything, so the film can always be made.
"""
import requests

import config
from agent.llm import ask_json
from agent.reviewer import feedback_text
from generation.cutout import director

DECORS = {"souk": "outside, the market street, in front of the shop",
          "house": "inside or at the family's small home",
          "shop": "inside the merchant's shop",
          "forest": "in the forest, by the trees or the river",
          "village": "countryside: village, road, mountain, well, field",
          "palace": "in the palace, in front of the sultan",
          "desert": "in the desert, sand, tent, oasis",
          "sea": "at the seaside, beach, boats"}
POSES = {"idle": "stands calmly", "talk": "speaks with open hands", "point": "points a finger, shouts or accuses",
         "surprise": "amazed or shocked", "sit": "sits, tired or crying", "pick_up": "bends to take, open or drop something"}
EMOTIONS = ["neutral", "happy", "sad", "angry", "surprised"]

PROMPT = """You are the director of a Moroccan cartoon. Read ONE scene written in Moroccan Darija and choose how to film it.
Answer with one JSON object only, with exactly these 3 keys:
{"decor": "...", "poses": {%(example)s}, "emotion": "..."}

decor, choose one:
%(decors)s
poses, choose one for EACH of these characters: %(cast)s
%(poses)s
emotion, choose one: %(emotions)s

Use only words from these lists. Choose from what happens in the scene. Do not write anything else."""


def build_prompt(cast: list) -> str:
    return PROMPT % {
        "example": ", ".join(f'"{c}": "..."' for c in cast),
        "decors": "\n".join(f"- {k}: {v}" for k, v in DECORS.items()),
        "cast": ", ".join(cast),
        "poses": "\n".join(f"- {k}: {v}" for k, v in POSES.items()),
        "emotions": ", ".join(EMOTIONS)}


def check_choice(answer, cast: list, text: str) -> list:
    """Our quality control: the list of problems in the model's answer (empty = accepted)."""
    if not isinstance(answer, dict):
        return ["Answer with one JSON object."]
    problems = []
    decor = answer.get("decor")
    if decor not in DECORS:
        problems.append(f'"decor" is {decor!r}: it must be one of {", ".join(DECORS)}.')
    else:
        written = director.decor_for(text, None, sure_only=True)              # a place written in the tale is a fact
        if written and decor != written:
            problems.append(f'"decor" is {decor!r}, but the text says the scene is in: {written}.')
    poses = answer.get("poses")
    if not isinstance(poses, dict):
        problems.append('"poses" must be an object: {"character": "pose"}.')
        poses = {}
    for c in cast:
        if poses.get(c) not in POSES:
            problems.append(f'the pose of "{c}" is {poses.get(c)!r}: it must be one of {", ".join(POSES)}.')
    for c in poses:
        if c not in cast:
            problems.append(f'"{c}" is not in this scene: remove it from "poses".')
    if answer.get("emotion") not in EMOTIONS:
        problems.append(f'"emotion" is {answer.get("emotion")!r}: it must be one of {", ".join(EMOTIONS)}.')
    return problems


def model_status() -> tuple:
    """(True, '') when the model can answer, otherwise (False, the reason)."""
    if config.DIRECTOR == "rules":
        return False, "DIRECTOR=rules"
    if config.LLM_PROVIDER != "local":
        return True, ""
    try:
        reply = requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=5)
        names = [m["name"].split(":")[0] for m in reply.json().get("models", [])]
    except Exception:
        return False, f"Ollama does not answer at {config.OLLAMA_URL}"
    if config.LOCAL_MODEL.split(":")[0] in names:
        return True, ""
    if config.DIRECTOR == "llm":                              # asked for explicitly: install it (Colab)
        try:
            from agent.llm import install_model
            install_model()
            return True, ""
        except Exception as error:
            return False, f"model not installed: {error}"
    return False, f"the model '{config.LOCAL_MODEL}' is not installed in Ollama"


def direct(scenes: list, bible: dict, progress=None, ask=None) -> dict:
    """Decide every scene. `ask(system, user) -> dict` can be replaced in the tests."""
    progress = progress or (lambda fraction, message: None)
    available, reason = (True, "") if ask else model_status()
    ask = ask or (lambda system, user: ask_json(system, user, retries=1))
    model = config.LOCAL_MODEL if config.LLM_PROVIDER == "local" else config.LLM_PROVIDER
    if not available:
        print(f"[director] rules only: {reason}")

    names = {c["id"]: c.get("name_ar") or c["name"] for c in bible["characters"]}
    entries, decor, prev_cast = [], "souk", []
    for i, scene in enumerate(scenes):
        text = scene.get("source", "")
        rules = director.rule_choice(scene, bible, decor, prev_cast)
        cast = rules["cast"]
        entry = {"scene": scene["id"], "text": text, "cast": cast, "attempts": []}
        choice, source = None, "rules"
        if available:
            progress(i / len(scenes), f"Director agent: scene {scene['id']}/{len(scenes)}")
            user = (f"CHARACTERS: {', '.join(f'{c} = {names[c]}' for c in cast)}\n"
                    f"PREVIOUS DECOR: {decor}\nSCENE: {text}")
            problems = []
            for attempt in range(1, config.DIRECTOR_TRIES + 1):
                answer = None
                try:
                    answer = ask(build_prompt(cast) + feedback_text(problems), user)
                    problems = check_choice(answer, cast, text)
                except Exception as error:                    # no JSON, timeout: a failed attempt
                    problems = [f"Invalid answer: {error}"]
                entry["attempts"].append({"attempt": attempt, "answer": answer, "problems": problems})
                if not problems:
                    choice = {k: answer[k] for k in ("decor", "poses", "emotion")}
                    source = "model" if attempt == 1 else "model_corrected"
                    break
        entry["rules"] = {k: rules[k] for k in ("decor", "poses", "emotion")}
        entry["source"], entry["final"] = source, choice or entry["rules"]
        print(f"[director] scene {scene['id']}: {source} -> {entry['final']}")
        entries.append(entry)
        decor, prev_cast = entry["final"]["decor"], cast
    count = lambda s: sum(e["source"] == s for e in entries)  # noqa: E731
    return {"model": model if available else None, "rules_only_reason": reason,
            "summary": {"scenes": len(entries), "model_first_try": count("model"),
                        "model_corrected": count("model_corrected"), "rules": count("rules")},
            "scenes": entries}
