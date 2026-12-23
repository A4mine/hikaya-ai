"""
agent/reviewer.py - OUR quality control (no AI): the "director" who reads every answer
of the model, lists the problems, and sends it back to be fixed.

    write -> review -> (problems?) -> rewrite with the list of problems -> review ...

Each check is a plain Python rule, so it is explainable and testable:
  - Darija: Arabic letters, Darija words present, few Modern Standard Arabic (fusha) words
  - Length: at most MAX_WORDS_PER_SCENE spoken words, so the film stays near 3 minutes
  - Visuals: English description present, only known characters, a valid camera move
  - Characters: 1 to 5, no duplicates, really named in the tale, each with a look and clothes
  - Copying: an answer that repeats the template or the example is rejected
"""
import re

import config

CAMERAS = ("zoom in", "zoom out", "pan left", "pan right")

# words that are typical of Modern Standard Arabic and rare in spoken Moroccan Darija
FUSHA_WORDS = {"سوف", "لقد", "الذي", "التي", "الذين", "ليس", "لكن", "هذا", "هذه", "ذلك", "تلك",
               "ماذا", "لماذا", "أين", "الآن", "جدا", "حسنا", "يريد", "أريد", "نريد", "لن", "إنه", "إنها"}
# everyday Darija words (a good Darija sentence usually contains some of them)
DARIJA_WORDS = {"ديال", "ديالو", "ديالها", "ديالي", "دابا", "واش", "بزاف", "غادي", "غا", "هاد", "هادي",
                "شنو", "علاش", "فين", "واخا", "باش", "ماشي", "بغا", "بغيت", "كاين", "كاينة", "مزيان",
                "صافي", "حتى", "كيفاش", "شي", "واحد", "راه", "كان", "كانت", "مول", "هادشي", "بلي", "ملي"}

ARABIC = re.compile(r"[؀-ۿ]")
LATIN = re.compile(r"[A-Za-z]")


# ------------------------------------------------------------------ small measures
def words(text: str) -> list:
    return re.findall(r"[\w؀-ۿ']+", text or "")


def arabic_ratio(text: str) -> float:
    letters = len(ARABIC.findall(text or "")) + len(LATIN.findall(text or ""))
    return len(ARABIC.findall(text or "")) / letters if letters else 0.0


def latin_ratio(text: str) -> float:
    letters = len(ARABIC.findall(text or "")) + len(LATIN.findall(text or ""))
    return len(LATIN.findall(text or "")) / letters if letters else 0.0


def darija_score(text: str) -> dict:
    tokens = [w.strip("،.!؟?") for w in words(text)]
    return {"darija": sum(t in DARIJA_WORDS for t in tokens),
            "fusha": sum(t in FUSHA_WORDS for t in tokens)}


# ------------------------------------------------------------------ the checks
# words of our prompt's example (Jha and his donkey): if they appear in Darija while the
# scene's French text never mentions them, the model copied the example (seen in a real run)
EXAMPLE_TERMS = {"حمار": ("âne", "ane ", "donkey", "حمار"), "جحا": ("jha", "juha", "جحا")}


def check_name_spelling(text: str, source: str, glossary: dict) -> list:
    """Each character named in the French scene must be written with its fixed Arabic spelling."""
    problems = []
    for latin, arabic in glossary.items():
        if latin.lower() in source.lower() and arabic and arabic not in text:
            problems.append(f"Write the name {latin} exactly like this in Arabic letters: {arabic}")
    return problems


def check_darija_scene(part: dict, character_ids: set, source: str = "", glossary: dict = None) -> list:
    """Problems in the spoken part of a scene (narration + dialogue). Also auto-fixes speakers."""
    problems = []
    spoken = [part.get("narration", "")] + [d.get("line", "") for d in part.get("dialogue", [])]
    spoken = [s for s in spoken if s.strip()]
    if not spoken:
        return ["The scene has no narration and no dialogue: write a short narration in Darija."]
    full = " ".join(spoken)
    if arabic_ratio(full) < 0.8:
        problems.append("Write the narration and dialogue with Arabic letters (Darija), not Latin letters.")
    n_words = len(words(full))
    if n_words > config.MAX_WORDS_PER_SCENE:
        problems.append(f"Too long: {n_words} words. Use at most {config.MAX_WORDS_PER_SCENE} words in total.")
    score = darija_score(full)
    if score["fusha"] >= 2 and score["fusha"] > score["darija"]:
        problems.append("This sounds like Modern Standard Arabic (fusha). Write spoken Moroccan Darija "
                        "(use words like: ديال، دابا، واش، بزاف، هاد، غادي).")
    if copied_text(full, part.get("narration_fr", "")):
        problems.append("You copied the example. Write about THIS scene.")
    for word, source_words in EXAMPLE_TERMS.items():
        if word in full and not any(w in source.lower() for w in source_words):
            problems.append(f"'{word}' is not in this scene (it comes from the example). Tell only what the scene says.")
    problems += check_name_spelling(full, source, glossary or {})
    if not part.get("narration_fr", "").strip() and part.get("narration", "").strip():
        problems.append("narration_fr is empty: add the French translation.")
    for line in part.get("dialogue", []):            # auto-fix: unknown speaker -> narrator
        if line.get("speaker") not in character_ids:
            line["speaker"] = "narrator"
    return problems


