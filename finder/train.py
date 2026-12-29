"""Teach a small language model that an everyday question and the section of law that settles it belong together.

Three kinds of lessons:
  - a real question to a lawyer, in German or machine-translated to English, and a BGB section the lawyer named
  - the title or first sentence of a section in English (machine-translated), and the German section, for all 32 laws
  - the everyday lines of plain/sections.txt and the German section

    python -m finder.train        # saves cache/tuned
"""
import argparse
import json
import random
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from tokenizers import Tokenizer
from transformers import ModernBertModel

from finder import people
from finder.embed import CACHE, Embedder, fetch
from finder.laws import load, plain
from finder.search import shown, titles
from finder.translate import LESSONS, english, opening

BLEND = 0.6  # how much of the trained weights to take, chosen on the practice questions
MOST = 5  # lessons per section and round, so that the few sections lawyers name all the time do not drown the others


class Lessons:
    def __init__(self, seed: int = 0):
        self.rng = random.Random(seed)
        self.sections, self.table, self.lines = load(), titles(), plain()
        self.passages = [[shown(s, p, self.table) for p in s.passages] for s in self.sections]
        place = {s.id: i for i, s in enumerate(self.sections)}
        asked = people.load(set(place))["training"]
        self.questions = defaultdict(list)
        base = Embedder("base")
        flat = [p for own in self.passages for p in own]
        start = np.cumsum([0] + [len(own) for own in self.passages])
        table = base.cached(flat)
        vectors = base.cached([q["de"] for q in asked])
        for n, q in enumerate(asked):
            texts = [q["de"]] + ([english(q["de"], self.table)] * 2 if n < LESSONS else [])
            for name in q["right"][:3]:
                i = place[name]
                best = int(np.argmax(table[start[i]:start[i + 1]] @ vectors[n]))  # the passage of the section that is closest to the question
                self.questions[i].append((texts, best))

    def round(self, size: int) -> list[list[tuple[str, str]]]:
        """Batches of (question, text to find), no section twice in a batch."""
        rng, lessons = self.rng, []
        for i, asked in self.questions.items():
            for texts, best in rng.sample(asked, min(MOST, len(asked))):
                lines = self.lines.get(self.sections[i].id)
                lessons.append((i, rng.choice(texts), rng.choice(lines) if lines and rng.random() < 0.3 else self.passages[i][best]))
        for i, s in enumerate(self.sections):
            first = self.table[opening(s)]
            title = self.table.get(s.title, "")
            text = rng.choice([title or first, first, f"{title}: {first}", s.title or opening(s)])
            lessons.append((i, text, self.passages[i][0]))
            if s.id in self.lines:
                en, de = self.lines[s.id]
                lessons += [(i, en, rng.choice([self.passages[i][0], de])), (i, de, rng.choice([self.passages[i][0], en]))]
        rng.shuffle(lessons)
        batches: list[dict] = [{} for _ in range(len(lessons) // size)]
        for i, question, passage in lessons:
            for _ in range(20):
                batch = rng.choice(batches)
                if i not in batch and len(batch) < size:
                    batch[i] = (question, passage)
                    break
        return [list(b.values()) for b in batches if len(b) > size // 2]


class Encoder(torch.nn.Module):
    def __init__(self):
        super().__init__()
        fetch("model.safetensors"), fetch("config.json")
        self.model = ModernBertModel.from_pretrained(CACHE / "bekko-embedding-v1-a8m", dtype=torch.float32, attn_implementation="sdpa")
        self.tokenizer = Tokenizer.from_file(str(fetch("tokenizer.json")))
        self.tokenizer.no_padding()
        self.tokenizer.enable_truncation(128)

    def forward(self, texts: list[str]) -> torch.Tensor:
        ids = [e.ids for e in self.tokenizer.encode_batch(texts)]
        tokens = torch.zeros(len(ids), max(map(len, ids)), dtype=torch.long)
        mask = torch.zeros_like(tokens)
        for row, own in enumerate(ids):
            tokens[row, :len(own)], mask[row, :len(own)] = torch.tensor(own), 1
        with torch.autocast("cpu", dtype=torch.bfloat16):  # half precision, twice as fast on recent processors
            hidden = self.model(input_ids=tokens, attention_mask=mask).last_hidden_state
        return torch.nn.functional.normalize((hidden.float() * mask[..., None]).sum(1), dim=1)


def blend(trained: ModernBertModel) -> ModernBertModel:
    """Between the published and the trained weights.

    Training on long letters to lawyers made short everyday questions a little worse. A mixture of both sets of weights keeps
    most of what each does well (Wortsman and others, 2022, "Robust fine-tuning of zero-shot models").
    """
    published = Encoder().model.state_dict()
    trained.load_state_dict({name: (1 - BLEND) * published[name] + BLEND * values for name, values in trained.state_dict().items()})
    return trained


def train(rounds: int, size: int, rate: float):
    begin = time.time()
    torch.manual_seed(0)
    lessons = Lessons()
    torch.set_num_threads(4)
    encoder = Encoder()
    # The word table stays as it is. That keeps rare words intact and lets the web page ship a cut-down table.
    encoder.model.embeddings.tok_embeddings.weight.requires_grad = False
    weights = [p for p in encoder.parameters() if p.requires_grad]
    optimiser = torch.optim.AdamW(weights, lr=rate, weight_decay=0.01)
    plan = [batch for _ in range(rounds) for batch in lessons.round(size)]
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimiser, rate, total_steps=len(plan) + 1, pct_start=0.1, anneal_strategy="linear")
    recent: list[float] = []
    print(f"{len(plan)} batches of {size}, ready after {time.time() - begin:.0f} s", flush=True)
    for step, batch in enumerate(plan, 1):
        likeness = encoder([a for a, _ in batch]) @ encoder([b for _, b in batch]).T / 0.05
        right = torch.arange(len(batch))
        loss = (torch.nn.functional.cross_entropy(likeness, right) + torch.nn.functional.cross_entropy(likeness.T, right)) / 2
        optimiser.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(weights, 1.0)
        optimiser.step()
        schedule.step()
        recent.append(loss.item())
        if step % 20 == 0:
            print(f"step {step:4}/{len(plan)}  loss {np.mean(recent[-20:]):.3f}  {time.time() - begin:4.0f} s", flush=True)
    blend(encoder.model).save_pretrained(CACHE / "tuned")
    record = json.dumps({"sections_with_questions": len(lessons.questions), "pairs": sum(map(len, plan)), "steps": len(plan), "blend": BLEND,
                         "minutes": round((time.time() - begin) / 60, 1)}) + "\n"
    for place in (CACHE / "tuned", Path("results")):
        (place / "training.json").write_text(record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=4)
    parser.add_argument("--size", type=int, default=64)
    parser.add_argument("--rate", type=float, default=2e-4)
    options = parser.parse_args()
    train(options.rounds, options.size, options.rate)
