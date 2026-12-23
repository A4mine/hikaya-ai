"""Idea -> tale, with a fake model (nothing is asked to an API): bad answer, correction, then the text is read by our rules."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")                   # Arabic text in the Windows console
import config
from agent import tale_writer as tw
from agent.darija_source import known_bible, other_characters, spoken_lines
from api.main import TaleIn, _check, _designs

scene = lambda n, *l: {"narration": n, "lines": [{"speaker": a, "say": b} for a, b in l]}
good = {"title": "حديدان والطربوش", "scenes": [
    scene("واحد النهار، حديدان كان كيتمشى فالسوق. الريح دّات الطربوش ديال حديدان."),
    scene("السي بوشعيب لقا الطربوش حدا الحانوت.", ("si_bouchaib", "هاد الطربوش دابا ديالي !")),
    scene("حديدان دخل للحانوت.", ("hdidan", "واش عندك شي \"طربوش\" ؟"), ("si_bouchaib", "عندي، ولكن غالي بزاف.")),
    scene("لالة زينب جات كتجري للسوق", ("lalla_zineb", "هاداك الطربوش ديال ولدي !")),
    scene("السي بوشعيب حشم وعطا الطربوش لحديدان.")]}
bad = {"title": "", "scenes": [scene("سوف يذهب الذي كان هذا", ("jha", "نعم"))]}
answers, asked = [bad, good], []
config.GEMINI_API_KEY = "test"
tw.ask_gemini_models = lambda system, user: asked.append(user) or json.dumps(answers[len(asked) - 1], ensure_ascii=False)
designs = _designs()
tale = tw.write_tale("Hdidan perd son tarbouche", designs, 5)
print(tale)
assert len(asked) == 2 and "errors" in asked[1]
check = _check(TaleIn(tale=tale))
assert not check["problems"] and check["scenes"] == 5 and len(check["known"]) == 3 and not other_characters(tale, designs), check
bible = known_bible(tale, designs)
assert [l["speaker"] for p in tale.split("\n\n")[1:] for l in spoken_lines(p, bible) if l["speaker"] != "narrator"] == \
    ["si_bouchaib", "hdidan", "si_bouchaib", "lalla_zineb"]
print("tale writer: all tests OK")
