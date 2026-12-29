import json
from pathlib import Path

import numpy as np

from finder.evaluate import score, written
from finder.keywords import BM25
from finder.laws import LONGEST, cut, parse, plain
from finder.people import core
from finder.search import named

SOURCE = """% Testgesetz (TestG)

# Inhaltsübersicht

# § 1 – Frist

(1) Die Frist beträgt drei Monate.

(2) Sie beginnt

1. mit dem Tag der Abgabe,

2. sonst mit dem Umzug.

(+++ § 1: Zur Anwendung vgl. § 9 +++)

# § 2 – (weggefallen)

# §§ 3 bis 6 – (weggefallen)

# § 7a

| 1\\. | ab 2026 | 13,90 Euro |

# Anlage 1

Nicht dabei.
"""


def page_data(name: str) -> dict:
    text = Path(f"docs/data/{name}.js").read_text()
    return json.loads(text[text.index("=") + 1:text.rindex(";")])


def test_sections_are_found_and_repealed_ones_left_out():
    first, second = parse("TestG", SOURCE)
    assert (first.id, first.title, first.name) == ("TestG 1", "Frist", "§ 1 TestG")
    assert first.passages == ["(1) Die Frist beträgt drei Monate.", "(2) Sie beginnt\n1. mit dem Tag der Abgabe,\n2. sonst mit dem Umzug."]
    assert (second.number, second.title, second.text) == ("7a", "", "1. ab 2026 13,90 Euro")


def test_long_paragraphs_are_cut_and_nothing_is_lost():
    text = " ".join(["Der Mieter zahlt die vereinbarte Miete an den Vermieter."] * 40)
    pieces = cut(text)
    assert len(pieces) > 2 and all(len(p.split()) <= LONGEST for p in pieces) and " ".join(pieces) == text


def test_only_the_asking_part_of_a_letter_is_kept():
    letter = "Guten Tag. Ich wohne in Kiel. Mein Vermieter will mehr Geld. Darf er das? Vielen Dank."
    assert core(letter) == "Mein Vermieter will mehr Geld. Darf er das?"
    assert core("Keine Frage hier.") == ""


def test_a_typed_reference_is_understood():
    assert named("§ 573C bgb") == named("573c BGB") == "BGB 573c"
    assert named("kündigung nach 3 monaten") is None and named("§ 5 XYZ") is None


def test_keyword_search_finds_other_forms_of_a_word():
    assert BM25(["Die Kündigung der Wohnung", "Der Urlaub", "Das Gewerbe"])("Darf er Wohnungen kündigen?").argmax() == 0


def test_score_takes_the_best_of_several_right_sections():
    scores = np.array([[0.1, 0.9, 0.5], [0.9, 0.2, 0.1]])
    out = score(scores, [{"right": ["a", "c"]}, {"right": ["a"]}], ["a", "b", "c"])
    assert out["in_1"] == 0.5 and out["in_3"] == 1 and out["mrr"] == 0.75


def test_questions_point_to_sections_that_exist():
    known = {f"{law} {number}" for law, number, *_ in page_data("laws")["sections"]}
    practice, test, fresh = (written(group) for group in ("practice", "test", "fresh"))
    assert (len(practice), len(test), len(fresh)) == (75, 83, 40)
    assert all(r in known for q in practice + test + fresh for r in q["right"])
    assert not {q["en"] for q in practice} & {q["en"] for q in test}


def test_page_data_fits_together():
    data = page_data("laws")
    passages = sum(len(s[4]) for s in data["sections"])
    lines = sum(len(s[5]) for s in data["sections"] if len(s) > 5)
    assert lines == 2 * len(plain()) == 2 * 908
    assert len(data["laws"]) == 32 and len(data["sections"]) == 3990
    assert len(data["vectors"]) == -(-(passages + lines) * 384 // 3) * 4
    assert data["settings"] == json.loads(Path("settings.json").read_text())


def test_page_shows_the_measured_numbers():
    shown, measured = page_data("results"), json.loads(Path("results/fresh.json").read_text())
    for language in ("en", "de"):
        found = measured["shipped"][f"written_{language}"]
        assert shown["top5"][language] == round(found["in_5"] * found["questions"])
