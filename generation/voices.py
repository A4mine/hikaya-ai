"""
generation/voices.py - The Darija voices. Engines, chosen with TTS_BACKEND in .env:

  "habibi" (OUR part, on a GPU, e.g. Google Colab)
      Habibi-TTS, open-source Arabic dialect TTS (2026). Two models (HABIBI_MODEL in .env):
      "unified" (default): all dialects, told to speak Moroccan; the paper's best model.
      "specialized": trained on Moroccan data only. Our first test sounded foreign with it.
      It CLONES a voice: give it a short recording of a person + what they say in it,
      and it speaks any Darija sentence with that voice.
      Put the recordings in assets/voices/ :  <character_id>.wav  +  <character_id>.txt
      (narrator.wav / narrator.txt for the narrator). A missing voice falls back to the
      narrator's, then to the Moroccan sample voice shipped with Habibi-TTS.

  "elevenlabs" (API, best Darija we tested; see elevenlabs_voices.py)
      Moroccan voices from the ElevenLabs library, one per character. Needs ELEVENLABS_API_KEY.
      Not enough credits or an API error: that line falls back to edge-tts.

  "gemini" (API, Google Gemini TTS; see gemini_voices.py): one recording per speaker, cut into lines by our code.
  "auto" (default): gemini if GEMINI_API_KEY is in .env, else (or if the free limit is reached) edge.

  "edge" (backup, no key, no GPU needed)
      edge-tts, Microsoft's free Moroccan neural voices (ar-MA-JamalNeural, ar-MA-MounaNeural).
"""
import asyncio
import json
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import config

# ------------------------------------------------------------------ shared


# how the emotion chosen by the director agent changes a character's voice: (rate %, pitch Hz)
EMOTION_VOICE = {"happy": (4, 5), "sad": (-8, -4), "angry": (6, 6), "surprised": (5, 8)}
EDGE_THREADS = 4            # lines asked to edge-tts at the same time


def generate_scene_voices(scenes: list, bible: dict, project_dir, progress=None, emotions: dict = None) -> list:
    """Create one audio file per spoken line. Returns the voice manifest (saved as voices.json).
    emotions: scene id -> emotion (from director_report.json, optional)."""
    emotions, edge_jobs = emotions or {}, []
    project_dir = Path(project_dir)
    engine = config.TTS_BACKEND
    ext = "wav" if engine == "habibi" else "mp3"
    manifest = []
    casting = None
    old_file = project_dir / "voices.json"
    before = ({l["path"]: (l["text"], l.get("voice")) for v in json.loads(old_file.read_text(encoding="utf-8"))
               for l in v["lines"]} if old_file.exists() else {})
    if engine == "elevenlabs":
        from generation import elevenlabs_voices as el
        if not el.available():
            print("[voices] ELEVENLABS_API_KEY missing: using edge-tts")
            engine = "edge"
        else:
            casting = el.cast(bible)
            need = sum(len(s["narration"]) + sum(len(d["line"]) for d in s["dialogue"]) for s in scenes)
            left = el.credits_left()
            print(f"[elevenlabs] this film needs about {need} characters; {left} left on the account")
            el.write_credits(project_dir, casting)
    if engine in ("auto", "gemini"):
        from generation import gemini_voices as gm
        engine = "edge"
        if gm.available():
            try:
                return _gemini_voices(scenes, bible, project_dir, progress)
            except Exception as error:                     # same voices from start to end: the WHOLE film with edge-tts
                print(f"[voices] Gemini TTS not possible, the film uses edge-tts: {error}")
                for path in (project_dir / "voices").glob("scene_*.mp3"):
                    path.unlink()
        else:
            print("[voices] GEMINI_API_KEY missing: using edge-tts")
    for i, scene in enumerate(scenes):
        if progress and engine != "edge":
            progress(i / len(scenes), f"Voices ({engine}) for scene {scene['id']}/{len(scenes)}")
        lines = []
        if scene["narration"]:
            lines.append({"speaker": "narrator", "text": scene["narration"], "text_fr": scene["narration_fr"]})
        for d in scene["dialogue"]:
            lines.append({"speaker": d["speaker"], "text": d["line"], "text_fr": d["line_fr"]})
        for k, line in enumerate(lines):
            path = project_dir / "voices" / f"scene_{scene['id']:02d}_{k:02d}.{ext}"
            line["path"] = path.relative_to(project_dir).as_posix()
            if engine == "edge":
                line["voice"] = list(edge_voice_for(line["speaker"], bible, emotions.get(scene["id"])))
                same = before.get(line["path"]) in (None, (line["text"], line["voice"]))
                if not (path.exists() and path.stat().st_size > 0 and same):
                    edge_jobs.append((line["text"], path, *line["voice"]))
                continue
            if engine == "elevenlabs":
                chosen = casting.get(line["speaker"]) or casting.get("narrator") or {}
                line["voice"] = ["elevenlabs", chosen.get("voice_id", ""), config.ELEVEN_MODEL, emotions.get(scene["id"], "neutral")]
                if before.get(line["path"]) != (line["text"], line["voice"]):
                    path.unlink(missing_ok=True)                           # made with another voice: do it again
            if not (path.exists() and path.stat().st_size > 0):        # cached
                if engine == "habibi":
                    habibi_speak(line["text"], path, line["speaker"], bible)
                elif engine == "elevenlabs" and _eleven_line(line, path, casting, emotions.get(scene["id"])):
                    pass                                                   # done with ElevenLabs
                else:
                    line["voice"] = list(edge_voice_for(line["speaker"], bible))   # so the next run tries again
                    edge_speak(line["text"], path, *line["voice"])
        manifest.append({"scene": scene["id"], "lines": lines})
    if edge_jobs:
        with ThreadPoolExecutor(EDGE_THREADS) as pool:
            jobs = [pool.submit(edge_speak, *job) for job in edge_jobs]
            for done, job in enumerate(as_completed(jobs), 1):
                job.result()                                               # shows the error if a line failed
                if progress:
                    progress(done / len(jobs), f"Voices (edge-tts): line {done}/{len(jobs)}")
    return manifest


