"""
tests/test_director.py - checks our director agent with a FAKE model (no Ollama needed).
Run:  python tests/test_director.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent.characters import build_bible                                   # noqa: E402
from agent.director_agent import check_choice, direct                       # noqa: E402
from agent.story_agent import write_scenes                                 # noqa: E402

TALE = (Path(__file__).resolve().parents[1] / "stories" / "hdidan_khobz.txt").read_text(encoding="utf-8")
bible = build_bible(TALE)
scenes = write_scenes(TALE, bible)["scenes"]
one = [scenes[4]]                                                          # "... فالدار، لالة زينب كانت كتبكي"
GOOD = {"decor": "house", "poses": {"lalla_zineb": "sit"}, "emotion": "sad"}
BAD = {"decor": "beach", "poses": {"lalla_zineb": "dance"}, "emotion": "sad"}


def run(*answers):
    """direct() on one scene with a model that gives these answers one after the other."""
    left = list(answers)

    def ask(system, user):
        value = left.pop(0)
        if isinstance(value, Exception):
            raise value
        return value
    return direct(one, bible, ask=ask)["scenes"][0]


assert run(GOOD)["source"] == "model"
fixed = run(BAD, GOOD)
assert fixed["source"] == "model_corrected" and len(fixed["attempts"][0]["problems"]) == 2
assert run(BAD, ValueError("no JSON"))["source"] == "rules"
assert run({}, {})["source"] == "rules" and run(None, "")["source"] == "rules"           # empty answers
assert run(BAD, BAD)["final"] == {"decor": "house", "poses": {"lalla_zineb": "sit"}, "emotion": "sad"}
assert check_choice({**GOOD, "decor": "souk"}, ["lalla_zineb"], one[0]["source"])     # contradicts the text
assert check_choice({**GOOD, "poses": {}}, ["lalla_zineb"], one[0]["source"])
assert check_choice(["x"], ["lalla_zineb"], one[0]["source"])
# the words of the tale never change: everything spoken is in the original text
flat = "".join(TALE.split())
for s in scenes:
    for d in s["dialogue"]:
        assert "".join(d["line"].split()) in flat, d["line"]
print("director agent: all tests OK")
