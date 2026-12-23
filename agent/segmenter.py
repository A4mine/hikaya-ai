"""
agent/segmenter.py - OUR algorithm (no AI): cuts the tale into N scenes.

Why: a small local model (2B) is not reliable when asked to plan 18 scenes at once.
So our code does the planning: it splits the tale into sentences, then groups them into
N parts of similar length, without cutting a dialogue in half. The model then only has
one small, clear job per scene. This is the "divide and conquer" design of our agent.
"""
import re

QUOTES = r'"[^"]+"|«[^»]+»|“[^”]+”'


def split_sentences(text: str) -> list:
    """Split a text into sentences, keeping quoted speech in one piece."""
    sentences = []
    for paragraph in re.split(r"\n\s*\n", text.strip()):      # blank line = new paragraph
        paragraph = re.sub(r"\s+", " ", paragraph).strip()     # a single line break is just a space
        if not paragraph:
            continue
        # a sentence ends with . ! ? … ؟ followed by a capital letter, a quote or Arabic text
        parts = re.split(r"(?<=[.!?…؟])\s+(?=[A-ZÀ-Ý\"«“؀-ۿ])", paragraph)
        buffer = ""
        for part in parts:
            buffer = f"{buffer} {part}".strip()
            if _quotes_closed(buffer):          # never end a sentence inside a quote
                sentences.append(buffer)
                buffer = ""
        if buffer:
            sentences.append(buffer)
    return sentences


def _quotes_closed(text: str) -> bool:
    return (text.count('"') % 2 == 0 and text.count("«") == text.count("»")
            and text.count("“") == text.count("”"))


def remove_title(sentences: list) -> tuple:
    """If the first line looks like a title (short, no final punctuation), take it apart."""
    if sentences and len(sentences[0]) < 70 and not re.search(r"[.!?…:]$", sentences[0]):
        return sentences[0], sentences[1:]
    return "", sentences


def group_into_scenes(sentences: list, n_scenes: int) -> list:
    """Group consecutive sentences into n chunks of similar length (greedy, balanced)."""
    if not sentences:
        return []
    n_scenes = max(1, min(n_scenes, len(sentences)))
    remaining_chars = sum(len(s) for s in sentences)
    chunks, current, i = [], [], 0
    while i < len(sentences):
        current.append(sentences[i])
        remaining_chars -= len(sentences[i])
        i += 1
        chunks_left = n_scenes - len(chunks) - 1            # chunks still to fill after this one
        sentences_left = len(sentences) - i
        target = (remaining_chars + sum(len(s) for s in current)) / (chunks_left + 1)
        must_close = sentences_left == chunks_left            # keep 1 sentence per remaining chunk
        if chunks_left > 0 and (sum(len(s) for s in current) >= target or must_close):
            chunks.append(" ".join(current))
            current = []
    if current:
        chunks.append(" ".join(current))
    return chunks


def find_quotes(text: str) -> list:
    """Speech in quotes inside a chunk = hints for the dialogue."""
    return [q.strip('"«»“” ') for q in re.findall(QUOTES, text)]


def split_paragraphs(text: str) -> list:
    return [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]


def segment(tale: str, n_scenes: int, by_paragraph: bool = False) -> dict:
    """by_paragraph: the author separated the scenes with blank lines (a Darija tale), keep his cut."""
    title, paragraphs = remove_title(split_paragraphs(tale))
    if len(paragraphs) == n_scenes or (by_paragraph and 3 <= len(paragraphs) <= n_scenes + 6):
        chunks = paragraphs                 # the author already cut the tale: one paragraph = one scene
    else:
        title, sentences = remove_title(split_sentences(tale))
        chunks = group_into_scenes(sentences, n_scenes)
    return {"title": title,
            "chunks": [{"id": i, "text": c, "quotes": find_quotes(c)} for i, c in enumerate(chunks, 1)]}
