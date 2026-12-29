"""Write everything the web page needs into docs/data: python -m finder.export"""
import base64
import json
from pathlib import Path

import numpy as np

from finder.laws import LAWS, plain
from finder.search import SETTINGS, Search, titles

OUT = Path("docs/data")
DATE = "2026-12-25"  # when the source last looked at gesetze-im-internet.de, see REVISION in laws.py

if __name__ == "__main__":
    search, english, lines = Search("shipped"), titles(), plain()
    data = {
        "settings": SETTINGS,
        "date": DATE,
        "laws": {law: {"page": page, "name": name, "german": Path(f"cache/laws/{law.replace('/', '_')}.md").read_text().split("\n")[0].lstrip("% ").split("  (")[0].removesuffix("1)")}
                 for law, (_, page, name) in LAWS.items()},
        "sections": [[s.law, s.number, s.title, english.get(s.title, ""), s.passages, *([lines[s.id]] if s.id in lines else [])] for s in search.sections],
        "vectors": base64.b64encode(np.round(search.table / np.abs(search.table).max(1, keepdims=True) * 127).astype(np.int8).tobytes()).decode(),
    }
    path = OUT / "laws.js"
    path.write_text(f"window.LAWS={json.dumps(data, ensure_ascii=False, separators=(',', ':'))};\n")
    print(f"{len(search.sections):,} sections, {sum(map(len, search.texts)):,} rows, {path.stat().st_size / 1e6:.1f} MB")

    test, fresh = (json.loads(Path(f"results/{group}.json").read_text()) for group in ("test", "fresh"))
    names = {"keywords-bare": "Shared words only", "base-bare": "Language model as downloaded",
             "shipped-bare": "Trained, plus shared words", "shipped": "The same, plus everyday lines"}

    def count(measured: dict, version: str, group: str, top: str) -> int:
        found = measured[version].get(group) or measured[version][f"{group}_meaning"]
        return round(found[top] * found["questions"])

    def both(measured: dict, version: str) -> dict:  # the page shows five sections, so these are the ones that count
        return {language: count(measured, version, f"written_{language}", "in_5") for language in ("en", "de")}

    unsure = test["shipped"]["unsure_en"]
    shown = {"questions": fresh["shipped"]["written_en"]["questions"],
             "rows": [{"name": name, **both(fresh, version), **({"own": True} if version == "shipped" else {})} for version, name in names.items()],
             "top5": both(fresh, "shipped"),
             "earlier": {"questions": test["shipped"]["written_en"]["questions"], **both(test, "shipped")},
             "unsure": {"away": unsure["turned_away"], "others": unsure["of_others"], "kept": unsure["answered"], "of": unsure["of"]},
             "real": {"questions": test["shipped"]["real_de"]["questions"], "first10": count(test, "shipped", "real_de", "in_10"),
                      "words": count(test, "keywords-bare", "real_de", "in_10")}}
    (OUT / "results.js").write_text(f"window.RESULTS={json.dumps(shown, ensure_ascii=False)};\n")
