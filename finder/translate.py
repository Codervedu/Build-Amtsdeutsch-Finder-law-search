"""Make English lessons and English test questions out of the German ones, with an open translation model.

    python -m finder.translate        # writes cache/english.json, about 10 minutes on four cores
"""
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

from finder import people
from finder.laws import CACHE, load

MODEL, REVISION = "Helsinki-NLP/opus-mt-de-en", "8df805fe209097a91f54aeb96721e05a4042658f"
LESSONS = 5000


def opening(section) -> str:
    """The title and the first sentence of a section."""
    text = re.sub(r"^\(\d+[a-z]*\) ", "", section.text.split("\n")[0])
    first = re.split(r"(?<=[a-zäöüß][.;]) (?=[A-ZÄÖÜ])", text)[0]
    return " ".join(first.split()[:60])


def wanted() -> list[str]:
    sections = load()
    groups = people.load({s.id for s in sections})
    questions = [q["de"] for group in ("test", "practice") for q in groups[group]] + [q["de"] for q in groups["training"][:LESSONS]]
    sentences = [s for q in questions for s in split(q)]
    return list(dict.fromkeys(sentences + [t for s in sections for t in (s.title, opening(s)) if t]))


def split(text: str) -> list[str]:
    return re.split(r"(?<=[.!?]) (?=[A-ZÄÖÜ0-9(])", text)


def english(text: str, table: dict[str, str]) -> str:
    return " ".join(table[s] for s in split(text))


def main():
    import torch
    from transformers import MarianMTModel, MarianTokenizer

    torch.set_num_threads(1)
    words, model = MarianTokenizer.from_pretrained(MODEL, revision=REVISION), MarianMTModel.from_pretrained(MODEL, revision=REVISION).eval()
    texts = sorted(wanted(), key=len)
    print(f"{len(texts):,} sentences", flush=True)
    begin, done, table = time.time(), 0, {}

    def work(some: list[str]):
        batch = words(some, return_tensors="pt", padding=True, truncation=True, max_length=200)
        with torch.inference_mode():
            out = model.generate(**batch, num_beams=1, do_sample=False, max_new_tokens=220)
        return dict(zip(some, words.batch_decode(out, skip_special_tokens=True)))

    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for part in pool.map(work, [texts[i:i + 32] for i in range(0, len(texts), 32)]):
            table |= part
            done += 1
            if done % 50 == 0:
                print(f"{len(table):6,} {time.time() - begin:4.0f} s", flush=True)
    (CACHE / "english.json").write_text(json.dumps(table, ensure_ascii=False, indent=0))


if __name__ == "__main__":
    main()
