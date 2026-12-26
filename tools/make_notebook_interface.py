"""tools/make_notebook_interface.py - writes notebooks/Hikaya_Interface_Colab.ipynb:
our interface INSIDE a Colab notebook, the whole work (Atlas-Chat on the GPU, voices, animation) done by Colab."""
import json
from pathlib import Path

CELLS = []
md = lambda text: CELLS.append({"cell_type": "markdown", "metadata": {}, "source": text.strip().splitlines(True)})  # noqa: E731
code = lambda text: CELLS.append({"cell_type": "code", "metadata": {"cellView": "form"}, "execution_count": None, "outputs": [],  # noqa: E731
                                  "source": text.strip().splitlines(True)})

md("""
# Hikaya AI : الواجهة على Google Colab
نفس الواجهة، ولكن الخدمة كاملة كتدار فكولاب: Atlas-Chat-9B على الـGPU، الأصوات، والتحريك.

**قبل ما تبدا (مرة وحدة):** برك على 🔑 (Secrets) فاليسار، زيد `GEMINI_API_KEY` وحط المفتاح ديالك، وشعّل *Notebook access*.

ومن بعد: شعّل الخانة 1، تسنى حتى يبان « واجد »، وشعّل الخانة 2.
""")
code("""
#@title 1. التوجاد (الكود، Ollama، Atlas-Chat-9B)
import os, shutil, subprocess, sys, time
assert shutil.which('nvidia-smi'), 'ما كاينش GPU: Runtime > Change runtime type > T4 GPU'
from google.colab import drive, userdata
drive.mount('/content/drive')
DRIVE = '/content/drive/MyDrive/hikaya-ai'
os.chdir('/content')
if not os.path.exists('hikaya-interface'):
    !git clone -q https://github.com/A4mine/hikaya-ai.git hikaya-interface
os.chdir('/content/hikaya-interface')
!git pull -q
!pip install -q -r requirements.txt
if not shutil.which('ollama'):
    !apt-get -qq install -y zstd > /dev/null
    !curl -fsSL https://ollama.com/install.sh | sh > /dev/null 2>&1
os.environ.update({
    'ANIMATION': 'cutout', 'TTS_BACKEND': 'auto', 'DIRECTOR': 'llm', 'LLM_PROVIDER': 'local', 'RENDER_WORKERS': '2',
    'OLLAMA_URL': 'http://127.0.0.1:11434', 'LOCAL_MODEL': 'atlas-chat-9b', 'MODELS_DIR': f'{DRIVE}/models',
    'GGUF_URL': 'https://huggingface.co/mradermacher/Atlas-Chat-9B-GGUF/resolve/main/Atlas-Chat-9B.Q4_K_M.gguf',
    'FILMS_COPY': f'{DRIVE}/films', 'PYTHONUNBUFFERED': '1', 'OLLAMA_KEEP_ALIVE': '60m'})
for name in ('GEMINI_API_KEY', 'Gemini:', 'Gemini'):          # the names the secret may have
    try:
        os.environ['GEMINI_API_KEY'] = userdata.get(name).strip()
        print('Gemini: OK')
        break
    except Exception:
        pass
else:
    print('بلا مفتاح Gemini: Atlas-Chat كيكتب القصة، والأصوات ديال edge-tts')
if not globals().get('ollama') or ollama.poll() is not None:
    ollama = subprocess.Popen(['ollama', 'serve'], stdout=open('/content/ollama.log', 'w'), stderr=subprocess.STDOUT, start_new_session=True)
    time.sleep(8)
if 'atlas-chat-9b' not in subprocess.run(['ollama', 'list'], capture_output=True, text=True).stdout:
    !python -c "from agent.llm import install_model; install_model()"
print('Atlas-Chat كيدخل للـGPU (أول مرة كتاخد 3 دقايق تقريبا)...')
!python -c "from agent.llm import ask_text; ask_text('Answer in one word.', 'Hello')"
print('واجد. دابا شعّل الخانة 2.')
""")
code("""
#@title 2. الواجهة
import requests
from google.colab import output
if globals().get('site') and site.poll() is None:
    site.send_signal(2); site.wait()          # like Ctrl+C: also stops the API and Streamlit
site = subprocess.Popen([sys.executable, 'start_interface.py', '--colab'], stdout=open('/content/site.log', 'w'), stderr=subprocess.STDOUT)
for _ in range(90):
    try:
        requests.get('http://127.0.0.1:8501', timeout=2); break
    except requests.RequestException:
        time.sleep(1)
else:
    print(open('/content/site.log').read()[-2000:])
output.serve_kernel_port_as_iframe(8501, height=900)
""")

path = Path(__file__).resolve().parents[1] / "notebooks" / "Hikaya_Interface_Colab.ipynb"
for i, cell in enumerate(CELLS):
    cell["id"] = f"ui{i:02d}"
path.write_text(json.dumps({"cells": CELLS, "metadata": {
    "accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
    "kernelspec": {"name": "python3", "display_name": "Python 3"}, "language_info": {"name": "python"}},
    "nbformat": 4, "nbformat_minor": 5}, ensure_ascii=False, indent=1), encoding="utf-8")
print("Written:", path)
