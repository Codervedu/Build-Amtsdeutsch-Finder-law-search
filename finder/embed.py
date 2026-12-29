"""Turn text into 384 numbers that stand for its meaning, on an ordinary processor."""
import hashlib
import json
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

MODEL = "hotchpotch/bekko-embedding-v1-a8m"
REVISIONS = {MODEL: "c721113d59a1d91b447450324f51c4b3332c924a", "hotchpotch/bekko-embedding-v1-a25m": "44f0b8af0f487acd0ccf1a7cb7ae7a29a6dfc09c"}
CACHE = Path("cache")
SHIPPED = Path("docs/data/model.js")
MAX_TOKENS = 256


def fetch(name: str, model: str = MODEL) -> Path:
    path = CACHE / model.split("/")[1] / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        urllib.request.urlretrieve(f"https://huggingface.co/{model}/resolve/{REVISIONS[model]}/{name}", part)
        part.rename(path)
    return path


class Embedder:
    """One of four versions of the model.

    base: as published. big: its larger sibling. tuned: after finder.train. shipped: tuned, then made small for the web page.
    """

    def __init__(self, version: str = "shipped"):
        import torch
        from tokenizers import Tokenizer
        from transformers import ModernBertModel

        self.version, self.torch = version, torch
        torch.set_num_threads(1)  # one batch per core is faster than all cores on one batch
        if version == "shipped":
            from finder.small import unpack

            self.model, self.tokenizer = unpack(SHIPPED)
        else:
            source = MODEL.replace("a8m", "a25m") if version == "big" else MODEL
            weights, config = fetch("model.safetensors", source), fetch("config.json", source)
            folder = CACHE / "tuned" if version == "tuned" else weights.parent
            self.model = ModernBertModel.from_pretrained(folder, dtype=torch.float32, attn_implementation="sdpa")
            self.tokenizer = Tokenizer.from_file(str(fetch("tokenizer.json", source)))
        self.model.eval()
        self.tokenizer.no_padding()
        self.tokenizer.enable_truncation(MAX_TOKENS)

    def __call__(self, texts: list[str], batch: int = 8) -> np.ndarray:
        """One row of length 1 per text. Similar lengths share a batch, so little work is wasted on padding."""
        ids = [e.ids for e in self.tokenizer.encode_batch(texts)]
        order = sorted(range(len(texts)), key=lambda i: len(ids[i]))
        rows = np.zeros((len(texts), self.model.config.hidden_size), dtype=np.float32)

        def work(chosen: list[int]):
            tokens = self.torch.zeros(len(chosen), len(ids[chosen[-1]]), dtype=self.torch.long)
            mask = self.torch.zeros_like(tokens)
            for row, i in enumerate(chosen):
                tokens[row, :len(ids[i])], mask[row, :len(ids[i])] = self.torch.tensor(ids[i]), 1
            with self.torch.inference_mode():
                hidden = self.model(input_ids=tokens, attention_mask=mask).last_hidden_state
                mean = (hidden * mask[..., None]).sum(1)
                rows[chosen] = self.torch.nn.functional.normalize(mean, dim=1).numpy()

        with ThreadPoolExecutor(os.cpu_count()) as pool:
            list(pool.map(work, [order[k:k + batch] for k in range(0, len(order), batch)]))
        return rows

    def cached(self, texts: list[str]) -> np.ndarray:
        """The same, but remembered on disk for as long as neither the model nor the texts change."""
        source = {"tuned": CACHE / "tuned/training.json", "shipped": SHIPPED}.get(self.version)
        state = source.read_bytes() if source else json.dumps(REVISIONS).encode()
        key = hashlib.sha256(state + "\0".join([str(MAX_TOKENS), *texts]).encode()).hexdigest()[:16]
        path = CACHE / f"{self.version}-{key}.npy"
        if not path.exists():
            np.save(path, self(texts))
        return np.load(path)
