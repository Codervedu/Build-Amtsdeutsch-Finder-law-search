"""Real questions that people asked German lawyers online, with the BGB sections the lawyers named in their answers.

The collection is GerLayQA (Büttner and Habernal, 2024). It is downloaded, used to train and to score, and not copied into this repo.
Lawyers name what matters for their answer, not every section that fits, so a search can be right and still count as wrong.
"""
import hashlib
import html
import json
import re
import urllib.request

from finder.laws import CACHE

ADDRESS = "https://huggingface.co/datasets/ViolaCamille/GerLayQA/resolve/7b7b14c5adab6841cdff9cd82340a61b018e234f/GerLayQA.json"
SIZES = {"test": 500, "practice": 500}


def core(text: str, most: int = 70) -> str:
    """The sentences that ask something, each with the sentence before it, because "Is that legal?" alone says nothing."""
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    sentences = re.split(r"(?<=[.!?]) (?=[A-ZÄÖÜ0-9(])", text)
    chosen: set[int] = set()
    for i, sentence in enumerate(sentences):
        if sentence.endswith("?"):
            chosen |= {max(i - 1, 0), i}
    out: list[str] = []
    for i in sorted(chosen):
        if len(" ".join([*out, sentences[i]]).split()) > most:
            break
        out.append(sentences[i])
    return " ".join(out)


def load(known: set[str]) -> dict[str, list[dict]]:
    """Three groups with no question in common: test, practice and training."""
    path = CACHE / "people.json"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(ADDRESS, path)
    rows = {}
    for row in json.loads(path.read_text()):
        text = core(row["Question_text"])
        right = [f"BGB {number.removeprefix('§').replace(' ', '')}" for number in row["Paragraphs"]]
        right = [r for r in dict.fromkeys(right) if r in known]
        if right and len(text.split()) >= 12:
            rows[hashlib.sha256(text.encode()).hexdigest()] = {"de": text, "right": right}
    order = [rows[key] for key in sorted(rows)]
    out = {}
    for group, size in SIZES.items():
        out[group], order = order[:size], order[size:]
    return {**out, "training": order}
