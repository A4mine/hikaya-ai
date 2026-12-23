"""tools/make_zip.py - makes LIVRABLES/hikaya-ai-final.zip: the project to put in MyDrive/hikaya-ai (no .env, no outputs)."""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = [".streamlit", "agent", "api", "assets", "docs", "generation", "notebooks", "render", "stories", "tests", "tools", "ui"]
FILES = ["config.py", "pipeline.py", "utils.py", "run_cli.py", "start_interface.py", "requirements.txt", "README.md", "COLAB_GUIDE.md",
         ".env.example", ".gitignore", "Dockerfile", "start.sh", "lancer_interface.bat", "lancer_film.bat"]

out = ROOT / "LIVRABLES" / "hikaya-ai-final.zip"
out.parent.mkdir(exist_ok=True)
paths = [ROOT / f for f in FILES] + [p for d in FOLDERS for p in sorted((ROOT / d).rglob("*")) if p.is_file()]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in paths:
        if p.exists() and "__pycache__" not in p.parts:
            z.write(p, "hikaya-ai/" + p.relative_to(ROOT).as_posix())
print(f"{out}  {out.stat().st_size / 1e6:.1f} MB")
