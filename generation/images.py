"""
generation/images.py - The images. 1) one reference sheet per character  2) one picture per scene.
Two engines, chosen with IMAGE_BACKEND in .env:

  "sd" (OUR part, needs a GPU, e.g. Google Colab T4)
      Stable Diffusion XL running on our GPU with the diffusers library.
      Consistency: every scene with a character also receives that character's reference
      sheet through IP-Adapter, so the face and clothes stay close from scene to scene.
      Later: a LoRA trained on our own drawings (assets/lora/<character_id>.safetensors).

  "pollinations" (online API, kept for comparison; no longer free since December 2026)

Every image is saved to disk: if it already exists it is NOT generated again (cache).
"""
import time
import urllib.parse
from pathlib import Path

import requests
from PIL import Image

import config
from agent.characters import describe, reference_prompt


def generate_image(prompt: str, out_path, seed: int, width=config.WIDTH,
                   height=config.HEIGHT, retries: int = 4, reference=None) -> Path:
    out_path = Path(out_path)
    if out_path.exists() and out_path.stat().st_size > 0:
        return out_path                                  # cached
    if config.IMAGE_BACKEND == "sd":
        return sd_generate(prompt, out_path, seed, width, height, reference)
    url = config.IMAGE_URL.format(prompt=urllib.parse.quote(prompt[:1500]))
    params = {"width": width, "height": height, "seed": seed,
              "model": config.IMAGE_MODEL, "nologo": "true", "private": "true"}
    headers = {"Authorization": f"Bearer {config.POLLINATIONS_TOKEN}"} if config.POLLINATIONS_TOKEN else {}
    last_error = None
    for attempt in range(retries):
        try:
            response = requests.get(url, params=params, headers=headers, timeout=180)
            response.raise_for_status()
            if "image" not in response.headers.get("content-type", ""):
                raise ValueError("The server did not return an image")
            out_path.write_bytes(response.content)
            Image.open(out_path).convert("RGB").save(out_path, "PNG")   # validate + normalise
            return out_path
        except Exception as error:
            last_error = error
            out_path.unlink(missing_ok=True)
            print(f"[images] attempt {attempt + 1} failed: {error}")
            time.sleep(8 * (attempt + 1))                # free tier: be patient
    raise RuntimeError(f"Image generation failed: {last_error}")


def character_seed(char_id: str) -> int:
    """Same character -> same seed, every time."""
    return config.BASE_SEED + sum(ord(c) for c in char_id)


def generate_references(bible: dict, project_dir, progress=None):
    chars = bible["characters"]
    for i, char in enumerate(chars):
        if progress:
            progress(i / len(chars), f"Reference image: {char['name']}")
        generate_image(reference_prompt(char) if config.IMAGE_BACKEND != "sd" else sd_reference_prompt(char),
                       Path(project_dir) / "references" / f"{char['id']}.png",
                       seed=character_seed(char["id"]), width=768, height=1024)


def scene_prompt(scene: dict, bible: dict) -> str:
    chars = [c for c in bible["characters"] if c["id"] in scene["characters"]]
    if config.IMAGE_BACKEND == "sd":                       # SDXL reads ~75 words: short and in order
        who = ", ".join(short_look(c) for c in chars)
        return f"{scene['action']}, {scene['setting']}, {who}, {SD_STYLE}"
    who = " ".join(f"[{describe(c)}]" for c in chars) or "No characters, establishing shot."
    return (f"{config.ART_STYLE}. Scene: {scene['setting']}. Action: {scene['action']}. "
            f"Characters: {who}")


def generate_scene_images(scenes: list, bible: dict, project_dir, progress=None):
    project_dir = Path(project_dir)
    for i, scene in enumerate(scenes):
        if progress:
            progress(i / len(scenes), f"Scene image {scene['id']}/{len(scenes)}")
        main = scene["characters"][0] if scene["characters"] else "scene"
        seed = character_seed(main) + scene["id"]
        ref = project_dir / "references" / f"{main}.png"
        generate_image(scene_prompt(scene, bible), project_dir / "images" / f"scene_{scene['id']:02d}.png",
                       seed=seed, reference=ref if ref.exists() else None)


# ------------------------------------------------------------------ Stable Diffusion XL (our GPU)

SD_STYLE = ("2D cartoon, children's storybook animation, flat colors, clean bold outlines, "
            "soft cel shading, warm Moroccan colors, terracotta and majorelle blue")
SD_NEGATIVE = ("realistic, photo, 3d render, text, letters, watermark, signature, deformed, "
               "extra limbs, extra fingers, blurry, ugly, duplicate")
