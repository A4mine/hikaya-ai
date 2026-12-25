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
import sys
from pathlib import Path

import requests
import streamlit as st
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from texts import FRENCH                                   # noqa: E402

API = os.getenv("API_URL", "http://127.0.0.1:8000").replace("//localhost", "//127.0.0.1")     # "localhost" costs 2 s per call on Windows
PUBLIC = os.getenv("PUBLIC_SITE") == "1"          # the public site: each visitor sees only their own films
SAMPLE = Path(__file__).resolve().parents[1] / "stories" / "hdidan_khobz.txt"
NOBODY = "حتى واحد (غير الراوي كيحكي عليه)"
DECORS = {"souk": "السوق", "house": "الدار", "shop": "الحانوت", "forest": "الغابة", "village": "الدوار", "palace": "القصر",
          "desert": "الصحرا", "sea": "البحر"}
POSES = {"idle": "واقف", "talk": "كيهضر", "point": "كيشير بصبعو", "surprise": "متفاجئ", "sit": "جالس",
         "pick_up": "محني"}
EMOTIONS = {"neutral": "عادي", "happy": "فرح", "sad": "حزن", "angry": "غضب", "surprised": "مفاجأة"}
SOURCES = {"model": "Atlas-Chat", "model_corrected": "Atlas-Chat بعد التصحيح", "rules": "القواعد"}

st.set_page_config(page_title="Hikaya AI", page_icon="🎬", layout="wide")
LANG = st.session_state.setdefault("lang", st.query_params.get("lang", "ar"))      # "ar" or "fr", kept in the address


def t(text, n="", m=""):
    """The text in the chosen language. {n} and {m} are filled in (a number inside a message of the API too)."""
    number = re.search(r"\d{3,}", text)
    if LANG == "fr":
        text = FRENCH.get(text) or FRENCH.get(re.sub(r"\d{3,}", "{n}", text), text)
    return text.replace("{n}", str(n or (number[0] if number else ""))).replace("{m}", str(m))


def shown(person):
    return person["name"] if LANG == "fr" else person["name_ar"]


