"""
generation/gemini_voices.py - The film's voices with Google Gemini TTS (API, free tier). Fully automatic.

The free tier gives only 10 requests a day per model, and a film has about 28 lines. So we ask for ONE
recording per speaker: all his lines, with a long pause between them. Our code then cuts the recording back
into lines (split_lines). A film costs about 4 requests. If a model has no request left, we try the next one
of GEMINI_TTS_MODELS; if none answers, generation/voices.py makes the whole film with edge-tts.
"""
import base64
import hashlib
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import config

PAUSE = " <long pause> "
STYLE = "Native Moroccan from Fes, everyday Moroccan Darija pronunciation, "
CAST = {                                             # speaker -> (Gemini voice, how to speak, our pitch in semitones)
    "narrator": ("Charon", "warm and lively storyteller", 0),
    "hdidan": ("Puck", "playful, clever and cheerful", 3),
    "lalla_zineb": ("Sulafat", "gentle mother, a little sad and worried", 0),
    "si_bouchaib": ("Algenib", "loud, greedy and comic merchant", 0),
    "ghoula": ("Autonoe", "big hungry ogress of a children's tale, hoarse, slow and funny", -4),
    "sultan": ("Iapetus", "old king, dignified, slow and a little bored", -1),
    "ajouza": ("Gacrux", "very old wise grandmother, soft trembling voice, a little cheeky", 0),
}
OTHERS = {"female": ("Vindemiatrix", "Kore", "Leda"), "male": ("Orus", "Achird", "Fenrir")}   # characters of a new tale


class GeminiError(RuntimeError):
    pass


def available() -> bool:
    return bool(config.GEMINI_API_KEY.strip())


def cast(speakers: list, bible: dict) -> dict:
    """One voice per speaker: ours if we know him, else a free one of the same gender."""
    chars, used, result = {c["id"]: c for c in bible["characters"]}, {"female": 0, "male": 0}, {}
    for speaker in speakers:
        if speaker in CAST:
            result[speaker] = CAST[speaker]
            continue
        char = chars.get(speaker, {})
        gender = "female" if char.get("gender") == "female" else "male"
        voice = OTHERS[gender][used[gender] % len(OTHERS[gender])]
        used[gender] += 1
        result[speaker] = (voice, "natural and expressive", 3 if char.get("age") == "child" else 0)
    return result


def _ask(model: str, voice: str, style: str, texts: list) -> bytes:
    """One request to the Interactions API of google-genai. Returns a WAV file."""
    from google import genai
    client = genai.Client(api_key=config.GEMINI_API_KEY.strip(), http_options={"api_version": "v1beta", "timeout": 180000})
    answer = client.interactions.create(
        model=model,
        input=[{"type": "user_input", "content": [{"type": "text", "text": PAUSE.join(texts),
                                                   "annotations": [{"type": "speech_metadata", "style": STYLE + style}]}]}],
        response_format={"type": "audio"}, generation_config={"speech_config": [{"voice": voice}]})
    return base64.b64decode(answer.output_audio.data)


def _ask_in_time(model, voice, style, texts) -> bytes:
    """_ask, but never longer than needed: a request can stay blocked for minutes on Google's side."""
    limit, box = config.GEMINI_TTS_WAIT + sum(map(len, texts)) / 15, {}

    def work():
        try:
            box["data"] = _ask(model, voice, style, texts)
        except Exception as error:
            box["error"] = error
    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    thread.join(limit)
    if "error" in box:
        raise box["error"]
    if "data" not in box:
        raise GeminiError(f"no answer after {limit:.0f} s")
    return box["data"]


def record(speaker: str, texts: list, chosen: tuple, folder: Path, first: int = 0) -> tuple:
    """The recording of a speaker and its cuts: (audio, sample rate, cuts, model). Kept on disk: asked only once.
    first = the model tried first (its number in config.GEMINI_TTS_MODELS)."""
    voice, style, _ = chosen
    errors = []
    for model in config.GEMINI_TTS_MODELS[first:] + config.GEMINI_TTS_MODELS[:first]:
        key = hashlib.sha1("|".join([model, voice, style, *texts]).encode()).hexdigest()[:10]
        path = Path(folder) / "voices" / f"gemini_{speaker}_{key}.wav"
        try:
            if not path.exists():
                data = _ask_in_time(model, voice, style, texts)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            audio = _read(path)
            return audio, SR, split_lines(audio, SR, texts), model
        except Exception as error:                       # no request left, network, unclear cut: next model
            errors.append(f"{model}: {str(error).replace(config.GEMINI_API_KEY.strip() or '-', '***')[:300]}")
            print(f"[gemini] {speaker}: {errors[-1]}")
    raise GeminiError(" / ".join(errors))


