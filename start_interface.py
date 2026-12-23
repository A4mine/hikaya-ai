"""
start_interface.py - Starts the API (FastAPI) and the interface (Streamlit) together.

  python start_interface.py            -> on this PC, opens the browser (lancer_interface.bat does this)
  python start_interface.py --public   -> on Google Colab: prints a public link (Cloudflare quick tunnel)
"""
import argparse
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OLLAMA = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
CLOUDFLARED = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"


def free_port(port: int) -> int:
    """The first free port from this one."""
    while True:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
        port += 1


def answers(url: str) -> bool:
    try:
        urllib.request.urlopen(url, timeout=2)
        return True
    except OSError:
        return False


def wait_for(url: str, process, seconds: int = 90):
    for _ in range(seconds):
        if process.poll() is not None:
            raise SystemExit(f"The program behind {url} stopped. Read the message above.")
        if answers(url):
            return
        time.sleep(1)
    raise SystemExit(f"{url} does not answer")


def open_tunnel(port: int):
    """A free public https link to our interface (Colab / Linux). Returns (process, link)."""
    binary = shutil.which("cloudflared") or str(ROOT / "cloudflared")
    if not Path(binary).exists():
        print("Téléchargement de cloudflared...")
        urllib.request.urlretrieve(CLOUDFLARED, binary)
        os.chmod(binary, 0o755)
    process = subprocess.Popen([binary, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
                               stderr=subprocess.PIPE, text=True)
    for line in process.stderr:
        found = re.search(r"https://[-a-z0-9]+\.trycloudflare\.com", line)
        if found:
            import threading
            threading.Thread(target=lambda: [None for _ in process.stderr], daemon=True).start()   # keep reading
            return process, found.group(0)
    raise SystemExit("cloudflared did not give a link. Run the cell again.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--public", action="store_true", help="give a public link (Colab)")
    parser.add_argument("--colab", action="store_true", help="shown inside a Colab notebook")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    api_port, ui_port = free_port(8000), free_port(8501)
    env = {**os.environ, "API_URL": f"http://127.0.0.1:{api_port}", "PYTHONIOENCODING": "utf-8"}
    processes = []
    try:
        if os.getenv("DIRECTOR") == "llm" and shutil.which("ollama") and not answers(OLLAMA):
            print("Démarrage d'Ollama...", flush=True)
            ollama = subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            processes.append(ollama)
            wait_for(OLLAMA, ollama)
        api = subprocess.Popen([sys.executable, "-m", "uvicorn", "api.main:app", "--port", str(api_port),
                                "--log-level", "warning"], cwd=ROOT, env=env)
        processes.append(api)
        wait_for(f"http://127.0.0.1:{api_port}/", api)
        command = [sys.executable, "-m", "streamlit", "run", "ui/app.py", "--server.port", str(ui_port),
                   "--server.address", "127.0.0.1", "--server.headless", "true", "--browser.gatherUsageStats", "false"]
        if args.public or args.colab:                   # the page is opened from another address than localhost
            command += ["--server.enableCORS", "false", "--server.enableXsrfProtection", "false"]
        ui = subprocess.Popen(command, cwd=ROOT, env=env)
        processes.append(ui)
        wait_for(f"http://127.0.0.1:{ui_port}/", ui)
        link = f"http://localhost:{ui_port}"
        if args.public:
            tunnel, link = open_tunnel(ui_port)
            processes.append(tunnel)
        elif not (args.no_browser or args.colab):
            webbrowser.open(link)
        print(f"\n=== Interface Hikaya AI : {link}\n=== API (documentation)  : http://localhost:{api_port}/docs"
              "\n=== Laissez cette fenêtre ouverte. Ctrl+C pour arrêter.\n", flush=True)
        while all(p.poll() is None for p in processes):
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for p in processes:
            p.terminate()


if __name__ == "__main__":
    main()
