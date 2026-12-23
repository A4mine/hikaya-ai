"""Gemini voices without the API: we build the recordings from known lines (voices of another film) and
check that our code finds the cuts again, then that a missing answer gives a film fully made with edge-tts.
Usage: python tests/test_gemini_voices.py <project id that has edge voices>"""
import io, json, shutil, sys, wave
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from generation import gemini_voices as gm, voices
from generation.cutout.render import trim_silence

src = config.OUTPUTS / sys.argv[1]
scenes = json.loads((src / "scenes.json").read_text(encoding="utf-8"))["scenes"]
bible = json.loads((src / "characters.json").read_text(encoding="utf-8"))
known = {l["text"]: src / l["path"] for v in json.loads((src / "voices.json").read_text(encoding="utf-8")) for l in v["lines"]}
truth, calls = {}, []


def fake(gap):
    rng = np.random.default_rng(1)

    def ask(model, voice, style, texts):
        calls.append((model, voice))
        parts, t, real = [], 0.0, []
        for text in texts:
            a = trim_silence(gm._read(known[text]), gm.SR)
            real.append((t, t + len(a) / gm.SR))
            g = np.zeros(int(gm.SR * gap * rng.uniform(.7, 1.3)), np.float32)
            parts += [a, g]; t += (len(a) + len(g)) / gm.SR
        truth[texts[0]] = real
        audio = np.concatenate(parts) + rng.normal(0, 3e-4, sum(map(len, parts)))
        f = io.BytesIO()
        with wave.open(f, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(gm.SR)
            w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        return f.getvalue()
    return ask


def run():
    folder = config.OUTPUTS / "_test_gemini"
    shutil.rmtree(folder, ignore_errors=True); (folder / "voices").mkdir(parents=True)
    return folder, voices.generate_scene_voices(scenes, bible, folder)


config.TTS_BACKEND, config.GEMINI_API_KEY = "auto", "test"
real_split = gm.split_lines
for gap in (1.5, 1.2):
    cuts = {}
    gm.split_lines = lambda audio, sr, texts: cuts.setdefault(texts[0], real_split(audio, sr, texts))
    calls.clear(); gm._ask = fake(gap)
    folder, manifest = run()
    lines = [l for m in manifest for l in m["lines"]]
    assert all(l["voice"][0] == "gemini" and (folder / l["path"]).stat().st_size > 1000 for l in lines)
    worst = max(abs(x - y) for k, c in cuts.items() for p, q in zip(c, truth[k]) for x, y in zip(p, q))
    print(f"pause {gap}s: {len(calls)} requests, {len(lines)} lines, worst cut error {worst:.2f} s")
    assert worst < 0.35 and len(calls) == len({l['speaker'] for l in lines})
gm.split_lines = real_split

gm._ask = fake(0.5)                                      # pauses as short as those inside a line: refused, never a wrong cut
kinds = {l["voice"][0] for m in run()[1] for l in m["lines"]}
assert len(kinds) and (kinds == {"gemini"} or "gemini" not in kinds); print("unclear pauses:", kinds)

calls.clear(); good = fake(1.5)                          # first model: limit reached -> second one


def limited(model, *a):
    if model == config.GEMINI_TTS_MODELS[0]:
        raise RuntimeError("429 RESOURCE_EXHAUSTED")
    return good(model, *a)


gm._ask = limited
assert all(l["voice"][2] == config.GEMINI_TTS_MODELS[1] for m in run()[1] for l in m["lines"]); print("second model: OK")


def none(*a):
    raise RuntimeError("429 RESOURCE_EXHAUSTED key=test")


gm._ask = none
folder, manifest = run()
assert all(l["voice"][0].startswith("ar-MA") and (folder / l["path"]).exists() for m in manifest for l in m["lines"])
print("limit reached: whole film with edge-tts OK")
shutil.rmtree(folder)