def _gemini_voices(scenes: list, bible: dict, project_dir: Path, progress=None) -> list:
    from generation import gemini_voices as gm
    manifest, by_speaker = [], {}
    for scene in scenes:
        lines = ([{"speaker": "narrator", "text": scene["narration"], "text_fr": scene["narration_fr"]}] if scene["narration"] else []) \
            + [{"speaker": d["speaker"], "text": d["line"], "text_fr": d["line_fr"]} for d in scene["dialogue"]]
        for k, line in enumerate(lines):
            line["path"] = f"voices/scene_{scene['id']:02d}_{k:02d}.mp3"
            by_speaker.setdefault(line["speaker"], []).append(line)
        manifest.append({"scene": scene["id"], "lines": lines})
    voices, recordings = gm.cast(list(by_speaker), bible), {}
    longest = sorted(by_speaker, key=lambda who: -sum(len(l["text"]) for l in by_speaker[who]))
    with ThreadPoolExecutor(len(longest)) as pool:            # every speaker is recorded at the same time
        jobs = {pool.submit(gm.record, who, [l["text"] for l in by_speaker[who]], voices[who], project_dir,
                            # free limit: 3 requests a minute for each model
                            i // 3 % len(config.GEMINI_TTS_MODELS)): who for i, who in enumerate(longest)}
        if progress:
            progress(0.05, f"Voices (Gemini): 0/{len(jobs)} ready")
        for done, job in enumerate(as_completed(jobs), 1):
            recordings[jobs[job]] = job.result()
            if progress:
                progress(0.9 * done / len(jobs), f"Voices (Gemini): {done}/{len(jobs)} ready")
        # written only when every speaker is ready
        list(pool.map(lambda who: gm.write_lines(recordings[who], [project_dir / l["path"] for l in by_speaker[who]], voices[who][2]), longest))
    for speaker, lines in by_speaker.items():
        for line in lines:
            line["voice"] = ["gemini", voices[speaker][0], recordings[speaker][3]]
    return manifest


def _eleven_line(line: dict, path: Path, casting: dict, emotion: str = None) -> bool:
    """One line with ElevenLabs. False = could not (no voice, no credits, error): the caller uses edge-tts."""
    from generation import elevenlabs_voices as el
    voice = casting.get(line["speaker"]) or casting.get("narrator")
    if not voice:
        return False
    try:
        el.speak(line["text"], path, voice["voice_id"], None if line["speaker"] == "narrator" else emotion)
        if voice.get("pitch"):
            wav = path.with_suffix(".wav")
            from render.subtitles import ffmpeg_binary
            subprocess.run([ffmpeg_binary(), "-y", "-loglevel", "error", "-i", str(path), str(wav)], check=True)
            _shift_pitch(wav, 44100, voice["pitch"])
            subprocess.run([ffmpeg_binary(), "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "128k", str(path)], check=True)
            wav.unlink()
        return True
    except Exception as error:
        print(f"[elevenlabs] {path.name}: {error} -> edge-tts for this line")
        return False


def _character(speaker: str, bible: dict):
    for char in bible["characters"]:
        if char["id"] == speaker:
            return char
    return None


# ------------------------------------------------------------------ edge-tts (online, free)


def edge_speak(text: str, out_path, voice: str, rate: str = "+0%", pitch: str = "+0Hz") -> Path:
    import edge_tts

    async def _run():
        await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(out_path))

    last_error = None
    for attempt in range(3):
        try:
            asyncio.run(_run())
            return Path(out_path)
        except Exception as error:
            last_error = error
            Path(out_path).unlink(missing_ok=True)
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Voice generation failed: {last_error}")


def edge_voice_for(speaker: str, bible: dict, emotion: str = None):
    """Return (voice, rate, pitch) for the narrator or a character (whose voice follows the emotion)."""
    if speaker == "narrator":
        return config.NARRATOR_VOICE, "+8%", "-4Hz"
    char = _character(speaker, bible)
    if char:
        voice = config.FEMALE_VOICE if char["gender"] == "female" else config.MALE_VOICE
        rate, pitch = (int(re.search(r"[-+]?\d+", char[key]).group()) for key in ("voice_rate", "voice_pitch"))
        more_rate, more_pitch = EMOTION_VOICE.get(emotion, (0, 0))
        return voice, f"{rate + more_rate:+d}%", f"{pitch + more_pitch:+d}Hz"
    return config.NARRATOR_VOICE, "+0%", "+0Hz"


# ------------------------------------------------------------------ Habibi-TTS (local GPU, voice cloning)

_HABIBI = {}            # the model is loaded once, then reused for every line
# the Moroccan sample voice shipped with Habibi-TTS, and what is said in it
_SAMPLE_TEXT = "إذا بغيتي شي صوت باللهجة المغربية للإعلانات ديالك هذا أحسن واحد غادي تلقاه."


def _load_habibi():
    if _HABIBI:
        return _HABIBI
    from importlib.resources import files

    from cached_path import cached_path
    from f5_tts.infer.utils_infer import load_model, load_vocoder
    from hydra.utils import get_class
    from omegaconf import OmegaConf

    print(f"[voices] Loading Habibi-TTS ({config.HABIBI_MODEL} model, dialect MAR, first time downloads ~1.5 GB)...")
    cfg = OmegaConf.load(str(files("f5_tts").joinpath("configs/F5TTS_v1_Base.yaml")))
    model_cls = get_class(f"f5_tts.model.{cfg.model.backbone}")
    vocoder_name = cfg.model.mel_spec.mel_spec_type
    if config.HABIBI_MODEL == "specialized":      # trained on Moroccan data only (Apache-2.0)
        ckpt = str(cached_path("hf://SWivid/Habibi-TTS/Specialized/MAR/model_100000.safetensors"))
        vocab = str(cached_path("hf://SWivid/Habibi-TTS/Specialized/MAR/vocab.txt"))
        _HABIBI["dialect_id"] = None
    else:                                          # unified: all dialects, told to speak Moroccan (CC-BY-NC-SA)
        from habibi_tts.model.utils import dialect_id_map
        ckpt = str(cached_path("hf://SWivid/Habibi-TTS/Unified/model_200000.safetensors"))
        vocab = str(cached_path("hf://SWivid/Habibi-TTS/Unified/vocab.txt"))
        _HABIBI["dialect_id"] = dialect_id_map["MAR"]
    _HABIBI["model"] = load_model(model_cls, cfg.model.arch, ckpt, mel_spec_type=vocoder_name, vocab_file=vocab)
    _HABIBI["vocoder"] = load_vocoder(vocoder_name=vocoder_name)
    _HABIBI["mel"] = vocoder_name
    _HABIBI["sample"] = str(files("habibi_tts").joinpath("assets/MAR.mp3"))
    return _HABIBI


def voice_reference(speaker: str):
    """Which recording to clone for this speaker: (audio path, its transcript, uses_sample_voice)."""
    folder = config.ASSETS / "voices"
    for name in (speaker, "narrator"):
        for ext in ("wav", "mp3", "m4a"):
            audio = folder / f"{name}.{ext}"
            text = folder / f"{name}.txt"
            if audio.exists() and text.exists():
                return str(audio), text.read_text(encoding="utf-8").strip(), False
    return _load_habibi()["sample"], _SAMPLE_TEXT, True


def habibi_speak(text: str, out_path, speaker: str, bible: dict) -> Path:
    import soundfile as sf
    from f5_tts.infer.utils_infer import preprocess_ref_audio_text
    from habibi_tts.infer.utils_infer import infer_process

    h = _load_habibi()
    ref_audio, ref_text, uses_sample = voice_reference(speaker)
    ref_audio, ref_text = preprocess_ref_audio_text(ref_audio, ref_text)
    char = _character(speaker, bible)
    speed = 1.0 + int(str(char["voice_rate"]).rstrip("%")) / 100 if char else 0.95
    audio, rate, _ = infer_process(ref_audio, ref_text, text, h["model"], h["vocoder"],
                                   mel_spec_type=h["mel"], speed=speed, dialect_id=h["dialect_id"])
    out_path = Path(out_path)
    sf.write(str(out_path), audio, rate)

    # Only one sample voice (a woman) when no recording exists: make men sound deeper.
    if uses_sample and char and char["gender"] == "male":
        _shift_pitch(out_path, rate, semitones=-5)
    return out_path


def _shift_pitch(path: Path, rate: int, semitones: int):
    """Lower or raise the voice with FFmpeg, keeping the same duration."""
    from render.subtitles import ffmpeg_binary

    factor = 2 ** (semitones / 12)
    tmp = path.with_suffix(".tmp.wav")
    subprocess.run([ffmpeg_binary(), "-y", "-loglevel", "error", "-i", str(path),
                    "-af", f"asetrate={int(rate * factor)},aresample={rate},atempo={1 / factor:.4f}", str(tmp)],
                   check=True)
    tmp.replace(path)