st.markdown(f"<style>{Path(__file__).with_name('style.css').read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
if PUBLIC:
    st.markdown("<style>.block-container {padding-top: 4.6rem !important;}</style>", unsafe_allow_html=True)
if LANG == "ar":
    st.markdown("""<style>.block-container, [data-testid="stSidebarContent"], [data-baseweb="popover"] {direction: rtl; text-align: right;}
.block-container :is([data-testid="stHeading"], [data-testid="stCaptionContainer"]) * {text-align: right; direction: rtl;}
.block-container [data-testid="stHeading"], .block-container [data-testid="stCaptionContainer"] {width: 100%; text-align: right;}
.stage h1 {left: auto; right: 32px;} .stage .say {left: auto; right: 34px; direction: rtl;}</style>""", unsafe_allow_html=True)
HELLO = {"hdidan": "أنا حديدان، شنو الحكاية ؟", "lalla_zineb": "مرحبا بيك !", "si_bouchaib": "بشحال هاد الفيلم ؟",
         "ghoula": "شكون جا للغابة ديالي ؟", "sultan": "عاودو ليا شي حكاية !", "ajouza": "أجيو نعاود ليكم..."}
SIZES = {"حوالي 30 ثانية": 3, "حوالي دقيقة": 6, "حوالي 3 دقائق": 16}      # -> number of scenes
IDEAS = {"الطربوش الضايع": "حديدان ضاع ليه الطربوش فالسوق، والسي بوشعيب بغا يبيعو ليه.",
         "الدجاجة الهضّارة": "السي بوشعيب شرا دجاجة كتهضر، ولكن كتقول غير الحقيقة.",
         "التاجر الغشّاش": "السي بوشعيب غش لالة زينب فالميزان، وحديدان لقا ليه حيلة.",
         "السلطان المقلق": "سلطان ديما مقلق، وواحد الراعي صغير بغا يضحكو.",
         "الصياد والخاتم": "واحد الصياد لقا خاتم غريب فالبحر.",
         "غولة الغابة": "الغولة ساكنة فالغابة، وواحد الولد ذكي ضحك عليها.",
         "شربة الحجر": "حديدان واعد الناس ديال السوق بواحد الشربة مصاوبة غير بحجرة."}


# ------------------------------------------------------------------ talking to the API

def call(method, path, timeout=60, **kwargs):
    """One call to the API. Returns the answer, or shows a simple message and stops the page."""
    try:
        r = requests.request(method, f"{API}{path}", timeout=timeout, **kwargs)
    except requests.RequestException:
        st.error(t("الموقع لا يجيب. أعد تحميل الصفحة.") if PUBLIC else t("البرنامج لا يجيب. أغلق النافذة السوداء ثم أعد تشغيل الواجهة."))
        st.stop()
    if not r.ok:
        try:
            detail = r.json().get("detail")
        except ValueError:
            detail = None
        st.error(t(detail) if isinstance(detail, str) else t("وقع خطأ. حاول مرة أخرى."))
        st.stop()
    return r.json()


@st.cache_data(show_spinner=False, ttl=60)
def our_characters():
    return requests.get(f"{API}/characters", timeout=30).json()


@st.cache_data(show_spinner=False, ttl=600)
def picture(path, height):
    """A drawing of the API, reduced, ready to be put in the page."""
    im = Image.open(io.BytesIO(requests.get(f"{API}{path}", timeout=30).content)).convert("RGBA")
    im = im.crop(im.getbbox())                               # no empty border: the feet are on the ground
    return as_url(im.resize((round(im.width * height / im.height), height), Image.LANCZOS))


def as_url(im):
    out = io.BytesIO()
    im.save(out, "WEBP", quality=88)
    return "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode()


@st.cache_data(show_spinner=False, ttl=600)
def walk_sheet(character_id, height):
    """8 drawings of the walk side by side: (image, width of one)."""
    get = lambda i: requests.get(f"{API}/drawings/{character_id}/moves/walk_{i:02d}.png", timeout=30)   # noqa: E731
    steps = range(1, 17, 2) if get(16).ok else range(1, 9)              # a walk has 16 or 8 drawings
    frames = [Image.open(io.BytesIO(get(i).content)).convert("RGBA") for i in steps]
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
    places = {3: (30, 54, 79)}.get(len(people), [22 + 66 * i / max(1, len(people) - 1) for i in range(len(people))])
    for i, (p, place) in enumerate(zip(people, places)):
        start, place = "112%" if i >= (len(people) + 1) // 2 else f"{-12 - 14 * i}%", f"{place:.0f}%"
        h = round((178 if p["age"] == "child" else 235) * (1 if len(people) < 4 else .86))
        sheet, wide = walk_sheet(p["id"], h)
        actors += (
            f'<div class="actor" style="--h:{h}px;--from:{start};--to:{place}"><span class="hello">{HELLO.get(p["id"], p["name_ar"])}</span>'
            f'<div class="walk" style="width:{wide}px;height:{h}px;margin-left:-{wide // 2}px;--sheet:-{wide * 8}px;'
            f'background:url({sheet}) 0 0 / {wide * 8}px {h}px no-repeat;{"transform:scaleX(-1);" if start == "112%" else ""}"></div>'
            f'<img class="pose" src="{picture(p["image"], h)}" alt="{p["name_ar"]}">'
            f'<img class="talk" src="{picture("/drawings/" + p["id"] + "/moves/talk.png", h)}" alt=""></div>')
    stage(f'<h1>Hikaya AI</h1><p class="say">{(t("أعطنا فكرة، وشخصياتنا تمثّلها بالدارجة."))}</p>{actors}')


@st.cache_data(show_spinner=False, max_entries=2)
def film_bytes(project_id, version):                       # version: a new render is loaded again
    return requests.get(f"{API}/projects/{project_id}/video", timeout=300).content


def simple_error(message: str) -> str:
    if "Voice" in message or "speech" in message.lower() or "connect" in message.lower():
        return t("لم نتمكن من تسجيل الأصوات. تحقق من الإنترنت ثم حاول مرة أخرى.")
    return t("لم نتمكن من إنشاء الفيلم. حاول مرة أخرى، أو جرّب الحكاية النموذجية.")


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


PHASES = [t("الإخراج"), t("الأصوات بالدارجة"), t("التحريك"), t("الفيلم النهائي")]


@st.fragment(run_every=1.5)
def follow_job(job_id, steps):
    """The progress of the film. Only this part of the page is redrawn, every 1.5 s, until the end."""
    try:
        r = requests.get(f"{API}/jobs/{job_id}", timeout=30)
    except requests.RequestException:
        st.error(t("البرنامج توقف عن الإجابة. أعد تشغيل الواجهة."))
        return
    if r.status_code == 404:                               # the API was restarted: the job is lost
        st.warning(t("توقف إنشاء هذا الفيلم. اضغط على « فيلم جديد » للبدء من جديد."))
        return
    job = r.json()
    if job["status"] == "done":
        del st.query_params["job"]
        st.rerun()                                         # the whole page: it now shows the film
    if job["status"] == "error":
        st.error(simple_error(job["error"]))
        with st.expander(t("التفاصيل التقنية")):
            st.code(job["error"])
        return
    if job["status"] == "queued":
        st.info(t("هناك فيلم آخر قيد الإنشاء. عدد الأفلام قبلك: {n}. فيلمك سيبدأ وحده.", job["ahead"]))
        return
    now, share = phase(job, steps), min(job["progress"], 1.0)
    before = st.session_state.get("walked", {}).get(job_id, 0)
    st.session_state.walked = {job_id: share}
    sheet, wide = walk_sheet("hdidan", 170)
    stage(f'<span class="percent">{share * 100:.0f} %</span>'
          f'<div class="road" style="--a:calc({before:.3f} * (100% - {wide}px));--b:calc({share:.3f} * (100% - {wide}px))">'
          f'<div style="width:{wide}px;height:170px;--sheet:-{wide * 8}px;background:url({sheet}) 0 0 / {wide * 8}px 170px no-repeat"></div></div>',
          small=True)
    st.markdown('<div class="steps">' + "".join(f'<div class="{"done" if i < now else "now" if i == now else ""}">{t(n)}</div>'
                                                for i, n in enumerate(PHASES)) + "</div>", unsafe_allow_html=True)
    place = re.search(r"(scene|line) (\d+)/(\d+)", job["message"])
    ready = re.search(r"\(Gemini\): (\d+)/(\d+)", job["message"])
    if place:
        st.caption(t("المشهد {n} من {m}" if place[1] == "scene" else "الجملة {n} من {m}", place[2], place[3]))
    elif ready:
        st.caption(t("‏Gemini يسجل جميع الأصوات في نفس الوقت: {n} من {m}", ready[1], ready[2]))


def storyboard(report, starts):
    """The choices of the director agent, scene by scene. A click plays the film from that scene."""
    st.subheader(t("الفيلم مشهداً بمشهد"))
    child = {p["id"] for p in our_characters() if p["age"] == "child"}
    for row in range(0, len(report["scenes"]), 3):
        for column, e in zip(st.columns(3), report["scenes"][row:row + 3]):
            final = e["final"]
            actors = "".join(f'<img class="{"child" if k in child else ""}" src="{picture(f"/drawings/{k}/moves/{v}.png", 200)}" alt="">'
                             for k, v in final["poses"].items() if v in POSES)
            with column:
                st.markdown(f'<div class="shot" style="background-image:url({picture("/decors/" + final["decor"] + ".png", 260)})">'
                            f'<b>{e["scene"]}</b><i>{t(EMOTIONS.get(final["emotion"], final["emotion"]))}</i>{actors}</div>'
                            f'<div class="said">{html.escape(e["text"])}</div>', unsafe_allow_html=True)
                start = starts.get(str(e["scene"]))
                if start is not None and st.button(t("شاهد هذا المشهد"), key=f"scene_{e['scene']}", width="stretch"):
                    st.session_state.start = start
                    st.rerun()


def show_decisions(report):
    s = report["summary"]
    if report["model"]:
        a, b, c = st.columns(3)
        a.metric(t("مقبولة من أول مرة"), s["model_first_try"])
        b.metric(t("مصححة بعد المراقبة"), s["model_corrected"])
        c.metric(t("بالقواعد الاحتياطية"), s["rules"])
        st.caption(t("النموذج: {n}. الكود ديالنا يراقب كل جواب.", report["model"]))
    else:
        st.caption(t("هذا الفيلم أخرجته قواعدنا، بدون نموذج لغوي."))
    rows = []
    for e in report["scenes"]:
        final = e["final"]
        rows.append({t("المشهد"): e["scene"], t("الديكور"): t(DECORS.get(final["decor"], final["decor"])),
                     t("الوضعيات"): t("، ").join(f"{names_of(k)} : {t(POSES.get(v, v))}" for k, v in final["poses"].items()),
                     t("الإحساس"): t(EMOTIONS.get(final["emotion"], final["emotion"])), t("القرار من"): t(SOURCES.get(e["source"], e["source"])),
                     t("تصحيح الكود"): " ".join(p for a in e["attempts"] for p in a["problems"]) or t("لا شيء"),
                     t("النص"): e["text"]})
    st.dataframe(rows, hide_index=True, width="stretch")


def names_of(character_id):
    return next((shown(p) for p in our_characters() if p["id"] == character_id), character_id)


def show_project(project_id):
    info = call("GET", f"/projects/{project_id}")
    if info.get("video"):
        st.subheader((info.get("scenes") or {}).get("title_darija") or (info.get("director") or {}).get("title") or t("الفيلم"))
        data = film_bytes(project_id, info["video_version"])
        start = st.session_state.pop("start", None)
        st.video(data, start_time=start or 1, autoplay=start is not None)      # 1: after the fade from black
        st.download_button(t("تحميل الفيلم"), data, file_name=f"hikaya_{project_id}.mp4", mime="video/mp4",
                           type="primary")
    if info.get("voice_engine"):
        st.caption(t("الأصوات: Gemini") if info["voice_engine"] == "gemini" else t("أصوات احتياطية (edge-tts): لم يكن Gemini متاحاً."))
    if info.get("director"):
        storyboard(info["director"], info.get("scene_starts") or {})
        with st.expander(t("قرارات الوكيل المخرج بالتفصيل")):
            show_decisions(info["director"])


def ask_roles(check, people) -> dict:
    """The tale has characters without a drawing: who plays them?"""
    ids = {shown(p): p["id"] for p in people}
    written = [n for n in st.session_state.get("casting", {}) if n in st.session_state.tale]          # chosen by the writer
    others = written + [n for n in check["others"] if not any(n in w or w in n for w in written)]
    with st.expander(t("هل تنقص شخصية؟")):
        extra = st.text_input("اكتب اسمها كما هو في الحكاية").strip()
    if extra and extra not in others:
        others.append(extra)
    if not others:
        return {}
    st.warning(t("شخصيات بدون رسم: {n}. اختر من يلعب كل دور.", "، ".join(others)))
    suggested = {**check["suggested"], **st.session_state.get("casting", {})}      # the writer's own casting wins
    roles = {}
    for name in others:
        guess = next((p for p in people if p["id"] == suggested.get(name)), None)
        options = [t(NOBODY)] + list(ids)
        choice = st.selectbox(t("من يلعب دور « {n} »؟", name), options, index=options.index(shown(guess)) if guess else 0,
                              key=f"role_{name}")
        if choice != t(NOBODY):
            roles[name] = ids[choice]
            if ids[choice] in check["known"]:
                st.caption(t("{n} يلعب دوره الأصلي أيضاً: سيكون للشخصيتين نفس الرسم.", choice))
    return roles


# ------------------------------------------------------------------ the page



def change_language():
    st.session_state.lang = "fr" if st.session_state.lang == "ar" else "ar"
    st.query_params["lang"] = st.session_state.lang
    for key in [k for k in st.session_state if k in ("actors", "size") or str(k).startswith("role_")]:
        del st.session_state[key]


if LANG == "fr":
    st.query_params["lang"] = "fr"
st.button("Français" if LANG == "ar" else "العربية", key="language", icon=":material/language:", on_click=change_language)
params = st.query_params                                   # kept in the address: a page refresh loses nothing
with st.sidebar:
    st.header(t("أفلامك") if PUBLIC else t("الأفلام السابقة"))
    mine = st.session_state.setdefault("mine", [])
    films = [p for p in call("GET", "/projects") if p["video"] and (not PUBLIC or p["project_id"] in mine)]
    for p in films:
        if st.button(f"{p['title']}  \n{p['created']}", key=p["project_id"], width="stretch"):
            params.clear()
            params["project"] = p["project_id"]
            st.rerun()
    if not films:
        st.caption(t("لا يوجد أي فيلم الآن."))
    if PUBLIC:
        st.caption(t("حمّل فيلمك: الموقع لا يحتفظ به للأبد."))
    else:
        with st.expander(t("استيراد فيلم من Colab")):
            film = st.file_uploader(t("الفيلم (Hikaya_film.mp4)"), type="mp4")
            report = st.file_uploader(t("القرارات (director_report.json)"), type="json")
            if st.button(t("استيراد"), disabled=not (film and report)):
                try:
                    decisions = json.loads(report.getvalue().decode("utf-8"))
                except ValueError:
                    st.error(t("هذا الملف ليس director_report.json."))
                    st.stop()
                new = call("POST", "/import", data=film.getvalue())["project_id"]
                call("POST", f"/import/{new}/report", json=decisions)
                params.clear()
                params["project"] = new
                st.rerun()

if params.get("project"):                                  # an old address: the site restarted and lost this film
    try:
        lost = requests.get(f"{API}/projects/{params['project']}", timeout=60).status_code == 404
    except requests.RequestException:
        lost = False                                       # the calls below show the message
    if lost:
        params.clear()
        st.session_state.lost = True
        st.rerun()
if st.session_state.pop("lost", False):
    st.info(t("هذا الفيلم لم يعد موجوداً: الموقع أعاد التشغيل. يمكنك إنشاء فيلم جديد."))

if params.get("job"):                                      # a film is being made: show only that
    follow_job(params["job"], call("GET", "/")["steps"])
elif params.get("project"):
    show_project(params["project"])

if params.get("project"):
    if st.button(t("فيلم جديد")):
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
    st.session_state.tale, st.session_state.mode = st.session_state.pop("written"), "حكاية كاملة"
    st.session_state.just_written = True
mode = st.segmented_control(t("البداية"), ["فكرة", "حكاية كاملة"], format_func=t, default=None if "mode" in st.session_state else "فكرة",
                            key="mode", label_visibility="collapsed") or "فكرة"

if mode == "فكرة":
    def take_idea():
        if st.session_state.chip:
            st.session_state.idea = IDEAS[st.session_state.chip]
    idea = st.text_area(t("احكِ الفكرة في جملة أو جملتين"), height=120, key="idea",
                        placeholder="حديدان ضاع ليه الطربوش فالسوق...")
    st.pills(t("ليست لديك فكرة؟ جرّب"), list(IDEAS), key="chip", format_func=t, on_change=take_idea)
    actors = st.pills(t("الممثلون (يمكنهم لعب دور آخر: سلطان، صياد، غولة…)"), [shown(p) for p in people], selection_mode="multi", default=[shown(p) for p in people])
    size = st.pills(t("مدة الفيلم"), list(SIZES), default="حوالي 30 ثانية", format_func=t)
    left, right = st.columns(2)
    direct = left.button(t("إنشاء الفيلم"), type="primary", key="from_idea", width="stretch")
    write = right.button(t("قراءة الحكاية أولاً"), width="stretch", help=t("الوكيل يكتب الحكاية، تصححها أنت، ثم تنشئ الفيلم."))
    if direct or write:
        if len(idea.strip()) < 5:
            st.error(t("اكتب فكرتك أولاً."))
        elif not actors:
            st.error(t("اختر شخصية واحدة على الأقل."))
        else:
            with st.spinner(t("الوكيل يكتب الحكاية بالدارجة…")):
                written = call("POST", "/write", timeout=300, json={
                    "idea": f"{idea}\nActors you can use: {', '.join(actors)}.", "scenes": SIZES.get(size, 3)})
            if direct:
                start_film(written["tale"], written["casting"])
            st.session_state.written, st.session_state.casting = written["tale"], written["casting"]
            st.rerun()
    st.stop()

if st.session_state.pop("just_written", False):
    st.success(t("الحكاية جاهزة. صححها إن أردت، ثم أنشئ الفيلم."))
else:
    st.caption(t("الصق حكايتك بالدارجة. لن نغيّر فيها أي كلمة."))
if st.button(t("مثال")):
    st.session_state.tale = SAMPLE.read_text(encoding="utf-8")
tale = st.text_area(t("الحكاية بالدارجة المغربية"), height=300, key="tale",
                    help=(t("السطر الأول يمكن أن يكون العنوان. سطر فارغ يفصل بين مشهدين. ضع الكلام بين علامتي تنصيص، بعد اسم المتكلم.")))
st.button(t("مراقبة الحكاية"))                             # any click sends the text: the check is just below

if tale.strip():
    check = call("POST", "/check", json={"tale": tale})
    st.subheader(t("المراقبة"))
    a, b, c = st.columns(3)
    a.metric(t("عدد الحروف"), check["characters"])
    b.metric(t("المشاهد"), check["scenes"])
    c.metric(t("الشخصيات المعروفة"), len(check["known"]))
    if check["known"]:
        st.write(t("تعرّفنا على: ") + t("، ").join(names_of(k) for k in check["known"]) + ".")
    roles = ask_roles(check, people)
    problems = call("POST", "/check", json={"tale": tale, "casting": roles})["problems"]
    for p in problems:
        st.error(t(p))
    if not problems:
        st.success(t("الحكاية جاهزة."))
    if st.button(t("إنشاء الفيلم بهذه الحكاية"), type="primary", disabled=bool(problems)):
        start_film(tale, roles)
