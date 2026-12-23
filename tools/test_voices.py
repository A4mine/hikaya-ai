"""tools/test_voices.py - listen to the ElevenLabs voices before making a film.
Usage: python tools/test_voices.py   -> outputs/voice_test/index.html
Each role says one line of our tale: with the hikaya_* voices of the account if they exist,
else with the best Moroccan voices of the public library (3 per role)."""
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from generation import elevenlabs_voices as el  # noqa: E402

ROLES = [("narrator", "Narrateur", "male", "adult", None, "فالمدينة القديمة ديال فاس كان عايش واحد الولد مطور سميتو حديدان."),
         ("hdidan", "Hdidan", "male", "child", "happy", "الخبز المسحور ! الخبز ديال مّي مخبّي فيه الذهب !"),
         ("lalla_zineb", "Lalla Zineb", "female", "adult", "sad", "السي بوشعيب كيسالنا بزاف ديال الفلوس، وما بقاش عندنا الطحين."),
         ("si_bouchaib", "Si Bouchaib", "male", "old", "surprised", "الذهب وسط الخبز ؟ ورّيني هاد الشي، آ الصغير !")]


def main():
    if not el.available():
        sys.exit("ELEVENLABS_API_KEY est vide : ouvrez .env, collez la clé après le signe =, enregistrez.")
    print("Crédits restants :", el.credits_left())
    out = config.ROOT / "outputs" / "voice_test"
    out.mkdir(parents=True, exist_ok=True)
    mine, library, rows = el.my_voices(), None, []
    if "hikaya_narrator" in mine:
        mine.setdefault("hikaya_si_bouchaib", {**mine["hikaya_narrator"], "name": "narrateur, plus grave dans le film"})
    for role, label, gender, age, emotion, text in ROLES:
        voices = [mine[f"hikaya_{role}"]] if f"hikaya_{role}" in mine else None
        if not voices:
            library = el.moroccan_voices() if library is None else library
            same = [v for v in library if str(v.get("gender", "")).lower() == gender]
            voices = sorted(same, key=lambda v: -el._score(v, gender, age))[:3]
        rows.append(f"<h2>{label}</h2><p dir=rtl>{html.escape(text)}</p>")
        for n, v in enumerate(voices, 1):
            path = out / f"{role}_{n}.mp3"
            try:
                el.speak(text, path, v["voice_id"], emotion)
                rows.append(f"<p>{n}. {html.escape(v['name'])}<br><audio controls src='{path.name}'></audio></p>")
            except Exception as error:
                print(f"{role} / {v['name']} : {error}")
                rows.append(f"<p>{n}. {html.escape(v['name'])} : refusée par ElevenLabs</p>")
    page = out / "index.html"
    page.write_text("<meta charset=utf-8><body style='font:18px sans-serif;max-width:700px;margin:40px auto'>"
                    "<h1>Essai des voix</h1>" + "".join(rows), encoding="utf-8")
    print("Page :", page)


if __name__ == "__main__":
    main()
