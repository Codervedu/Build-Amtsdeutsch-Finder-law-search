"""Record what the Python model says, so that the TypeScript copy can be tested against it: python tools/shared_case.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from finder.evaluate import written  # noqa: E402
from finder.search import Search  # noqa: E402

TEXTS = [
    "How much notice do I have to give when I move out?",
    "Darf mein Vermieter die Kaution behalten, wenn 2 Lampen fehlen?",
    "§ 573c Abs. 1 S. 2 BGB – „Kündigungsfrist“ // ca. 1.860 €",
    "Świętokrzyskie 東京 🚒 x",
    "Miete",
    "Mein Chef zahlt seit drei Monaten nicht und meldet sich auch auf Briefe nicht mehr. " * 6,
]
if __name__ == "__main__":
    search = Search("shipped")
    cases = [{"text": t.strip(), "pieces": search.embed.tokenizer.encode(t.strip()).tokens,
              "vector": [round(float(v), 6) for v in search.embed([t.strip()])[0]]} for t in TEXTS]
    questions = [q[language] for q in written("practice")[:20] for language in ("en", "de")]
    tops = [{"question": q, "ids": [search.sections[i].id for i in (-row).argsort(kind="stable")[:3]]} for q, row in zip(questions, search.scores(questions))]
    Path("web/test/shared_case.json").write_text(json.dumps({"cases": cases, "tops": tops}, ensure_ascii=False) + "\n")
