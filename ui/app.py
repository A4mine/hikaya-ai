"""
ui/app.py - The web interface (Streamlit): paste a tale in Darija -> get the film.
It only talks to the API over HTTP, exactly like a real front-end would.
Started with the API by start_interface.py (double-click lancer_interface.bat on Windows).
"""
import base64
import html
import io
import json
import os
import re
from pathlib import Path

import requests
import streamlit as st
from PIL import Image

API = os.getenv("API_URL", "http://127.0.0.1:8000").replace("//localhost", "//127.0.0.1")     # "localhost" costs 2 s per call on Windows
PUBLIC = os.getenv("PUBLIC_SITE") == "1"          # the public site: each visitor sees only their own films
SAMPLE = Path(__file__).resolve().parents[1] / "stories" / "hdidan_khobz.txt"
NOBODY = "Personne (seulement raconté)"
DECORS = {"souk": "souk", "house": "maison", "shop": "boutique"}
POSES = {"idle": "calme", "talk": "parle", "point": "montre du doigt", "surprise": "surprise", "sit": "assis",
         "pick_up": "se penche"}
EMOTIONS = {"neutral": "neutre", "happy": "joie", "sad": "tristesse", "angry": "colère", "surprised": "surprise"}
SOURCES = {"model": "Atlas-Chat", "model_corrected": "Atlas-Chat, corrigé", "rules": "Règles"}

