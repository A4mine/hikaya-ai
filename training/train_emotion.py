"""
training/train_emotion.py - trains OUR emotion model for the director (about one minute, on the CPU).

    python training/train_emotion.py            -> trains, tests, writes agent/emotion_model.npz + training/results.json

Data: BRIGHTER, Moroccan Arabic part ("ary"), sentences labelled by people, licence CC-BY 4.0
https://huggingface.co/datasets/brighter-dataset/BRIGHTER-emotion-categories
Put train / dev / test .parquet in training/data/ (not in git).

train : the model learns       dev : we choose the settings       test : seen once, at the end, for the report
"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.sparse import csr_matrix

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent import emotion_model as em                    # noqa: E402
from generation.cutout.director import emotion_by_words       # noqa: E402

DATA = ROOT / "training" / "data"
# BRIGHTER has 6 emotions, our drawings show 5. Several emotions in a sentence: the first of this list is kept.
MAPPING = [("joy", "happy"), ("sadness", "sad"), ("anger", "angry"), ("disgust", "angry"),
           ("surprise", "surprised"), ("fear", "surprised")]


def label(row: dict) -> str:
    return next((ours for theirs, ours in MAPPING if row[theirs]), "neutral")


def read(split: str) -> tuple:
    import pyarrow.parquet as pq
    rows = pq.read_table(DATA / f"{split}.parquet").to_pylist()
    return [r["text"] for r in rows], np.array([em.LABELS.index(label(r)) for r in rows])


def matrix(texts, idf):
    index, values, start = [], [], [0]
    for text in texts:
        i, v = em.vector(text, idf)
        index.append(i)
        values.append(v)
        start.append(start[-1] + len(i))
    return csr_matrix((np.concatenate(values), np.concatenate(index), start), shape=(len(texts), em.BUCKETS))


def learn_idf(texts):
    seen = np.zeros(em.BUCKETS)
    for text in texts:
        seen[list(em.features(text))] += 1
    return (np.log((1 + len(texts)) / (1 + seen)) + 1).astype(np.float32)


def fit(x, y, strength, balance):
    """Softmax regression. strength: against learning by heart. balance: rare emotions count more."""
    k, n = len(em.LABELS), len(y)
    counts = np.maximum(np.bincount(y, minlength=k), 1)
    weight = ((n / (k * counts)) ** balance)[y]
    weight /= weight.mean()
    goal = np.eye(k)[y]

    def loss(flat):
        w, b = flat[:-k].reshape(-1, k), flat[-k:]
        s = x @ w + b
        s -= s.max(1, keepdims=True)
        p = np.exp(s)
        p /= p.sum(1, keepdims=True)
        gap = (p - goal) * weight[:, None] / n
        value = -(weight * np.log(p[np.arange(n), y] + 1e-12)).sum() / n + strength * (w ** 2).sum() / 2
        return value, np.concatenate([(x.T @ gap + strength * w).ravel(), gap.sum(0)])

    flat = minimize(loss, np.zeros(x.shape[1] * k + k), jac=True, method="L-BFGS-B", options={"maxiter": 150}).x
    return flat[:-k].reshape(-1, k), flat[-k:]


def chances(x, w, b):
    s = x @ w + b
    p = np.exp(s - s.max(1, keepdims=True))
    return p / p.sum(1, keepdims=True)


def scores(y, guess) -> dict:
    f1 = {}
    for i, name in enumerate(em.LABELS):
        hit = ((guess == i) & (y == i)).sum()
        f1[name] = round(float(2 * hit / max(1, (guess == i).sum() + (y == i).sum())), 3)
    return {"accuracy": round(float((guess == y).mean()), 3), "macro_f1": round(float(np.mean(list(f1.values()))), 3), "f1": f1}


def combine(rule, p, threshold):
    """What the film uses: our word rules first, then the model when it is sure enough."""
    return np.where(rule > 0, rule, np.where(p.max(1) >= threshold, p.argmax(1), 0))


def main():
    (train, y), (dev, yd), (test, yt) = read("train"), read("dev"), read("test")
    test_only = [i for i, t in enumerate(test) if t not in set(train) | set(dev)]       # no sentence seen before
    test, yt = [test[i] for i in test_only], yt[test_only]
    idf = learn_idf(train)
    x, xd, xt = (matrix(t, idf) for t in (train, dev, test))
    rules = lambda texts: np.array([em.LABELS.index(emotion_by_words(t) or "neutral") for t in texts])   # noqa: E731

    best = None
    for strength in (3e-5, 1e-4, 3e-4, 1e-3):
        for balance in (0.5, 1.0):
            w, b = fit(x, y, strength, balance)
            f1 = scores(yd, chances(xd, w, b).argmax(1))["macro_f1"]
            print(f"strength {strength:g}, balance {balance}: dev macro F1 {f1}")
            if best is None or f1 > best[0]:
                best = (f1, strength, balance, w, b)
    _, strength, balance, w, b = best
    pd, rd = chances(xd, w, b), rules(dev)
    threshold = max(np.arange(0.2, 0.75, 0.05), key=lambda t: scores(yd, combine(rd, pd, t))["macro_f1"])

    p, r = chances(xt, w, b), rules(test)
    results = {
        "data": {"train": len(train), "dev": len(dev), "test": len(test),
                 "train_labels": dict(zip(em.LABELS, np.bincount(y, minlength=5).tolist()))},
        "settings": {"strength": strength, "balance": balance, "threshold": round(float(threshold), 2)},
        "test": {"always_neutral": scores(yt, np.zeros_like(yt)), "our_rules": scores(yt, r),
                 "our_model": scores(yt, p.argmax(1)), "rules_then_model": scores(yt, combine(r, p, threshold))},
        "test_confusion_model": {em.LABELS[i]: np.bincount(p.argmax(1)[yt == i], minlength=5).tolist() for i in range(5)}}
    np.savez_compressed(em.PATH, weights=w.astype(np.float16), bias=b.astype(np.float32),
                        idf=idf.astype(np.float16), threshold=threshold)
    (ROOT / "training" / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
