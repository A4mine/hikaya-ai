"""
agent/llm.py - The connection to the language model.

Default ("local"): Atlas-Chat, an open model trained on Moroccan Darija (MBZUAI-Paris),
running on OUR machine through Ollama. Nothing is sent to an online API.
Ollama only serves the model on localhost:11434; the model runs on our CPU / GPU.

Kept for comparison only: "gemini" and "groq" (online APIs). Choose with LLM_PROVIDER in .env.
"""
import json
import re
import time

import requests

import config


def ask_json(system: str, user: str, retries: int = 3) -> dict:
    """Send instructions + content, always get back a Python dict (JSON)."""
    last_error = None
    for attempt in range(retries):
        try:
            return parse_json(_ask(system, user, want_json=True))
        except Exception as error:          # server busy, broken JSON...
            last_error = error
            print(f"[llm] attempt {attempt + 1} failed: {error}")
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"LLM failed after {retries} attempts: {last_error}")


def ask_text(system: str, user: str) -> str:
    """Same, but returns plain text."""
    return _ask(system, user, want_json=False).strip()


def _ask(system: str, user: str, want_json: bool) -> str:
    provider = config.LLM_PROVIDER
    if provider == "local":
        return _ask_local(system, user, want_json)
    if provider == "groq":
        return _ask_groq(system, user, want_json)
    if provider == "gemini":
        return _ask_gemini(system, user, want_json)
    raise ValueError(f"Unknown LLM_PROVIDER '{provider}' (use local, gemini or groq)")


# ---------------------------------------------------------------- local (our part)
def _ask_local(system: str, user: str, want_json: bool) -> str:
    """Atlas-Chat is based on Gemma 2, which has no 'system' role:
    the instructions are placed at the top of the user message."""
    body = {
        "model": config.LOCAL_MODEL,
        "messages": [{"role": "user", "content": f"{system.strip()}\n\n{user.strip()}"}],
        "stream": False,
        # num_predict caps the answer length: in JSON mode a small model can otherwise
        # write blank lines forever and never finish (seen in our first tests: 10-minute hangs)
        "options": {"temperature": 0.6, "num_ctx": 4096, "num_predict": 600, "repeat_penalty": 1.15},
        "keep_alive": "30m",
    }
    if want_json:
        body["format"] = "json"
    try:
        response = requests.post(f"{config.OLLAMA_URL}/api/chat", json=body, timeout=config.LLM_TIMEOUT)
    except requests.ConnectionError:
        raise RuntimeError("Ollama is not running. Open the Ollama app (or run 'ollama serve') and try again.")
    if response.status_code == 404:                  # first run: install the model automatically
        install_model()
        response = requests.post(f"{config.OLLAMA_URL}/api/chat", json=body, timeout=config.LLM_TIMEOUT)
    response.raise_for_status()
    return response.json()["message"]["content"]


def install_model():
    """
    First run only. We download the model FILE ourselves (a .gguf file, about 1.7 GB) straight
    from Hugging Face into models/, then register it in Ollama under a local name.
    This avoids Ollama's own Hugging Face download, which can ask for a login.
    """
    gguf = config.MODELS_DIR / config.GGUF_URL.rsplit("/", 1)[-1]
    _download(config.GGUF_URL, gguf)
    print("[llm] Registering the model in Ollama...")
    digest = "sha256:" + _sha256(gguf)
    if requests.head(f"{config.OLLAMA_URL}/api/blobs/{digest}", timeout=30).status_code != 200:
        with open(gguf, "rb") as handle:                       # give the file to Ollama
            requests.post(f"{config.OLLAMA_URL}/api/blobs/{digest}", data=handle, timeout=None).raise_for_status()
    body = {"model": config.LOCAL_MODEL, "files": {gguf.name: digest},
            "parameters": {"stop": ["<end_of_turn>"]}, "stream": False}
    response = requests.post(f"{config.OLLAMA_URL}/api/create", json=body, timeout=None)
    if response.status_code >= 400:
        raise RuntimeError(f"Ollama could not create the model: {response.text}")
    print(f"[llm] Model '{config.LOCAL_MODEL}' ready.")


def _download(url: str, path):
    """Download a big file with progress; resumes if it was interrupted."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    if path.exists():
        return
    done = part.stat().st_size if part.exists() else 0
    headers = {"Range": f"bytes={done}-"} if done else {}
    print(f"[llm] Downloading the model (first run only, about 1.7 GB) to {path}")
    with requests.get(url, headers=headers, stream=True, timeout=60) as response:
        if response.status_code == 401:
            raise RuntimeError("Hugging Face refused the download (401). Check the GGUF_URL in .env.")
        response.raise_for_status()
        if response.status_code == 200:                         # server ignored the resume
            done = 0
        total = done + int(response.headers.get("content-length", 0))
        last = -1
        with open(part, "ab" if done else "wb") as out:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                out.write(chunk)
                done += len(chunk)
                percent = int(100 * done / total) if total else 0
                if percent >= last + 5:
                    print(f"[llm] download {percent}%")
                    last = percent
    part.rename(path)


def _sha256(path) -> str:
    import hashlib
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024 * 8), b""):
            digest.update(block)
    return digest.hexdigest()


# ---------------------------------------------------------------- online APIs (comparison only)
def _ask_gemini(system: str, user: str, want_json: bool) -> str:
    from google import genai
    from google.genai import types

    if not config.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is missing in .env")
    client = genai.Client(api_key=config.GEMINI_API_KEY)
    response = client.models.generate_content(
        model=config.GEMINI_MODEL, contents=user,
        config=types.GenerateContentConfig(
            system_instruction=system, temperature=0.7,
            response_mime_type="application/json" if want_json else "text/plain"),
    )
    return response.text


def ask_gemini_models(system: str, user: str) -> str:
    """JSON answer of the first Gemini model that still has free requests (used by agent/tale_writer.py)."""
    from google import genai
    from google.genai import types
    client, last = genai.Client(api_key=config.GEMINI_API_KEY.strip(), http_options=types.HttpOptions(timeout=25_000)), None
    for model in config.GEMINI_WRITER_MODELS:
        # a short tale needs little thinking: the answer comes much sooner
        think = types.ThinkingConfig(thinking_level="low") if model.startswith("gemini-3") else types.ThinkingConfig(thinking_budget=0)
        try:
            answer = client.models.generate_content(model=model, contents=user, config=types.GenerateContentConfig(
                system_instruction=system, temperature=0.9, response_mime_type="application/json", thinking_config=think))
            return answer.text
        except Exception as error:
            last = error
            print(f"[writer] {model}: {str(error)[:200]}")
    raise RuntimeError(f"no Gemini model answered: {last}")


def _ask_groq(system: str, user: str, want_json: bool) -> str:
    from groq import Groq

    if not config.GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is missing in .env")
    client = Groq(api_key=config.GROQ_API_KEY)
    extra = {"response_format": {"type": "json_object"}} if want_json else {}
    response = client.chat.completions.create(
        model=config.GROQ_MODEL, temperature=0.7,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **extra)
    return response.choices[0].message.content


def parse_json(text: str) -> dict:
    """Clean the model answer (remove ```json fences) and load it as JSON."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)   # keep only the {...} part
        if not match:
            raise
        return json.loads(match.group(0))
