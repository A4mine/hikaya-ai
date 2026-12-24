"""
api/main.py - YOUR API (FastAPI). Run:  uvicorn api.main:app --reload
Interactive documentation for the jury: http://localhost:8000/docs
"""
import re
from datetime import datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import config
import pipeline
from agent.darija_source import characters_in, is_darija, known_bible, other_characters, suggest_roles
from agent.segmenter import segment
from agent.tale_writer import write_tale
from api import jobs
from generation.user_characters import CHAR_DIR
from utils import load_json, save_json

app = FastAPI(
    title="Hikaya AI API",
    description="AI agent that turns a Moroccan tale into a 3-minute cartoon with Darija voices.",
    version="1.0.0",
)
app.mount("/files", StaticFiles(directory=config.OUTPUTS), name="files")   # images, mp3, mp4
app.mount("/drawings", StaticFiles(directory=CHAR_DIR), name="drawings")       # our drawn characters
app.mount("/decors", StaticFiles(directory=config.ASSETS / "decors"), name="decors")


class TaleIn(BaseModel):
    tale: str
    casting: dict[str, str] = {}          # {"name in the tale": "hdidan" | "lalla_zineb" | "si_bouchaib"}


class IdeaIn(BaseModel):
    idea: str
    scenes: int = 6


def _designs() -> dict:
    return {k: v for k, v in load_json(CHAR_DIR / "designs.json").items() if isinstance(v, dict)}


def _check(body: TaleIn) -> dict:
    """Everything the interface shows before the film is started. problems = [] means ready."""
    tale, designs, problems = body.tale.strip(), _designs(), []
    if len(tale) < 50:
        problems.append("الحكاية قصيرة جداً: 50 حرفاً على الأقل.")
    if len(tale) > config.MAX_TALE_CHARS:
        problems.append(f"الحكاية طويلة جداً: {config.MAX_TALE_CHARS} حرف على الأكثر.")
    if any(actor not in designs for actor in body.casting.values()):
        problems.append("أعطيت دوراً لشخصية غير موجودة.")
    if config.ANIMATION != "cutout":
        return {"problems": problems, "characters": len(tale), "scenes": config.TARGET_SCENES, "known": [], "others": [], "suggested": {}}
    if tale and not is_darija(tale):
        problems.append("يجب أن تكون الحكاية بالدارجة المغربية وبالحروف العربية.")
    playing = [c["id"] for c in known_bible(tale, designs, body.casting)["characters"]]
    if tale and not playing:
        problems.append("لا توجد أي شخصية مرسومة في هذه الحكاية. أعط دوراً واحداً على الأقل لإحدى شخصياتنا.")
    known = characters_in(tale, {"characters": [{"id": k, **v} for k, v in designs.items()]})
    others = other_characters(tale, designs)
    return {"problems": problems, "characters": len(tale),
            "scenes": len(segment(tale, config.TARGET_SCENES, by_paragraph=True)["chunks"]) if tale else 0,
            "known": known, "others": others, "suggested": suggest_roles(others, designs, known)}


def _require_valid(body: TaleIn):
    problems = _check(body)["problems"]
    if problems:
        raise HTTPException(400, " ".join(problems))


def _check_project(project_id: str):
    if not re.fullmatch(r"[0-9a-f]{8}", project_id) or not (config.OUTPUTS / project_id / "tale.txt").exists():
        raise HTTPException(404, "Project not found")


@app.get("/")
def health():
    return {"status": "ok", "animation": config.ANIMATION, "director": config.DIRECTOR, "steps": pipeline.active_steps()}


@app.get("/characters")
def our_characters():
    """The drawn characters who can play in a film."""
    return [{"id": k, "name": v["name"], "name_ar": v["name_ar"], "gender": v["gender"], "age": v.get("age", "adult"),
             "image": f"/drawings/{k}/moves/idle.png"} for k, v in _designs().items()]


@app.post("/check")
def check_tale(body: TaleIn):
    """Check a tale before the film: length, number of scenes, characters recognised, other characters."""
    return _check(body)


