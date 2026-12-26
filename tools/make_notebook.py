"""tools/make_notebook.py - writes notebooks/Hikaya_Colab_Final.ipynb (short cells that only call our scripts)."""
import json
from pathlib import Path

REPO = 'https://github.com/A4mine/hikaya-ai.git'
CELLS = []
md = lambda text: CELLS.append({"cell_type": "markdown", "metadata": {}, "source": text.strip().splitlines(True)})  # noqa: E731
code = lambda text: CELLS.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],  # noqa: E731
                                  "source": text.strip().splitlines(True)})

md("""
# Hikaya AI : الفيلم الكامل على Colab
الحكاية بالدارجة ← الـagent المخرج (Atlas-Chat-9B) ← الأصوات ← الفيلم.

**قبل ما تبدا:** Runtime ← Change runtime type ← **T4 GPU** ← Save. ومن بعد خدّم الخانات وحدة بوحدة، بالترتيب.
""")
md("## 1. الـGPU\nخاص يبان `Tesla T4`.")
code("!nvidia-smi --query-gpu=name,memory.total --format=csv")
md("## 2. Google Drive والكود\nالكود كيجي من GitHub (آخر نسخة). Drive كيتستعمل للموديل وباش يتحفظ الفيلم. ملي يطلب الإذن، قبل.")
code("""
from google.colab import drive
drive.mount('/content/drive')
import os, shutil
DRIVE = '/content/drive/MyDrive/hikaya-ai'
os.chdir('/content')
shutil.rmtree('/content/hikaya-ai', ignore_errors=True)
os.makedirs(DRIVE, exist_ok=True)
!git clone -q __REPO__ /content/hikaya-ai
os.chdir('/content/hikaya-ai')
print(sorted(os.listdir('.')))
""".replace("__REPO__", REPO))
md("## 3. المكتبات ديال المشروع")
code("!pip install -q -r requirements.txt")
md("## 4. Ollama\nالبرنامج اللي كيخدّم الموديل على الـGPU. خاص يبان `Ollama is running`.")
code("""
!apt-get -qq install -y zstd > /dev/null
!curl -fsSL https://ollama.com/install.sh | sh > /dev/null 2>&1
import subprocess, time, requests
def start_ollama():
    '''Starts Ollama if it does not answer. It has its own session: the stop button does not close it.'''
    for i in range(60):
        try:
            return requests.get('http://127.0.0.1:11434', timeout=2).text
        except requests.RequestException:
            if i == 0:
                subprocess.Popen(['ollama', 'serve'], stdout=open('/content/ollama.log', 'a'), stderr=subprocess.STDOUT, start_new_session=True)
            time.sleep(1)
    raise RuntimeError('Ollama ne démarre pas : voir /content/ollama.log')
print(start_ollama())
""")
md("""
## 5. الموديل Atlas-Chat-9B
كيتقرا من `MyDrive/hikaya-ai/models` (5.8 Go)، وإلى ما كانش تما كيتيليشارجا. كياخد شوية ديال الدقايق.
""")
code("""
os.environ.update({
    'ANIMATION': 'cutout', 'TTS_BACKEND': 'auto', 'DIRECTOR': 'llm', 'LLM_PROVIDER': 'local',
    'OLLAMA_URL': 'http://127.0.0.1:11434', 'LOCAL_MODEL': 'atlas-chat-9b', 'MODELS_DIR': f'{DRIVE}/models',
    'GGUF_URL': 'https://huggingface.co/mradermacher/Atlas-Chat-9B-GGUF/resolve/main/Atlas-Chat-9B.Q4_K_M.gguf',
    'PYTHONUNBUFFERED': '1'})
start_ollama()
!python -c "from agent.llm import install_model; install_model()"
!ollama list
assert 'atlas-chat-9b' in subprocess.run(['ollama', 'list'], capture_output=True, text=True).stdout, 'Modèle absent : relancer cette cellule'
""")
md("""
## 6. الـagent: الشخصيات، المشاهد، والمخرج
لكل مشهد، الموديل كيختار الديكور، الوضعيات والإحساس. الكود ديالنا كيراقب، كيعاود يسول، ومن بعد جوج محاولات خاسرين كيخدمو القواعد.
""")
code("""
start_ollama()
STORY = 'stories/hdidan_khobz.txt'
!python run_cli.py {STORY} --agent-only
PROJECT = max(os.listdir('outputs'), key=lambda d: os.path.getmtime(f'outputs/{d}/tale.txt'))
print('Projet :', PROJECT)
""")
md("## 7. الجدول ديال القرارات\n`model` = من المحاولة اللولة، `model_corrected` = تصلح من بعد الملاحظات ديال الكود، `rules` = القواعد.")
code("""
import json, pandas as pd
report = json.load(open(f'outputs/{PROJECT}/director_report.json', encoding='utf-8'))
print('Modèle :', report['model'], report['rules_only_reason'], '|', report['summary'])
pd.set_option('display.max_colwidth', 90)
display(pd.DataFrame([{'scène': e['scene'], 'décidé par': e['source'], **e['final'], 'règles': e['rules'],
                       'problèmes': [p for a in e['attempts'] for p in a['problems']], 'texte': e['text']}
                      for e in report['scenes']]))
""")
md("## 8. الأصوات بالدارجة (API: Gemini TTS)\nالمفتاح كيتقرا من Secrets. إلا ما كانش، ولا سالا الحد الفابور، الفيلم كامل كيستعمل edge-tts.")
code("""
from google.colab import userdata
for name in ('GEMINI_API_KEY', 'Gemini:', 'Gemini'):          # the names the secret may have
    try:
        os.environ['GEMINI_API_KEY'] = userdata.get(name).strip()
        break
    except Exception:
        pass
!python run_cli.py --project {PROJECT} --step voices
from IPython.display import Audio, display
display(Audio(f'outputs/{PROJECT}/voices/scene_01_00.mp3'))
""")
md("## 9. التحريك والمونتاج\nالكود ديالنا كيرسم كل صورة ديال الفيلم. ما كيحتاجش الـGPU.")
code("!python run_cli.py --project {PROJECT} --step render")
md("## 10. حفظ فالـDrive\nقبل الفرجة، باش ما يضيع والو.")
code("""
shutil.copytree(f'outputs/{PROJECT}', f'{DRIVE}/outputs/{PROJECT}', dirs_exist_ok=True)
shutil.copy(f'outputs/{PROJECT}/final_cutout.mp4', f'{DRIVE}/Hikaya_film.mp4')
shutil.copy(f'outputs/{PROJECT}/director_report.json', f'{DRIVE}/director_report.json')
print('MyDrive/hikaya-ai : Hikaya_film.mp4 + director_report.json')
""")
md("## 11. شوف الفيلم")
code("""
from IPython.display import Video
display(Video(f'outputs/{PROJECT}/final_cutout.mp4', embed=True, width=800))
""")
md("""
## 12. الواجهة برابط عمومي (اختياري)
هاد الخانة كتشعّل Ollama والـAPI والواجهة. كليكي على الرابط `https://....trycloudflare.com`، كيخدم حتى فالتيليفون.
الرابط كيبقى خدام ما دامت الخانة خدامة. باش توقفها: ■. كل فيلم كيتحفظ حتى فـ `MyDrive/hikaya-ai/films`.

باش تشعّل غير الواجهة: خدّم الخانات 2 و3 و4 و5، ومن بعد هادي.
""")
code("""
os.environ['FILMS_COPY'] = f'{DRIVE}/films'
!python start_interface.py --public
""")

path = Path(__file__).resolve().parents[1] / "notebooks" / "Hikaya_Colab_Final.ipynb"
for i, cell in enumerate(CELLS):
    cell["id"] = f"cell{i:02d}"
path.write_text(json.dumps({"cells": CELLS, "metadata": {
    "accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
    "kernelspec": {"name": "python3", "display_name": "Python 3"}, "language_info": {"name": "python"}},
    "nbformat": 4, "nbformat_minor": 5}, ensure_ascii=False, indent=1), encoding="utf-8")
print("Written:", path)