st.set_page_config(page_title="Hikaya AI", page_icon="🎬", layout="wide")
st.markdown(f"<style>{Path(__file__).with_name('style.css').read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
if PUBLIC:
    st.markdown("<style>.block-container {padding-top: 4.6rem !important;}</style>", unsafe_allow_html=True)
HELLO = {"hdidan": "أنا حديدان، شنو الحكاية ؟", "lalla_zineb": "مرحبا بيك !", "si_bouchaib": "بشحال هاد الفيلم ؟"}
SIZES = {"Environ 30 secondes": 3, "Environ 1 minute": 6, "Environ 3 minutes": 16}      # -> number of scenes
IDEAS = {"Le tarbouche perdu": "حديدان ضاع ليه الطربوش فالسوق، والسي بوشعيب بغا يبيعو ليه.",
         "La poule bavarde": "السي بوشعيب شرا دجاجة كتهضر، ولكن كتقول غير الحقيقة.",
         "Le marchand trop malin": "السي بوشعيب غش لالة زينب فالميزان، وحديدان لقا ليه حيلة.",
         "La soupe de pierre": "Hdidan promet à tout le souk une soupe faite avec une simple pierre."}


# ------------------------------------------------------------------ talking to the API

def call(method, path, timeout=60, **kwargs):
    """One call to the API. Returns the answer, or shows a simple message and stops the page."""
    try:
        r = requests.request(method, f"{API}{path}", timeout=timeout, **kwargs)
    except requests.RequestException:
        st.error("Le site ne répond pas. Rechargez la page." if PUBLIC else "Le programme ne répond pas. Fermez la fenêtre noire et relancez l'interface.")
        st.stop()
    if not r.ok:
        try:
            detail = r.json().get("detail")
        except ValueError:
            detail = None
        st.error(detail if isinstance(detail, str) else "Une erreur est survenue. Réessayez.")
        st.stop()
    return r.json()


@st.cache_data(show_spinner=False)
def our_characters():
    return requests.get(f"{API}/characters", timeout=30).json()


@st.cache_data(show_spinner=False)
def picture(path, height):
    """A drawing of the API, reduced, ready to be put in the page."""
    im = Image.open(io.BytesIO(requests.get(f"{API}{path}", timeout=30).content)).convert("RGBA")
    im = im.crop(im.getbbox())                               # no empty border: the feet are on the ground
    return as_url(im.resize((round(im.width * height / im.height), height), Image.LANCZOS))


def as_url(im):
    out = io.BytesIO()
    im.save(out, "WEBP", quality=88)
    return "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode()


@st.cache_data(show_spinner=False)
def walk_sheet(character_id, height):
    """8 drawings of the walk side by side: (image, width of one)."""
    frames = [Image.open(io.BytesIO(requests.get(f"{API}/drawings/{character_id}/moves/walk_{i:02d}.png", timeout=30).content)).convert("RGBA")
              for i in range(1, 17, 2)]
    scale = height / max(f.height for f in frames)
    frames = [f.resize((round(f.width * scale), round(f.height * scale)), Image.LANCZOS) for f in frames]
    wide = max(f.width for f in frames)
    sheet = Image.new("RGBA", (wide * 8, height))
    for i, f in enumerate(frames):
        sheet.paste(f, (i * wide + (wide - f.width) // 2, height - f.height))
    return as_url(sheet), wide


def stage(inside, small=False):
    st.markdown(f'<div class="stage {"small" if small else ""}" style="background-image:url({picture("/decors/souk.png", 720)})">'
                f'{inside}</div>', unsafe_allow_html=True)


def opening(people):
    """The stage of the first page: the characters walk in, and speak when the mouse is on them."""
    actors = ""
    for p, (start, place) in zip(people, (("-12%", "30%"), ("-26%", "54%"), ("112%", "79%"))):
        h = 178 if p["age"] == "child" else 235
        sheet, wide = walk_sheet(p["id"], h)
        actors += (
            f'<div class="actor" style="--h:{h}px;--from:{start};--to:{place}"><span class="hello">{HELLO.get(p["id"], p["name_ar"])}</span>'
            f'<div class="walk" style="width:{wide}px;height:{h}px;margin-left:-{wide // 2}px;--sheet:-{wide * 8}px;'
            f'background:url({sheet}) 0 0 / {wide * 8}px {h}px no-repeat;{"transform:scaleX(-1);" if start == "112%" else ""}"></div>'
            f'<img class="pose" src="{picture(p["image"], h)}" alt="{p["name"]}">'
            f'<img class="talk" src="{picture("/drawings/" + p["id"] + "/moves/talk.png", h)}" alt=""></div>')
    stage(f'<h1>Hikaya AI</h1><p class="say">Donnez une idée. Nos personnages la jouent en darija.</p>{actors}')


@st.cache_data(show_spinner=False, max_entries=2)
def film_bytes(project_id, version):                       # version: a new render is loaded again
    return requests.get(f"{API}/projects/{project_id}/video", timeout=300).content


def simple_error(message: str) -> str:
    if "Voice" in message or "speech" in message.lower() or "connect" in message.lower():
        return "Les voix n'ont pas pu être créées. Vérifiez la connexion Internet, puis réessayez."
    return "Le film n'a pas pu être créé. Réessayez, ou essayez avec le conte d'exemple."


# ------------------------------------------------------------------ parts of the page

def phase(job, steps) -> int:
    """Which of the 4 phases is running, from the '[2/5] ...' at the start of the message."""
    found = re.match(r"\[(\d+)/", job["message"])
    step = steps[int(found.group(1)) - 1] if found else steps[0]
    if step == "voices":
        return 1
    if step == "render":
        return 3 if "Final mix" in job["message"] else 2
    return 0


PHASES = ["Mise en scène", "Voix en darija", "Animation", "Rendu final"]


@st.fragment(run_every=1.5)
def follow_job(job_id, steps):
    """The progress of the film. Only this part of the page is redrawn, every 1.5 s, until the end."""
    try:
        r = requests.get(f"{API}/jobs/{job_id}", timeout=30)
    except requests.RequestException:
        st.error("Le programme ne répond plus. Relancez l'interface.")
        return
    if r.status_code == 404:                               # the API was restarted: the job is lost
        st.warning("Cette création a été interrompue. Cliquez sur « Créer un autre film » pour recommencer.")
        return
    job = r.json()
    if job["status"] == "done":
        del st.query_params["job"]
        st.rerun()                                         # the whole page: it now shows the film
    if job["status"] == "error":
        st.error(simple_error(job["error"]))
        with st.expander("Détail technique"):
            st.code(job["error"])
        return
    if job["status"] == "queued":
        st.info(f"Un autre film est en cours. Films avant le vôtre : {job['ahead']}. Le vôtre démarrera tout seul.")
        return
    now, share = phase(job, steps), min(job["progress"], 1.0)
    before = st.session_state.get("walked", {}).get(job_id, 0)
    st.session_state.walked = {job_id: share}
    sheet, wide = walk_sheet("hdidan", 170)
    stage(f'<span class="percent">{share * 100:.0f} %</span>'
          f'<div class="road" style="--a:calc({before:.3f} * (100% - {wide}px));--b:calc({share:.3f} * (100% - {wide}px))">'
          f'<div style="width:{wide}px;height:170px;--sheet:-{wide * 8}px;background:url({sheet}) 0 0 / {wide * 8}px 170px no-repeat"></div></div>',
          small=True)
    st.markdown('<div class="steps">' + "".join(f'<div class="{"done" if i < now else "now" if i == now else ""}">{n}</div>'
                                                for i, n in enumerate(PHASES)) + "</div>", unsafe_allow_html=True)
    place = re.search(r"(scene|line) (\d+)/(\d+)", job["message"])
    ready = re.search(r"\(Gemini\): (\d+)/(\d+)", job["message"])
    if place:
        st.caption(f"{'Scène' if place[1] == 'scene' else 'Réplique'} {place[2]} sur {place[3]}")
    elif ready:
        st.caption(f"Gemini enregistre toutes les voix en même temps : {ready[1]} sur {ready[2]}")


def storyboard(report, starts):
    """The choices of the director agent, scene by scene. A click plays the film from that scene."""
    st.subheader("Le film, scène par scène")
    child = {p["id"] for p in our_characters() if p["age"] == "child"}
    for row in range(0, len(report["scenes"]), 3):
        for column, e in zip(st.columns(3), report["scenes"][row:row + 3]):
            final = e["final"]
            actors = "".join(f'<img class="{"child" if k in child else ""}" src="{picture(f"/drawings/{k}/moves/{v}.png", 200)}" alt="">'
                             for k, v in final["poses"].items() if v in POSES)
            with column:
                st.markdown(f'<div class="shot" style="background-image:url({picture("/decors/" + final["decor"] + ".png", 260)})">'
                            f'<b>{e["scene"]}</b><i>{EMOTIONS.get(final["emotion"], final["emotion"])}</i>{actors}</div>'
                            f'<div class="said">{html.escape(e["text"])}</div>', unsafe_allow_html=True)
                start = starts.get(str(e["scene"]))
                if start is not None and st.button("Voir cette scène", key=f"scene_{e['scene']}", width="stretch"):
                    st.session_state.start = start
                    st.rerun()


def show_decisions(report):
    s = report["summary"]
    if report["model"]:
        a, b, c = st.columns(3)
        a.metric("Acceptées du premier coup", s["model_first_try"])
        b.metric("Corrigées après contrôle", s["model_corrected"])
        c.metric("Règles de secours", s["rules"])
        st.caption(f"Modèle : {report['model']}. Notre code contrôle chaque réponse.")
    else:
        st.caption("Ce film a été mis en scène par nos règles, sans modèle de langue.")
    rows = []
    for e in report["scenes"]:
        final = e["final"]
        rows.append({"Scène": e["scene"], "Décor": DECORS.get(final["decor"], final["decor"]),
                     "Poses": ", ".join(f"{names_of(k)} : {POSES.get(v, v)}" for k, v in final["poses"].items()),
                     "Émotion": EMOTIONS.get(final["emotion"], final["emotion"]), "Décidé par": SOURCES.get(e["source"], e["source"]),
                     "Corrigé par notre code": " ".join(p for a in e["attempts"] for p in a["problems"]) or "Rien",
                     "Texte": e["text"]})
    st.dataframe(rows, hide_index=True, width="stretch")


def names_of(character_id):
    return next((p["name"] for p in our_characters() if p["id"] == character_id), character_id)


def show_project(project_id):
    info = call("GET", f"/projects/{project_id}")
    if info.get("video"):
        st.subheader((info.get("scenes") or {}).get("title_darija") or (info.get("director") or {}).get("title") or "Le film")
        data = film_bytes(project_id, info["video_version"])
        start = st.session_state.pop("start", None)
        st.video(data, start_time=start or 1, autoplay=start is not None)      # 1: after the fade from black
        st.download_button("Télécharger le film", data, file_name=f"hikaya_{project_id}.mp4", mime="video/mp4",
                           type="primary")
    if info.get("voice_engine"):
        st.caption("Voix : Gemini." if info["voice_engine"] == "gemini" else "Voix de secours (edge-tts) : Gemini n'était pas disponible.")
    if info.get("director"):
        storyboard(info["director"], info.get("scene_starts") or {})
        with st.expander("Les décisions de l'agent réalisateur, en détail"):
            show_decisions(info["director"])


def ask_roles(check, people) -> dict:
    """The tale has characters without a drawing: who plays them?"""
    ids = {p["name"]: p["id"] for p in people}
    others = list(check["others"])
    with st.expander("Un personnage manque ?"):
        extra = st.text_input("Écrivez son nom comme dans le conte").strip()
    if extra and extra not in others:
        others.append(extra)
    if not others:
        return {}
    st.warning(f"Personnages sans dessin : {'، '.join(others)}. Choisissez qui joue chaque rôle.")
    free = [p for p in people if p["id"] not in check["known"]]
    roles = {}
    for name in others:
        gender = "female" if name.split()[-1].endswith(("ة", "ات")) else "male"
        guess = next((p for p in free if p["gender"] == gender), None)
        options = [NOBODY] + list(ids)
        choice = st.selectbox(f"Qui joue « {name} » ?", options, index=options.index(guess["name"]) if guess else 0,
                              key=f"role_{name}")
        if choice != NOBODY:
            roles[name] = ids[choice]
            if guess and guess["name"] == choice:
                free.remove(guess)
            if ids[choice] in check["known"]:
                st.caption(f"{choice} joue déjà son propre rôle : les deux personnages auront le même dessin.")
    return roles


# ------------------------------------------------------------------ the page

params = st.query_params                                   # kept in the address: a page refresh loses nothing
with st.sidebar:
    st.header("Vos films" if PUBLIC else "Films déjà créés")
    mine = st.session_state.setdefault("mine", [])
    films = [p for p in call("GET", "/projects") if p["video"] and (not PUBLIC or p["project_id"] in mine)]
    for p in films:
        if st.button(f"{p['title']}  \n{p['created']}", key=p["project_id"], width="stretch"):
            params.clear()
            params["project"] = p["project_id"]
            st.rerun()
    if not films:
        st.caption("Aucun film pour le moment.")
    if PUBLIC:
        st.caption("Téléchargez votre film : le site ne le garde pas pour toujours.")
    else:
        with st.expander("Importer un film de Colab"):
            film = st.file_uploader("Le film (Hikaya_film.mp4)", type="mp4")
            report = st.file_uploader("Les décisions (director_report.json)", type="json")
            if st.button("Importer", disabled=not (film and report)):
                try:
                    decisions = json.loads(report.getvalue().decode("utf-8"))
                except ValueError:
                    st.error("Ce fichier n'est pas un director_report.json.")
                    st.stop()
                new = call("POST", "/import", data=film.getvalue())["project_id"]
                call("POST", f"/import/{new}/report", json=decisions)
                params.clear()
                params["project"] = new
                st.rerun()

if params.get("job"):                                      # a film is being made: show only that
    follow_job(params["job"], call("GET", "/")["steps"])
elif params.get("project"):
    show_project(params["project"])

if params.get("project"):
    if st.button("Créer un autre film"):
        params.clear()
        st.rerun()
    st.stop()

people = our_characters()
opening(people)


def start_film(tale, roles):
    answer = call("POST", "/generate", json={"tale": tale, "casting": roles})
    params.clear()
    params["project"], params["job"] = answer["project_id"], answer["job_id"]
    st.session_state.mine.append(answer["project_id"])
    st.rerun()


if "written" in st.session_state:                          # the agent has just written a tale: show it
    st.session_state.tale, st.session_state.mode = st.session_state.pop("written"), "Un conte complet"
    st.session_state.just_written = True
mode = st.segmented_control("Point de départ", ["Une idée", "Un conte complet"], default=None if "mode" in st.session_state else "Une idée",
                            key="mode", label_visibility="collapsed") or "Une idée"

if mode == "Une idée":
    def take_idea():
        if st.session_state.chip:
            st.session_state.idea = IDEAS[st.session_state.chip]
    idea = st.text_area("Racontez l'histoire en une ou deux phrases, en darija ou en français", height=120, key="idea",
                        placeholder="حديدان ضاع ليه الطربوش فالسوق...")
    st.pills("Pas d'idée ? Essayez", list(IDEAS), key="chip", on_change=take_idea)
    actors = st.pills("Qui joue ?", [p["name"] for p in people], selection_mode="multi", default=[p["name"] for p in people])
    size = st.pills("Durée du film", list(SIZES), default="Environ 30 secondes")
    left, right = st.columns(2)
    direct = left.button("Créer le film", type="primary", key="from_idea", width="stretch")
    write = right.button("Lire le conte avant", width="stretch", help="L'agent écrit le conte, vous le corrigez, puis vous créez le film.")
    if direct or write:
        if len(idea.strip()) < 5:
            st.error("Écrivez d'abord votre idée.")
        elif not actors:
            st.error("Choisissez au moins un personnage.")
        else:
            with st.spinner("L'agent écrit le conte en darija…"):
                written = call("POST", "/write", timeout=300, json={
                    "idea": f"{idea}\nCharacters to use: {', '.join(actors)}.", "scenes": SIZES.get(size, 3)})["tale"]
            if direct:
                start_film(written, {})
            st.session_state.written = written
            st.rerun()
    st.stop()

if st.session_state.pop("just_written", False):
    st.success("Le conte est écrit. Corrigez-le si besoin, puis créez le film.")
else:
    st.caption("Collez votre conte. Il sera gardé mot pour mot.")
if st.button("Exemple"):
    st.session_state.tale = SAMPLE.read_text(encoding="utf-8")
tale = st.text_area("Conte en darija, en lettres arabes", height=300, key="tale",
                    help="La première ligne peut être le titre. Une ligne vide sépare deux scènes. "
                         "Mettez les paroles entre guillemets, après le nom de celui qui parle.")
st.button("Vérifier le conte")                             # any click sends the text: the check is just below

if tale.strip():
    check = call("POST", "/check", json={"tale": tale})
    st.subheader("Vérification")
    a, b, c = st.columns(3)
    a.metric("Longueur (caractères)", check["characters"])
    b.metric("Scènes", check["scenes"])
    c.metric("Personnages reconnus", len(check["known"]))
    if check["known"]:
        st.write("Reconnus : " + ", ".join(names_of(k) for k in check["known"]) + ".")
    roles = ask_roles(check, people)
    problems = call("POST", "/check", json={"tale": tale, "casting": roles})["problems"]
    for p in problems:
        st.error(p)
    if not problems:
        st.success("Le conte est prêt.")
    if st.button("Créer le film avec ce conte", type="primary", disabled=bool(problems)):
        start_film(tale, roles)
