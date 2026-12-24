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
tale, casting = tw.write_tale("Hdidan perd son tarbouche", designs, 5)
print(tale)
assert casting == {} and len(asked) == 2 and "errors" in asked[1]
check = _check(TaleIn(tale=tale))
assert not check["problems"] and check["scenes"] == 5 and len(check["known"]) == 3 and not other_characters(tale, designs), check
bible = known_bible(tale, designs)
assert [l["speaker"] for p in tale.split("\n\n")[1:] for l in spoken_lines(p, bible) if l["speaker"] != "narrator"] == \
    ["si_bouchaib", "hdidan", "si_bouchaib", "lalla_zineb"]
# another tale: our drawings play new roles
answers[:], asked[:] = [{"title": "السلطان والراعي", "cast": {"si_bouchaib": "السلطان", "hdidan": "الراعي"}, "scenes": [
    scene("واحد النهار، السلطان كان مقلق فالقصر ديالو.", ("si_bouchaib", "شكون يضحكني ؟")),
    scene("الراعي جا للقصر ومعاه واحد المعزة.", ("hdidan", "أنا نضحكك آ سيدي !")),
    scene("السلطان ضحك بزاف وعطى للراعي الذهب.")]}], []
tale, casting = tw.write_tale("un sultan triste", designs, 3)
assert casting == {"السلطان": "si_bouchaib", "الراعي": "hdidan"}
check = _check(TaleIn(tale=tale))
assert not _check(TaleIn(tale=tale, casting=casting))["problems"] and check["suggested"] == casting, check
bible = known_bible(tale, designs, casting)
assert [l["speaker"] for p in tale.split("\n\n")[1:] for l in spoken_lines(p, bible) if l["speaker"] != "narrator"] == ["si_bouchaib", "hdidan"]
mixed = {"title": "حديدان والبحر", "cast": {"hdidan": "الصياد حديدان", "si_bouchaib": "التاجر"}, "scenes": [
    scene("الصياد حديدان مشى للبحر ولقا التاجر السي بوشعيب.", ("si_bouchaib", "مرحبا آ حديدان !"))]}
fixed = tw.repair(mixed, designs)
assert fixed["cast"] == {"hdidan": "الصياد", "si_bouchaib": "التاجر"} and fixed["title"] == "الصياد والبحر", fixed
assert fixed["scenes"][0]["narration"] == "الصياد مشى للبحر ولقا التاجر." and fixed["scenes"][0]["lines"][0]["say"] == "مرحبا آ الصياد !", fixed
print("tale writer: all tests OK")
