"""From a question to sections of law: by meaning, by shared words, or both."""
import json
import re
from pathlib import Path

import numpy as np

from finder.keywords import BM25
from finder.laws import CACHE, LAWS, Section, load, plain, topic

SETTINGS = json.loads(Path("settings.json").read_text()) if Path("settings.json").exists() else {"words": 0.0, "enough": 0.0}


def titles() -> dict[str, str]:
    """Rough English titles, made by a translation model."""
    path = CACHE / "english.json"
    return json.loads(path.read_text()) if path.exists() else {}


def shown(section: Section, passage: str, english: dict[str, str]) -> str:
    """What the model reads: the law, what this part of it is about, the title in both languages, and the passage."""
    title, passage = section.title, passage.replace("\n", " ")
    about = f"{topic(section)}, {topic(section, german=True)}" if topic(section) else LAWS[section.law][2]
    head = f"{section.law} ({about}): " + (f"{title} ({english[title]}). " if title in english else "")
    return head + passage


class Search:
    """With everyday=False the lines in plain/sections.txt are left out, to measure what they add."""

    def __init__(self, version: str, words: float | None = None, everyday: bool = True):
        from finder.embed import Embedder

        self.embed = Embedder(version)
        self.sections, english, lines = load(), titles(), plain() if everyday else {}
        # Each section has one row per passage, and one more for each of its two everyday lines.
        self.texts = [[shown(s, p, english) for p in s.passages] + list(lines.get(s.id, ())) for s in self.sections]
        self.starts = np.cumsum([0] + [len(own) for own in self.texts[:-1]])
        table = self.embed.cached([text for own in self.texts for text in own])
        self.table = np.round(table / np.abs(table).max(1, keepdims=True) * 127)  # as the page stores it
        self.table /= np.linalg.norm(self.table, axis=1, keepdims=True)
        self.keywords = BM25([" ".join([s.title, s.title, *lines.get(s.id, ()), LAWS[s.law][2], s.text]) for s in self.sections])
        self.words = SETTINGS["words"] if words is None else words

    def meaning(self, questions: list[str]) -> np.ndarray:
        """One row per question, one column per section: the likeness of its best passage."""
        return np.maximum.reduceat(self.embed(questions) @ self.table.T, self.starts, axis=1)

    def shared(self, questions: list[str]) -> np.ndarray:
        """Keyword scores, the best section of each question has 1."""
        rows = np.array([self.keywords(q) for q in questions])
        return rows / np.maximum(rows.max(1, keepdims=True), 1e-9)

    def scores(self, questions: list[str]) -> np.ndarray:
        return self.meaning(questions) + self.words * self.shared(questions)


def named(question: str) -> str | None:
    """"§ 573c BGB" typed as it is: the section itself."""
    match = re.fullmatch(r"\s*(?:§\s*)?(\d+[A-Za-z]?)\s+([A-Za-zÄÖÜäöü/]+\d?)\s*", question)
    laws = {law.lower(): law for law in LAWS}
    return f"{laws[match[2].lower()]} {match[1].lower()}" if match and match[2].lower() in laws else None
