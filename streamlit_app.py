"""
streamlit_app.py - The public web site (Streamlit Community Cloud starts this file).
One program there: it starts our API in the background (not visible from outside), then shows the same interface as on the PC.
The Gemini key is in the "Secrets" of the site, never in the code.
"""
import os
import runpy
import subprocess
import sys
import time
from pathlib import Path

import requests
import streamlit as st

ROOT = Path(__file__).resolve().parent
PORT = os.getenv("API_PORT", "8000")
API = f"http://127.0.0.1:{PORT}"


@st.cache_resource
def running() -> dict:
    return {}


@st.cache_resource(show_spinner="Ouverture du studio…", max_entries=1)
def start_api(version):
    """Once for all the visitors. A new version of the code (git push) starts it again."""
    old = running().pop("api", None)
    if old:
        old.kill()
        old.wait()
    env = {**os.environ, "ANIMATION": "cutout", "DIRECTOR": "rules", "TTS_BACKEND": "auto", "LLM_PROVIDER": "gemini",
           "RENDER_WORKERS": "2", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    try:
        env.update({k: str(v) for k, v in st.secrets.items() if isinstance(v, (str, int, float))})
    except FileNotFoundError:                              # no secrets: edge-tts voices, no tale from an idea
        pass
    api = subprocess.Popen([sys.executable, "-m", "uvicorn", "api.main:app", "--port", PORT, "--log-level", "warning"],
                           cwd=ROOT, env=env)
    running()["api"] = api
    for _ in range(90):
        try:
            requests.get(API, timeout=2)
            return api
        except requests.RequestException:
            if api.poll() is not None:
                break
            time.sleep(1)
    raise RuntimeError("The API did not start")


version = max(p.stat().st_mtime for folder in (".", "agent", "api", "generation", "generation/cutout") for p in (ROOT / folder).glob("*.py"))
if start_api(version).poll() is not None:                  # it stopped: start it again
    start_api.clear()
    start_api(version)
os.environ["API_URL"], os.environ["PUBLIC_SITE"] = API, "1"
runpy.run_path(str(ROOT / "ui" / "app.py"), run_name="__main__")