_SD = {}


def _english(text: str) -> bool:
    letters = [ch for ch in str(text) if ch.isalpha()]
    return bool(letters) and sum(ch.isascii() for ch in letters) / len(letters) > 0.9


def short_look(char: dict) -> str:
    """A short English look for one character (falls back to age and gender if the bible is not English)."""
    base = {"child": "a little Moroccan boy" if char["gender"] == "male" else "a little Moroccan girl",
            "elderly": "an old Moroccan man" if char["gender"] == "male" else "an old Moroccan woman"}
    look = base.get(char.get("age"), "a Moroccan man" if char["gender"] == "male" else "a Moroccan woman")
    details = [char.get(k, "") for k in ("appearance", "clothing") if _english(char.get(k, ""))]
    return f"{char['name']} ({look}{', ' + ', '.join(details) if details else ''})"


def sd_reference_prompt(char: dict) -> str:
    return (f"character model sheet of {short_look(char)}, full body, front view, standing, "
            f"plain light beige background, {SD_STYLE}")


def _free_ollama():
    """Unload every model Ollama keeps on the GPU (the story model stays 30 min otherwise) and wait."""
    import time
    try:
        loaded = requests.get(f"{config.OLLAMA_URL}/api/ps", timeout=5).json().get("models", [])
        for m in loaded:
            requests.post(f"{config.OLLAMA_URL}/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=30)
        for _ in range(30):
            if not requests.get(f"{config.OLLAMA_URL}/api/ps", timeout=5).json().get("models"):
                break
            time.sleep(1)
        if loaded:
            print(f"[images] Freed the GPU from: {', '.join(m['name'] for m in loaded)}")
    except Exception:
        pass                                           # Ollama not running: nothing to free


def _pipe():
    if _SD:
        return _SD
    import torch
    from diffusers import StableDiffusionXLPipeline

    _free_ollama()
    from diffusers import AutoencoderKL

    print(f"[images] Loading {config.SD_MODEL} on the GPU (first time downloads ~7 GB)...")
    # this VAE works in fp16: the original one switches to fp32 to decode and runs out of memory on a T4
    vae = AutoencoderKL.from_pretrained("madebyollin/sdxl-vae-fp16-fix", torch_dtype=torch.float16)
    pipe = StableDiffusionXLPipeline.from_pretrained(
        config.SD_MODEL, vae=vae, torch_dtype=torch.float16, variant="fp16", use_safetensors=True)
    free_gb = torch.cuda.mem_get_info()[0] / 1024 ** 3
    if free_gb < 11:                                   # GPU shared or small: keep only the active part on it
        print(f"[images] Only {free_gb:.1f} GB free on the GPU: using CPU offload (slower but safe)")
        pipe.enable_model_cpu_offload()
    else:
        pipe.to("cuda")
    pipe.vae.enable_tiling()                           # decodes the big image in tiles: much less memory
    pipe.set_progress_bar_config(disable=True)
    _SD.update(pipe=pipe, ip=False, torch=torch)
    return _SD


def _ip_adapter(sd):
    """IP-Adapter: the reference sheet guides the face and clothes of the scene."""
    if not sd["ip"]:
        sd["pipe"].load_ip_adapter("h94/IP-Adapter", subfolder="sdxl_models", weight_name="ip-adapter_sdxl.bin")
        sd["ip"] = True


def sd_generate(prompt, out_path, seed, width, height, reference=None) -> Path:
    sd = _pipe()
    pipe, torch = sd["pipe"], sd["torch"]
    # SDXL works best near 1 megapixel with sizes divisible by 64; we resize afterwards
    w, h = (1344, 768) if width > height else (832, 1216)
    extra = {}
    if reference is not None and config.IP_ADAPTER_SCALE > 0:
        _ip_adapter(sd)
        pipe.set_ip_adapter_scale(config.IP_ADAPTER_SCALE)
        extra["ip_adapter_image"] = Image.open(reference).convert("RGB")
    elif sd["ip"]:                                       # adapter loaded but no reference: switch it off
        pipe.set_ip_adapter_scale(0.0)
        extra["ip_adapter_image"] = Image.new("RGB", (224, 224), (240, 232, 220))
    image = pipe(prompt=prompt, negative_prompt=SD_NEGATIVE, width=w, height=h,
                 num_inference_steps=config.SD_STEPS, guidance_scale=6.0,
                 generator=torch.Generator("cuda").manual_seed(int(seed)), **extra).images[0]
    image.resize((width, height), Image.LANCZOS).save(out_path, "PNG")
    return Path(out_path)
