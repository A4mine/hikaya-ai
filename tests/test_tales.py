"""The rules on sentences from tales they were not written for: place, pose, emotion, roles, who walks in."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")
from agent.darija_source import other_characters, suggest_roles                                    # noqa: E402
from api.main import _designs                                                                  # noqa: E402
from generation.cutout.director import DECORS_DIR, decor_for, emotion_for, plan, pose_for          # noqa: E402
from agent.darija_words import PLACES                                                          # noqa: E402

for text, place in {"الحطاب مشى للغابة يجمع الحطب.": "forest", "جحا كان عايش فواحد الدوار صغير.": "village",
                    "الراعي وقف قدام السلطان.": "palace", "القافلة وصلات للواحة فالصحرا.": "desert",
                    "الصياد رما الشبكة فالبحر.": "sea", "شنو دار جحا ؟": "souk", "جحا خرج من الدار ومشى للسوق.": "souk",
                    "جحا دخل للحانوت.": "shop", "دارها بيه السي بوشعيب.": "souk"}.items():
    assert decor_for(text, "souk") == place, (text, decor_for(text, "souk"))
for text, emotion in {"البنت بكات بزاف.": "sad", "الغولة تعصبات وغوتات.": "angry", "الناس كاملين فرحو وشطحو.": "happy",
                      "جحا تخلع من الصوت.": "surprised", "حديدان ما خافش.": "neutral", "حديدان كيتمشى.": "neutral"}.items():
    assert emotion_for(text) == emotion, (text, emotion_for(text))
assert pose_for("الشيخ جلس تحت الشجرة.") == "sit" and pose_for("الصياد لقا خاتم.") == "pick_up"
assert all((DECORS_DIR / f"{p}.png").exists() for p in PLACES)                                     # one drawing per place
tale = "السلطان والغولة\n\nالسلطان كان فالقصر. الغولة قالت : \"جيت !\"\n\nالسلطان هرب من الغولة."
names = other_characters(tale, _designs())
assert set(names) == {"السلطان", "الغولة"}, names
assert suggest_roles(names, _designs(), []) == {"السلطان": "si_bouchaib", "الغولة": "lalla_zineb"}
bible = {"characters": [{"id": k, "name": k, "name_ar": v["name_ar"], "gender": v["gender"]} for k, v in _designs().items()]}
scene = {"id": 1, "source": "حديدان ضحك على لالة زينب والسي بوشعيب ورجع للدار.", "characters": list(_designs())}
entry = plan([scene], [], bible, {})[0]
assert entry["decor"] == "house" and entry["enters"] == ["hdidan"], entry
print("many tales: all tests OK")
