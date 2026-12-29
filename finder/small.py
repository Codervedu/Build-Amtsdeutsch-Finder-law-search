"""Make the trained model small enough for a web page, and read it back.

The published model is 212 MB, and 93% of that is a table with a row for each of 256,000 word pieces in over 100 languages.
German and English need about one piece in five. Dropping the rest and storing small whole numbers instead of fractions
leaves 26 MB.

    python -m finder.small
"""
import base64
import json
import re
from collections import Counter

import numpy as np

from finder.embed import CACHE, SHIPPED, fetch

COMMON = {"en": 30_000, "de": 30_000}  # words that must stay whole, whether or not the laws use them


def join(word: str, ids: dict, rank: dict) -> list[str]:
    """Byte-pair encoding of one word. Returns every piece used on the way, not only the final ones."""
    parts = list(word)
    used = list(parts)
    while len(parts) > 1:
        best = min(range(len(parts) - 1), key=lambda i: rank.get((parts[i], parts[i + 1]), 1 << 40))
        if (parts[best], parts[best + 1]) not in rank:
            break
        parts[best:best + 2] = [parts[best] + parts[best + 1]]
        used.append(parts[best])
    return [p for p in used if p in ids]


def choose(texts: list[str], tokenizer: dict) -> tuple[list[str], list[tuple[str, str]]]:
    """Every piece needed for the words in the laws and for common German and English words."""
    from wordfreq import top_n_list

    ids = tokenizer["model"]["vocab"]
    merges = [tuple(m) for m in tokenizer["model"]["merges"]]
    rank = {}
    for i, pair in enumerate(merges):
        rank.setdefault(pair, i)
    keep = {p for p, i in ids.items() if i < 5 or re.fullmatch(r"<0x..>", p)}
    keep |= {p for p in ids if len(p) == 1 and ord(p) < 0x250} | {"▁", "€", "–", "„", "“", "”", "’", "•", "²", "³"} & set(ids)
    count = Counter(word for text in texts for word in text.split())
    known = {word for word, n in count.items() if n >= 3} | set(top_n_list("en", COMMON["en"]))
    for word in top_n_list("de", COMMON["de"]):
        known |= {word, word.capitalize()}  # German nouns have a capital letter, but people often leave it out
    for word in known:
        keep.update(join("▁" + word, ids, rank))
    pieces = sorted(keep, key=ids.get)
    assert len(pieces) < 65_536
    return pieces, [pair for pair in merges if pair[0] in keep and pair[1] in keep and "".join(pair) in keep]


def pack(texts: list[str]) -> dict:
    from safetensors.torch import load_file

    tokenizer = json.loads(fetch("tokenizer.json").read_text())
    pieces, merges = choose(texts, tokenizer)
    place = {p: i for i, p in enumerate(pieces)}
    state = {k.removesuffix(".weight").removeprefix("model."): v.float().numpy() for k, v in load_file(CACHE / "tuned/model.safetensors").items()}
    words = "embeddings.tok_embeddings"
    state[words] = state[words][[tokenizer["model"]["vocab"][p] for p in pieces]]
    tables, parts = [], []
    for name, values in state.items():
        values = np.atleast_2d(values)
        top = 7 if name == words else 127
        scale = np.maximum(np.abs(values).max(1), 1e-12) / top
        if name == words:  # so few steps fit better if the largest values are cut off a little: take the cut with the smallest error
            tries = [scale * part for part in np.arange(0.4, 1.01, 0.05)]
            errors = [((np.clip(np.round(values / s[:, None]), -top, top) * s[:, None] - values) ** 2).sum(1) for s in tries]
            scale = np.take_along_axis(np.array(tries), np.argmin(errors, 0)[None], 0)[0].astype(np.float32)
        whole = np.clip(np.round(values / scale[:, None]), -top, top).astype(np.int8)
        if name == words:  # two numbers from -7 to 7 share a byte
            whole = ((whole[:, ::2] + 8) | (whole[:, 1::2] + 8) << 4).astype(np.uint8)
        for s, row in zip(scale.astype("<f4"), whole):
            parts += [s.tobytes(), row.tobytes()]
        tables.append({"name": name, "rows": values.shape[0], "columns": values.shape[1], "bits": 4 if name == words else 8})
    pairs = np.array([[place[a], place[b]] for a, b in merges], dtype="<u2")
    text = lambda data: base64.b64encode(data).decode()
    return {"pieces": pieces, "pairs": text(pairs.tobytes()), "tables": tables, "weights": text(b"".join(parts))}


def unpack(path=SHIPPED):
    """The small model as the web page has it, for Python."""
    import torch
    from tokenizers import Tokenizer, models, normalizers, pre_tokenizers, processors
    from transformers import ModernBertConfig, ModernBertModel

    packed = json.loads(path.read_text().partition("=")[2].rstrip().rstrip(";"))
    data, at, state = base64.b64decode(packed["weights"]), 0, {}
    for table in packed["tables"]:
        kind = np.dtype([("scale", "<f4"), ("whole", "i1" if table["bits"] == 8 else "u1", table["columns"] * table["bits"] // 8)])
        rows = np.frombuffer(data, kind, table["rows"], at)
        at += kind.itemsize * table["rows"]
        whole = rows["whole"]
        if table["bits"] == 4:
            whole = np.stack([whole & 15, whole >> 4], axis=2).reshape(len(whole), -1).astype(np.float32) - 8
        values = rows["scale"][:, None] * whole.astype(np.float32)
        state[f"{table['name']}.weight"] = torch.tensor(values[0] if table["rows"] == 1 else values)
    pieces = packed["pieces"]
    pairs = np.frombuffer(base64.b64decode(packed["pairs"]), "<u2").reshape(-1, 2)
    vocabulary = {p: i for i, p in enumerate(pieces)}
    tokenizer = Tokenizer(models.BPE(vocabulary, [(pieces[a], pieces[b]) for a, b in pairs], byte_fallback=True, unk_token="<unk>", fuse_unk=True))
    tokenizer.normalizer = normalizers.Replace(" ", "▁")
    tokenizer.pre_tokenizer = pre_tokenizers.Metaspace("▁", "always", True)
    tokenizer.post_processor = processors.TemplateProcessing(single="<bos> $A <eos>", special_tokens=[("<bos>", 2), ("<eos>", 1)])
    settings = json.loads((path.parent / "model-config.json").read_text())
    model = ModernBertModel(ModernBertConfig(**{**settings, "vocab_size": len(pieces)}))
    missing, extra = model.load_state_dict(state, strict=False)
    assert not extra and not [m for m in missing if "rotary" not in m], (missing, extra)
    return model.float(), tokenizer


if __name__ == "__main__":
    from finder.laws import load
    from finder.search import shown, titles

    english = titles()
    texts = [shown(s, p, english) for s in load() for p in s.passages]
    packed = pack(texts)
    SHIPPED.parent.mkdir(parents=True, exist_ok=True)
    SHIPPED.write_text(f"window.MODEL={json.dumps(packed, ensure_ascii=False, separators=(',', ':'))};\n")
    config = json.loads(fetch("config.json").read_text())
    (SHIPPED.parent / "model-config.json").write_text(json.dumps(config, indent=1) + "\n")
    print(f"{len(packed['pieces']):,} word pieces, {SHIPPED.stat().st_size / 1e6:.1f} MB")