@app.post("/write")
def write_from_idea(body: IdeaIn):
    """A short idea -> a tale in Darija with our characters, ready for /check and /generate."""
    if not 5 <= len(body.idea.strip()) <= 1000:
        raise HTTPException(400, "اكتب فكرتك في جملة أو جملتين.")
    try:
        tale, casting = write_tale(body.idea, _designs(), max(3, min(body.scenes, 18)))
        return {"tale": tale, "casting": casting}
    except Exception as error:
        print(f"[api] /write: {error}")
        raise HTTPException(503, "لم نتمكن من كتابة الحكاية. حاول بعد دقيقة، أو اكتبها بنفسك.")


@app.post("/projects")
def create_project(body: TaleIn):
    """Save a tale and create an empty project."""
    _require_valid(body)
    return {"project_id": pipeline.new_project(body.tale, body.casting)}


@app.get("/projects")
def list_projects():
    """All the projects, the newest first."""
    folders = [p for p in config.OUTPUTS.iterdir() if (p / "tale.txt").exists()]
    folders.sort(key=lambda p: (p / "tale.txt").stat().st_mtime, reverse=True)
    return [{"project_id": p.name, "title": (p / "tale.txt").read_text(encoding="utf-8").strip().split("\n")[0][:60],
             "created": datetime.fromtimestamp((p / "tale.txt").stat().st_mtime).strftime("%d/%m %H:%M"),
             "video": (p / "final_cutout.mp4").exists()} for p in folders]


@app.post("/import")
async def import_film(request: Request):
    """Add a film made elsewhere (Google Colab). Body = the MP4 file. Then send its report to /import/{id}/report."""
    data = await request.body()
    if data[4:8] != b"ftyp":
        raise HTTPException(400, "يجب أن يكون الفيلم ملف MP4.")
    project_id = pipeline.new_project("فيلم من Colab")
    (config.OUTPUTS / project_id / "final_cutout.mp4").write_bytes(data)
    return {"project_id": project_id}


@app.post("/import/{project_id}/report")
def import_report(project_id: str, report: dict):
    """The director_report.json of an imported film: the decisions of Atlas-Chat."""
    _check_project(project_id)
    try:
        lines = [report.get("title") or "فيلم من Colab"] + [s["text"] for s in report["scenes"]]
        valid = all({"scene", "source", "final", "attempts"} <= set(s) for s in report["scenes"]) and "summary" in report
    except (KeyError, TypeError):
        valid = False
    if not valid:
        raise HTTPException(400, "هذا الملف ليس director_report.json.")
    folder = config.OUTPUTS / project_id
    save_json(report, folder / "director_report.json")
    (folder / "tale.txt").write_text("\n\n".join(lines), encoding="utf-8")
    return {"project_id": project_id}


@app.get("/projects/{project_id}")
def get_project(project_id: str):
    """Characters, scenes and the list of finished steps."""
    _check_project(project_id)
    voices = config.OUTPUTS / project_id / "voices.json"
    lines = [line for scene in load_json(voices) for line in scene["lines"]] if voices.exists() else []
    engine = ("gemini" if all((line.get("voice") or [""])[0] == "gemini" for line in lines) else "edge") if lines else None
    return {**pipeline.status(project_id), "voice_engine": engine}


@app.post("/projects/{project_id}/{step}")
def run_step(project_id: str, step: str):
    """Run ONE step: characters, story, direct, voices or render."""
    _check_project(project_id)
    if step not in pipeline.active_steps():
        raise HTTPException(400, f"Step must be one of {pipeline.active_steps()}")
    job_id = jobs.start(pipeline.run_step, project_id, step, force=True)
    return {"job_id": job_id, "project_id": project_id, "step": step}


@app.post("/generate")
def generate(body: TaleIn):
    """Run the WHOLE pipeline in the background. Poll /jobs/{job_id} for progress."""
    _require_valid(body)
    project_id = pipeline.new_project(body.tale, body.casting)
    return {"project_id": project_id, "job_id": jobs.start(pipeline.run_all, project_id)}


@app.get("/jobs/{job_id}")
def job_status(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@app.get("/projects/{project_id}/video")
def download_video(project_id: str):
    _check_project(project_id)
    info = pipeline.status(project_id)
    if not info.get("video"):
        raise HTTPException(404, "The video is not rendered yet")
    return FileResponse(config.OUTPUTS / project_id / info["video"], media_type="video/mp4",
                        filename=f"hikaya_{project_id}.mp4")
