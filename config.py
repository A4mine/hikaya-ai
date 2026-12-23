"""
config.py - Central settings for Hikaya AI.
Every value can be changed in the .env file without touching the code.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

OUTPUTS = ROOT / "outputs"      # every project is saved here
ASSETS = ROOT / "assets"        # your background music goes in assets/music
OUTPUTS.mkdir(exist_ok=True)
FILMS_COPY = os.getenv("FILMS_COPY", "")      # optional folder that receives a copy of every finished film
MAX_TALE_CHARS = int(os.getenv("MAX_TALE_CHARS", "6000"))

# ---------- LLM (story agent) ----------
# "local"  = OUR part: Atlas-Chat (Moroccan Darija model) running on our own machine with Ollama
# "gemini" / "groq" = online APIs, kept only for comparison in the report
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "local").lower()
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
LOCAL_MODEL = os.getenv("LOCAL_MODEL", "atlas-chat-2b")                 # its name inside Ollama
GGUF_URL = os.getenv("GGUF_URL", "https://huggingface.co/mradermacher/Atlas-Chat-2B-GGUF/resolve/main/Atlas-Chat-2B.Q4_K_M.gguf")
MODELS_DIR = Path(os.getenv("MODELS_DIR", str(ROOT / "models")))        # the downloaded model file (Colab: on Drive)
LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", "300"))           # seconds, CPU can be slow

# ---------- Our agent's review rules ----------
MAX_WORDS_PER_SCENE = int(os.getenv("MAX_WORDS_PER_SCENE", "22"))
REVIEW_TRIES = int(os.getenv("REVIEW_TRIES", "3"))           # write -> review -> fix, at most N times

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_WRITER_MODELS = [m.strip() for m in os.getenv(            # an idea -> a tale (agent/tale_writer.py), tried in order
    "GEMINI_WRITER_MODELS", "gemini-3.5-flash,gemini-3.5-flash-lite,gemini-3.8-flash").split(",") if m.strip()]
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# ---------- Director agent (cut-out film) ----------
# "auto"  = the model if Ollama has it, otherwise our rules      "llm" = the model (installs it if needed)
# "rules" = our rules only (backup plan: no model, no GPU)
DIRECTOR = os.getenv("DIRECTOR", "auto").lower()
DIRECTOR_TRIES = int(os.getenv("DIRECTOR_TRIES", "2"))       # failures before the rules decide

# ---------- Images ----------
# "sd" = OUR part: Stable Diffusion XL on our GPU (Colab)   "pollinations" = online API (not free anymore)
IMAGE_BACKEND = os.getenv("IMAGE_BACKEND", "pollinations").lower()
SD_MODEL = os.getenv("SD_MODEL", "stabilityai/stable-diffusion-xl-base-1.0")
SD_STEPS = int(os.getenv("SD_STEPS", "28"))
IP_ADAPTER_SCALE = float(os.getenv("IP_ADAPTER_SCALE", "0.55"))     # 0 = off, higher = closer to the reference
IMAGE_URL = os.getenv("IMAGE_URL", "https://image.pollinations.ai/prompt/{prompt}")
IMAGE_MODEL = os.getenv("IMAGE_MODEL", "flux")
POLLINATIONS_TOKEN = os.getenv("POLLINATIONS_TOKEN", "")    # optional, free
BASE_SEED = int(os.getenv("BASE_SEED", "1977"))

ART_STYLE = os.getenv("ART_STYLE", (
    "2D hand-drawn animated cartoon, children's storybook film, warm Moroccan colors, "
    "terracotta and majorelle blue, soft lighting, clean bold outlines, expressive faces, "
    "consistent character design, cinematic 16:9 frame, no text, no letters, no watermark"))

# ---------- Video ----------
WIDTH = int(os.getenv("WIDTH", "1280"))
HEIGHT = int(os.getenv("HEIGHT", "720"))
RENDER_WORKERS = int(os.getenv("RENDER_WORKERS", str(max(1, min(8, (os.cpu_count() or 2) - 1)))))   # programs drawing at once
FPS = int(os.getenv("FPS", "24"))
TARGET_SCENES = int(os.getenv("TARGET_SCENES", "18"))
MIN_SCENE_SECONDS = float(os.getenv("MIN_SCENE_SECONDS", "6"))
MUSIC_VOLUME = float(os.getenv("MUSIC_VOLUME", "0.12"))
BURN_SUBTITLES = os.getenv("BURN_SUBTITLES", "fr")          # "fr", "ar" or "none"

# ---------- Voices ----------
# "habibi" = OUR part: Habibi-TTS (open source, Moroccan model, voice cloning) - needs a GPU (Colab)
# "auto"   = Gemini TTS (API) if GEMINI_API_KEY is set, else edge-tts
# "edge"   = edge-tts, free Microsoft Moroccan voices - works on any PC
TTS_BACKEND = os.getenv("TTS_BACKEND", "auto").lower()
GEMINI_TTS_MODELS = [m.strip() for m in os.getenv(               # tried in order; free: 10 requests a day each
    "GEMINI_TTS_MODELS", "gemini-3.8-flash-tts,gemini-3.8-flash-lite-tts").split(",") if m.strip()]
GEMINI_TTS_WAIT = float(os.getenv("GEMINI_TTS_WAIT", "20"))         # seconds, + 1 s for 15 letters
HABIBI_MODEL = os.getenv("HABIBI_MODEL", "unified").lower()        # "unified" or "specialized"
ANIMATION = os.getenv("ANIMATION", "cutout").lower()   # "cutout" (our drawings, animated) or "sd" (SDXL stills)
ELEVEN_MODEL = os.getenv("ELEVEN_MODEL", "eleven_v4")                # or eleven_v3
NARRATOR_VOICE = os.getenv("NARRATOR_VOICE", "ar-MA-JamalNeural")
MALE_VOICE = os.getenv("MALE_VOICE", "ar-MA-JamalNeural")
FEMALE_VOICE = os.getenv("FEMALE_VOICE", "ar-MA-MounaNeural")


def project_dir(project_id: str) -> Path:
    """Return the folder of a project and create its sub-folders."""
    path = OUTPUTS / project_id
    for sub in ("references", "images", "videos", "voices"):
        (path / sub).mkdir(parents=True, exist_ok=True)
    return path