def check_visual_scene(part: dict, character_ids: set) -> list:
    """Problems in the visual part of a scene. Also auto-fixes characters and camera."""
    problems = []
    for key in ("setting", "action"):
        text = str(part.get(key, "")).strip()
        if len(words(text)) < 3:
            problems.append(f"'{key}' is missing or too short: describe it in one English sentence.")
        elif latin_ratio(text) < 0.9 or looks_french(text):
            problems.append(f"'{key}' must be written in English (it becomes an image prompt).")
    if copied_text(part.get("setting"), part.get("action")):
        problems.append("You copied the example. Describe THIS scene.")
    part["characters"] = [c for c in part.get("characters", []) if c in character_ids]   # auto-fix
    if str(part.get("camera", "")).lower() not in CAMERAS:
        part["camera"] = "zoom in"                                                       # auto-fix
    return problems


# text from our prompts' templates and examples: if it shows up in an answer, the model copied it
COPIED = ["in english", "snake_case", "skin tone, hair", "exact colors", "one unique visual detail",
          "the place and time of day", "what happens on screen", "traduction en français",
          "thin old man", "brown wool djellaba", "grey donkey", "busy souk in the morning",
          "jha walks slowly", "الراوي بالدارجة", "الهضرة بالدارجة", "خرج جحا للسوق", "شكون بغا يشري حمار"]


def copied_text(*texts) -> bool:
    joined = " ".join(str(t) for t in texts).lower()
    return any(snippet in joined for snippet in COPIED)


def _plain(text: str) -> str:
    """lowercase, no accents: 'Fès' -> 'fes', so names can be found in the tale."""
    import unicodedata
    text = unicodedata.normalize("NFKD", str(text).lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def check_names(data: dict, tale: str) -> list:
    """Problems in the list of characters. Also auto-removes duplicates."""
    problems, seen, unique = [], set(), []
    for c in data.get("characters", []):
        key = _plain(c.get("name", "")).strip()
        if key and key not in seen:               # auto-fix: same character listed twice
            seen.add(key)
            unique.append(c)
    data["characters"] = unique
    if not 1 <= len(unique) <= 5:
        problems.append(f"Give between 1 and 5 main characters (you gave {len(unique)}).")
    if copied_text(*[c.get("name") for c in unique]):
        problems.append("You copied the example. List the characters of THIS tale.")
    tale_plain = _plain(tale)
    for c in unique:                              # a real character is named in the tale
        first_word = _plain(c.get("name", "")).replace("the ", "").split(" ")[-1]
        if first_word and first_word not in tale_plain:
            problems.append(f"'{c.get('name')}' is not in the tale. Use the names written in the tale.")
    return problems


FRENCH_WORDS = {"le", "la", "les", "est", "avec", "des", "une", "un", "et", "aux", "du", "de", "sont", "il", "elle", "porte"}


def looks_french(text: str) -> bool:
    tokens = [w.lower() for w in words(text)]
    return len(tokens) >= 4 and sum(t in FRENCH_WORDS for t in tokens) / len(tokens) > 0.15


def check_design(design: dict) -> list:
    problems = []
    look = " ".join(str(design.get(k, "")) for k in ("appearance", "clothing", "signature"))
    if looks_french(look) or latin_ratio(look) < 0.9:
        problems.append("Write the description in English, not French or Arabic (it becomes an image prompt).")
    for key, minimum in (("appearance", 4), ("clothing", 3), ("signature", 2)):
        if len(words(str(design.get(key, "")))) < minimum:
            problems.append(f"'{key}' is missing or too short: describe it precisely, with colors.")
    if copied_text(design.get("appearance"), design.get("clothing"), design.get("signature")):
        problems.append("You copied the example or the template. Describe THIS character.")
    return problems


# ------------------------------------------------------------------ the loop
def review_loop(generate, check, label: str, tries: int = None):
    """
    generate(feedback: list) -> result      (calls the model)
    check(result) -> list of problems       (our rules)
    Keeps the best attempt (fewest problems). Returns (result, log).
    """
    tries = tries or config.REVIEW_TRIES
    best, best_problems, feedback, history = None, None, [], []
    for attempt in range(1, tries + 1):
        try:
            result = generate(feedback)
            problems = check(result)
        except Exception as error:                     # broken answer counts as a failed attempt
            result, problems = None, [f"Invalid answer: {error}"]
        history.append({"attempt": attempt, "problems": problems})
        if result is not None and (best is None or len(problems) < len(best_problems)):
            best, best_problems = result, problems
        if result is not None and not problems:
            break
        feedback = problems
    if best is None:
        raise RuntimeError(f"{label}: the model never gave a valid answer. Last problems: {feedback}")
    log = {"step": label, "attempts": len(history), "ok": not best_problems,
           "remaining_problems": best_problems, "history": history}
    status = "OK" if not best_problems else f"{len(best_problems)} problem(s) left, needs human review"
    print(f"[review] {label}: {len(history)} attempt(s), {status}")
    return best, log


def feedback_text(feedback: list) -> str:
    if not feedback:
        return ""
    lines = "\n".join(f"- {p}" for p in feedback)
    return f"\n\nYour previous answer had these problems. Fix them:\n{lines}"
