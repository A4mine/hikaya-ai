"""
agent/emotion_model.py - OUR OWN trained model: the emotion of a Darija sentence.

A softmax regression on pieces of words (2 to 5 letters) and whole words, written with NumPy only:
no GPU, no Ollama, a few milliseconds per scene, so it also works on the public site.
It is trained by training/train_emotion.py, which writes emotion_model.npz next to this file.
Pieces of words help because Darija has no fixed spelling (فرحان / فرحانة / فرحو share فرح).
"""
import re
import zlib
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np

PATH = Path(__file__).with_name("emotion_model.npz")
LABELS = ["neutral", "happy", "sad", "angry", "surprised"]
BUCKETS = 2 ** 16


def normalize(text: str) -> str:
    text = re.sub(r"@\S+|<\w+>|https?://\S+", " ", text.lower())
    text = re.sub(r"[\u064B-\u0652\u0670\u0640]", "", text)            # vowels, shadda, tatweel
    text = re.sub("[أإآٱ]", "ا", text).replace("ى", "ي").replace("ة", "ه").replace("ڭ", "ك").replace("گ", "ك")
    text = re.sub(r"(.)\1{2,}", r"\1\1", text)                         # هههههه -> هه
    return re.sub(r"[^\w!?؟]+", " ", text).strip()


def features(text: str) -> dict:
    """{bucket: weight}, length 1. crc32 gives the same bucket on every computer."""
    counts = Counter()
    for word in re.findall(r"\w+|[!?؟]", normalize(text)):
        counts["w:" + word] += 1
        padded = f"^{word}$"
        for n in range(2, 6):
            for i in range(len(padded) - n + 1):
                counts[padded[i:i + n]] += 1
    out = Counter()
    for piece, count in counts.items():
        out[zlib.crc32(piece.encode("utf-8")) % BUCKETS] += 1 + np.log(count)
    return dict(out)


def vector(text: str, idf) -> tuple:
    found = features(text)
    index = np.fromiter(found, dtype=np.int64, count=len(found))
    values = np.fromiter(found.values(), dtype=np.float32, count=len(found)) * idf[index]
    return index, values / (np.linalg.norm(values) or 1)


@lru_cache(maxsize=1)
def _model():
    if not PATH.exists():
        return None
    with np.load(PATH) as data:
        return data["weights"].astype(np.float32), data["bias"], data["idf"].astype(np.float32), float(data["threshold"])


def predict(text: str):
    """(emotion, confidence), or None when the model is not trained."""
    model = _model()
    if model is None:
        return None
    weights, bias, idf, _ = model
    index, values = vector(text, idf)
    scores = values @ weights[index] + bias
    chances = np.exp(scores - scores.max())
    chances /= chances.sum()
    return LABELS[int(chances.argmax())], float(chances.max())


def emotion(text: str):
    """The emotion when the model is sure enough, otherwise None."""
    found = predict(text)
    return found[0] if found and found[1] >= _model()[3] else None
