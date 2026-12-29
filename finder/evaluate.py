"""How often is the right section near the top?

    python -m finder.evaluate practice base tuned     # to choose the method
    python -m finder.evaluate test base-bare base shipped-bare shipped       # once, at the end; writes results/test.json
    python -m finder.evaluate fresh base-bare base shipped-bare shipped      # once, with questions written after the search was finished
"""
import json
import sys
from pathlib import Path

import numpy as np

from finder import people
from finder.search import SETTINGS, Search, titles
from finder.translate import english


def written(group: str) -> list[dict]:
    """The questions in questions/*.txt. No right section means that these laws do not answer it."""
    out = []
    for line in Path(f"questions/{group}.txt").read_text().splitlines():
        if line and not line.startswith("#"):
            right, en, de = (part.strip() for part in line.split("|"))
            out.append({"en": en, "de": de, "right": [] if right == "-" else [r.strip() for r in right.split(";")]})
    return out


def score(scores: np.ndarray, questions: list[dict], ids: list[str]) -> dict:
    place = {name: i for i, name in enumerate(ids)}
    ranks = np.array([min(int((row > row[place[r]]).sum()) + 1 for r in q["right"]) for row, q in zip(scores, questions)])
    return {"questions": len(ranks), **{f"in_{k}": round(float((ranks <= k).mean()), 4) for k in (1, 3, 5, 10)}, "mrr": round(float((1 / ranks).mean()), 4)}


def main(group: str, versions: list[str]):
    mine = written(group)
    answerable, others = [q for q in mine if q["right"]], [q for q in mine if not q["right"]]
    out = {}
    for name in versions:
        # "shipped-bare" is the shipped model without the everyday lines
        version = name
        search = Search(name.removesuffix("-bare"), everyday=not name.endswith("-bare"))
        ids = [s.id for s in search.sections]
        real, table = people.load(set(ids)).get(group, []), titles()
        for q in real:
            q["en"] = english(q["de"], table)
        own: dict = {}
        for language in ("en", "de"):
            for name, questions in (("written", answerable), ("real", real)):
                if not questions:
                    continue
                texts = [q[language] for q in questions]
                meaning, shared = search.meaning(texts), search.shared(texts)
                kind = "keywords-bare" if version.endswith("-bare") else "keywords"
                out.setdefault(kind, {}).setdefault(f"{name}_{language}", score(shared, questions, ids))
                own[f"{name}_{language}_meaning"] = score(meaning, questions, ids)
                if version.startswith("shipped"):  # the finished search also counts shared words
                    own[f"{name}_{language}"] = score(meaning + SETTINGS["words"] * shared, questions, ids)
                for words in [0.05, 0.1, 0.2] if group == "practice" else []:
                    own[f"{name}_{language}_mixed_{words}"] = score(meaning + words * shared, questions, ids)
            if not others:
                continue
            tops = [search.meaning([q[language] for q in some]).max(1) for some in (answerable, others)]
            own[f"unsure_{language}"] = {"enough": SETTINGS["enough"], "answered": int((tops[0] >= SETTINGS["enough"]).sum()), "of": len(tops[0]),
                                         "turned_away": int((tops[1] < SETTINGS["enough"]).sum()), "of_others": len(tops[1])}
            if group == "practice":
                print(version, language, "best likeness, answerable:", np.round(np.sort(tops[0])[:12], 3), "others:", np.round(np.sort(tops[1])[::-1], 3))
        out[version] = own
    for version, own in out.items():
        for name, values in own.items():
            print(f"{version:9} {name:24}", " ".join(f"{k} {v}" for k, v in values.items()))
    Path("results").mkdir(exist_ok=True)
    Path(f"results/{group}.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:] or ["shipped"])
