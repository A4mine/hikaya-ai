"""
pipeline.py - The ORCHESTRATOR. Runs the steps in order and saves every result
in outputs/<project_id>/ so a step can be re-run alone and nothing is generated twice.
"""
import shutil
import uuid
from pathlib import Path

import config
from agent.characters import build_bible
from agent.director_agent import direct
from agent.story_agent import write_scenes
from generation.images import generate_references, generate_scene_images
from generation.user_characters import apply_user_characters
from generation.voices import generate_scene_voices
from render.assemble import render
from utils import load_json, save_json

STEPS = ["characters", "story", "direct", "references", "images", "voices", "render"]
WEIGHTS = {"characters": 1, "story": 1, "direct": 15, "voices": 15, "render": 60}


def active_steps() -> list:
    """The steps really used: the cut-out film needs no generated picture, the SDXL film no director."""
    skipped = ("references", "images") if config.ANIMATION == "cutout" else ("direct",)
    return [s for s in STEPS if s not in skipped]


def new_project(tale: str, casting: dict = None) -> str:
    """casting: who plays the characters we have no drawing for, {"name in the tale": character id}."""
    project_id = uuid.uuid4().hex[:8]
    (config.project_dir(project_id) / "tale.txt").write_text(tale.strip(), encoding="utf-8")
    if casting:
        save_json(casting, config.OUTPUTS / project_id / "casting.json")
    return project_id


def _silent(fraction, message):
    pass


def run_step(project_id: str, step: str, progress=None, force: bool = False):
    """Run ONE step. force=True regenerates the LLM steps even if they already exist."""
    progress = progress or _silent
    folder = config.project_dir(project_id)
    tale = (folder / "tale.txt").read_text(encoding="utf-8")

    if step == "characters":
        if force or not (folder / "characters.json").exists():
            progress(0.1, "Designing the characters")
            casting = load_json(folder / "casting.json") if (folder / "casting.json").exists() else None
            save_json(build_bible(tale, casting), folder / "characters.json")
    elif step == "story":
        if force or not (folder / "scenes.json").exists():
            progress(0.02, "Planning the scenes")
            story = write_scenes(tale, load_json(folder / "characters.json"), progress=progress)
            save_json(story.pop("review_report"), folder / "review_report.json")   # what our reviewer did
            save_json(story, folder / "scenes.json")
    elif step not in active_steps():
        progress(1.0, f"Step '{step}' not needed for the '{config.ANIMATION}' film")
        return
    elif step == "direct":
        if force or not (folder / "director_report.json").exists():
            progress(0.02, "Director agent: decor, poses, emotion")
            story = load_json(folder / "scenes.json")
            report = direct(story["scenes"], load_json(folder / "characters.json"), progress)
            save_json({"title": story.get("title_darija", ""), **report}, folder / "director_report.json")
    elif step == "references":
        apply_user_characters(folder)            # our drawings first; the rest is generated
        generate_references(load_json(folder / "characters.json"), folder, progress)
    elif step == "images":
        generate_scene_images(load_json(folder / "scenes.json")["scenes"],
                              load_json(folder / "characters.json"), folder, progress)
    elif step == "voices":
        report = folder / "director_report.json"
        emotions = ({e["scene"]: e["final"]["emotion"] for e in load_json(report)["scenes"]} if report.exists() else {})
        manifest = generate_scene_voices(load_json(folder / "scenes.json")["scenes"],
                                         load_json(folder / "characters.json"), folder, progress, emotions)
        save_json(manifest, folder / "voices.json")
    elif step == "render":
        if config.ANIMATION == "cutout":
            from generation.cutout.render import render_film
            return str(render_film(folder, progress=progress))
        return str(render(folder, progress))
    else:
        raise ValueError(f"Unknown step '{step}'. Steps: {STEPS}")
    progress(1.0, f"Step '{step}' done")


def run_all(project_id: str, progress=None):
    """Run the full pipeline. The overall progress follows the usual duration of each step (WEIGHTS)."""
    progress = progress or _silent
    result = None
    steps = active_steps()
    total = sum(WEIGHTS.get(s, 5) for s in steps)
    for i, step in enumerate(steps):
        before = sum(WEIGHTS.get(s, 5) for s in steps[:i])

        def step_progress(fraction, message, i=i, before=before, weight=WEIGHTS.get(step, 5)):
            progress((before + fraction * weight) / total, f"[{i + 1}/{len(steps)}] {message}")
        result = run_step(project_id, step, step_progress)
    if config.FILMS_COPY and result:                     # Colab: also keep the film on Google Drive
        Path(config.FILMS_COPY).mkdir(parents=True, exist_ok=True)
        shutil.copy(result, Path(config.FILMS_COPY) / f"hikaya_{project_id}.mp4")
    progress(1.0, "Your cartoon is ready")
    return result


def status(project_id: str) -> dict:
    """Which steps are finished for this project (used by the API and the UI)."""
    folder = config.OUTPUTS / project_id
    if not (folder / "tale.txt").exists():
        return {}

    def read(name):
        return load_json(folder / name) if (folder / name).exists() else None

    chars, scenes, director = read("characters.json"), read("scenes.json"), read("director_report.json")
    video = next((n for n in ("final_cutout.mp4", "final_subtitled.mp4", "final.mp4") if (folder / n).exists()), None)
    starts, t = {}, 3.0                                      # when each scene starts in the film (after the title card)
    for scene in (read("cutout_plan.json") or []) if video == "final_cutout.mp4" else []:
        starts[scene["scene"]], t = round(t, 1), t + scene["duration"]
    finished = {
        "characters": bool(chars),
        "story": bool(scenes),
        "direct": bool(director),
        "references": bool(chars) and all((folder / "references" / f"{c['id']}.png").exists() for c in chars["characters"]),
        "images": bool(scenes) and all((folder / "images" / f"scene_{s['id']:02d}.png").exists() for s in scenes["scenes"]),
        "voices": (folder / "voices.json").exists(),
        "render": bool(video)}
    return {"project_id": project_id, "steps": active_steps(), "steps_done": [s for s in active_steps() if finished[s]],
            "characters": chars, "scenes": scenes, "director": director, "video": video, "scene_starts": starts,
            "video_version": (folder / video).stat().st_mtime if video else None}
