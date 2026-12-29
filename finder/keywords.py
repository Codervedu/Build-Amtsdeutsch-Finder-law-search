"""Ordinary keyword search (BM25). It is the thing to beat, and also one part of the final search."""
import re
from collections import Counter
from functools import lru_cache

import numpy as np
import snowballstemmer
from scipy.sparse import csr_matrix

STOP = set("""i my me them you your he she his her a an and are as at be by can could do does did for from had has have how if in into is it its
may must of on or our other should that the their there they this to up us was we what when where which who with would will am not no any than
aber alle als also am an auch auf aus bei beim bis da dann darf das dass dem den denn der des die dies diese diesem diesen dieser dieses doch du durch ein eine einem
einen einer eines er es etwas für haben hat hatte ich ihm ihn ihr ihre im in ist ja kann kein keine können man mein meine meinem meinen meiner mich mir mit muss nach
nicht noch nun nur ob oder ohne sein seine sich sie sind so soll über um und uns unser unsere vom von vor war was wenn wer werden wie wir wird wo zu zum zur zwischen
abs absatz satz nr nummer""".split())
GERMAN = lru_cache(None)(snowballstemmer.stemmer("german").stemWord)
ENGLISH = lru_cache(None)(snowballstemmer.stemmer("english").stemWord)


def words(text: str) -> list[str]:
    """Whole words, cut back to their German or English stem."""
    found = [w for w in re.findall(r"[^\W\d_]{2,}", text.lower()) if w not in STOP]
    return [ENGLISH(GERMAN(w)) for w in found]


def chunks(text: str, size: int = 5) -> list[str]:
    """Every run of five letters inside a word, so that "Teig" is found in "Hefeteigruhe"."""
    found = []
    for word in re.findall(r"[^\W\d_]{2,}", text.lower()):
        if word not in STOP:
            found += [word[i:i + size] for i in range(max(1, len(word) - size + 1))]
    return found


class BM25:
    def __init__(self, texts: list[str], split=words, k: float = 1.2, b: float = 0.75):
        self.split, self.index = split, {}
        rows, columns, counts, lengths = [], [], [], []
        for row, text in enumerate(texts):
            tally = Counter(split(text))
            lengths.append(sum(tally.values()))
            for token, count in tally.items():
                rows.append(row), columns.append(self.index.setdefault(token, len(self.index))), counts.append(count)
        rows, counts, lengths = np.array(rows), np.array(counts, float), np.array(lengths, float)
        have = np.bincount(columns, minlength=len(self.index))
        rarity = np.log(1 + (len(texts) - have + 0.5) / (have + 0.5))
        weight = counts * (k + 1) / (counts + k * (1 - b + b * lengths[rows] / lengths.mean()))
        self.matrix = csr_matrix((weight * rarity[columns], (rows, columns)), (len(texts), len(self.index)))

    def __call__(self, query: str) -> np.ndarray:
        wanted = np.zeros(len(self.index))
        for token in self.split(query):
            if token in self.index:
                wanted[self.index[token]] += 1
        return self.matrix @ wanted