SR = 24000


def _read(path):
    from render.subtitles import ffmpeg_binary
    raw = subprocess.run([ffmpeg_binary(), "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def _pauses(audio, sr):
    """Silences of the recording: (start, end) in seconds."""
    hop = sr // 100
    n = len(audio) // hop
    level = np.sqrt(np.mean(audio[:n * hop].reshape(n, hop) ** 2, axis=1))
    quiet = level < 0.03 * np.percentile(level, 95)
    edges = np.flatnonzero(np.diff(np.r_[0, quiet.astype(int), 0]))
    return [(a / 100, b / 100) for a, b in zip(edges[::2], edges[1::2]) if b - a >= 15]


def split_lines(audio, sr: int, texts: list) -> list:
    """Cut the recording into len(texts) pieces. Each cut must be a pause, as long as possible, and each piece must
    contain a speaking time (silences not counted) in proportion to its letters (dynamic programming)."""
    total = len(audio) / sr
    silences = _pauses(audio, sr)
    begin = silences[0][1] if silences and silences[0][0] < 0.05 else 0.0
    finish = silences[-1][0] if silences and silences[-1][1] > total - 0.05 else total
    inner = [s for s in silences if s[0] > begin and s[1] < finish]
    k, m = len(texts), len(inner) + 1
    if m < k:
        raise RuntimeError(f"only {len(inner)} pauses for {k} lines")
    letters = [sum(c.isalpha() for c in t) for t in texts]
    ends, starts = [s[0] for s in inner] + [finish], [begin] + [s[1] for s in inner]
    talk = np.r_[0, np.cumsum([e - b for b, e in zip(starts, ends)])]      # speaking time before each pause
    rate = talk[-1] / sum(letters)                                         # seconds per letter
    longest = np.percentile([b - a for a, b in inner], 95) if inner else 1
    inf = float("inf")
    cost, back = np.full((k + 1, m + 1), inf), np.zeros((k + 1, m + 1), int)
    cost[0][0] = 0
    for i in range(1, k + 1):
        for j in range(i, m + 1):
            gap = min(1, (inner[j - 1][1] - inner[j - 1][0]) / longest) if j < m else 1
            for q in range(i - 1, j):
                if cost[i - 1][q] == inf:
                    continue
                ratio = (talk[j] - talk[q] + 0.1) / (rate * letters[i - 1] + 0.1)
                c = cost[i - 1][q] + (np.log(ratio) / 0.18) ** 2 + 6 * (1 - gap)
                if c < cost[i][j]:
                    cost[i][j], back[i][j] = c, q
    cuts, j = [], m
    for i in range(k, 0, -1):
        q = back[i][j]
        ratio = (talk[j] - talk[q] + 0.1) / (rate * letters[i - 1] + 0.1)
        if not 0.5 < ratio < 2:                            # a line much too short or too long = a wrong cut
            raise RuntimeError(f"unclear cut at line {i}: {ratio:.1f} times the expected length")
        cuts.append((starts[q], ends[j - 1]))
        j = q
    return cuts[::-1]


def write_lines(recording: tuple, paths: list, pitch: int):
    """Write one mp3 per line."""
    from generation.voices import _shift_pitch
    from render.subtitles import ffmpeg_binary
    audio, sr, cuts, _ = recording

    def one(cut, path):
        a, b = cut
        piece = audio[max(0, int((a - 0.08) * sr)): int((b + 0.12) * sr)]
        wav = Path(path).with_suffix(".wav")
        subprocess.run([ffmpeg_binary(), "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-", str(wav)],
                       input=piece.tobytes(), check=True)
        if pitch:
            _shift_pitch(wav, sr, pitch)
        subprocess.run([ffmpeg_binary(), "-y", "-v", "error", "-i", str(wav), "-b:a", "128k", str(path)], check=True)
        wav.unlink()

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, cuts, paths))
