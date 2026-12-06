"""Hybrid search over Board decisions (MET-46, part 5). Everything runs locally on CPU.

    bm25      Okapi BM25 over Turkish words cut to their first 6 letters (a cheap stem for an agglutinative language)
    dense     intfloat/multilingual-e5-base, cosine
    hybrid    reciprocal-rank fusion of the two
    +rerank   cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 reorders the fused top 30

Documents are dicts. `text_fn` turns one into the string that is indexed, so the same class searches raw
decisions or fact-pattern records (part 2). Filters run before ranking, so "closest cleared decision" and
"no decision from this advertiser" are exact.
"""
from __future__ import annotations

import functools
import hashlib
import os
import re
import threading
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data/rag/cache"
EMBED_MODEL = "intfloat/multilingual-e5-base"
RERANK_MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
METHODS = ("bm25", "dense", "hybrid", "hybrid+rerank")

_TR = str.maketrans({"İ": "i", "I": "ı"})
STOP = set("ve veya ile bir bu da de için olarak olan gibi en çok daha ya ki mi ne her o şu ise ama fakat".split())


def tokens(text: str, stem: int = 6) -> list[str]:
    words = re.findall(r"[0-9a-zçğıöşüâîû%]+", (text or "").translate(_TR).lower())
    return [w[:stem] for w in words if len(w) > 1 and w not in STOP]


class BM25:
    def __init__(self, texts: list[str], k1: float = 1.2, b: float = 0.75):
        from sklearn.feature_extraction.text import CountVectorizer

        self.vec = CountVectorizer(analyzer=tokens)
        tf = self.vec.fit_transform(texts).tocsc().astype(np.float32)
        n = tf.shape[0]
        df = np.diff(tf.indptr)
        self.idf = np.log(1 + (n - df + 0.5) / (df + 0.5)).astype(np.float32)
        length = np.asarray(tf.sum(1)).ravel()
        norm = k1 * (1 - b + b * length / length.mean())
        tf = tf.tocsr()
        rows = np.repeat(np.arange(n), np.diff(tf.indptr))
        tf.data = tf.data * (k1 + 1) / (tf.data + norm[rows])
        self.weights = tf.tocsc()

    def scores(self, query: str) -> np.ndarray:
        q = self.vec.transform([query])
        cols = q.indices
        if not len(cols):
            return np.zeros(self.weights.shape[0], np.float32)
        return np.asarray(self.weights[:, cols] @ (self.idf[cols] * q.data)).ravel()


def threads() -> int:
    """Torch threads for the local models: UYUM_THREADS, else all cores but one (os.cpu_count ignores CPU caps)."""
    return int(os.environ.get("UYUM_THREADS") or 0) or max(1, (os.cpu_count() or 4) - 1)


_models: dict = {}
_lock = threading.RLock()  # requests run concurrently; the shared tokenizer and model take one at a time


def _locked(fn):
    @functools.wraps(fn)
    def run(*args, **kwargs):
        with _lock:
            return fn(*args, **kwargs)
    return run


def _load(name, kind):
    if name not in _models:
        import torch
        from transformers import AutoModel, AutoModelForSequenceClassification, AutoTokenizer

        torch.set_num_threads(threads())
        cls = AutoModel if kind == "embed" else AutoModelForSequenceClassification
        _models[name] = (AutoTokenizer.from_pretrained(name), cls.from_pretrained(name).eval())
    return _models[name]


@_locked
def embed(texts: list[str], prefix: str, model: str = EMBED_MODEL, batch: int = 32) -> np.ndarray:
    import torch

    tok, net = _load(model, "embed")
    out = []
    with torch.inference_mode():
        for i in range(0, len(texts), batch):
            enc = tok([prefix + t for t in texts[i: i + batch]], padding=True, truncation=True, max_length=384,
                      return_tensors="pt")
            h = net(**enc).last_hidden_state
            m = enc["attention_mask"].unsqueeze(-1).float()
            v = (h * m).sum(1) / m.sum(1)
            out.append(torch.nn.functional.normalize(v, dim=-1).numpy())
    return np.concatenate(out) if out else np.zeros((0, 768), np.float32)


@_locked
def rerank(query: str, texts: list[str], model: str = RERANK_MODEL) -> np.ndarray:
    import torch

    tok, net = _load(model, "rerank")
    with torch.inference_mode():
        enc = tok([query] * len(texts), texts, padding=True, truncation=True, max_length=384, return_tensors="pt")
        return net(**enc).logits[:, 0].numpy()


def _rrf(*score_lists, k: int = 60) -> np.ndarray:
    total = np.zeros(len(score_lists[0]))
    for s in score_lists:
        ranks = np.empty(len(s))
        ranks[np.argsort(-s)] = np.arange(len(s))
        total += 1.0 / (k + ranks + 1)
    return total


class Index:
    def __init__(self, docs: list[dict], text_fn, name: str = "index", dense: bool = True):
        self.docs, self.text_fn = docs, text_fn
        self.texts = [text_fn(d) for d in docs]
        self.bm25 = BM25(self.texts)
        self.emb = self._embeddings(name) if dense else None

    def _embeddings(self, name):
        h = hashlib.sha1("\n\x00".join(self.texts).encode()).hexdigest()[:12]
        path = CACHE / f"{name}-{EMBED_MODEL.split('/')[-1]}-{h}.npy"
        if path.exists():
            return np.load(path)
        CACHE.mkdir(parents=True, exist_ok=True)
        e = embed(self.texts, "passage: ")
        np.save(path, e)
        return e

    def scores(self, query: str, method: str = "hybrid") -> np.ndarray:
        if method == "bm25":
            return self.bm25.scores(query)
        q = embed([query], "query: ")[0]
        dense = self.emb @ q
        if method == "dense":
            return dense
        return _rrf(self.bm25.scores(query), dense)

    def search(self, query: str, k: int = 5, method: str = "hybrid", keep=None, pool: int = 30):
        """Top k (doc, score) pairs. `keep(doc) -> bool` filters before ranking."""
        base = method.removesuffix("+rerank")
        s = self.scores(query, base).astype(float)
        if keep is not None:
            mask = np.array([bool(keep(d)) for d in self.docs])
            s = np.where(mask, s, -np.inf)
        order = [int(i) for i in np.argsort(-s) if np.isfinite(s[i])][: (pool if method.endswith("+rerank") else k)]
        if method.endswith("+rerank") and order:
            r = rerank(query, [self.texts[i] for i in order])
            order = [order[i] for i in np.argsort(-r)]
            s = dict(zip(order, sorted(r, reverse=True)))
            return [(self.docs[i], float(s[i])) for i in order[:k]]
        return [(self.docs[i], float(s[i])) for i in order[:k]]


# ---------------------------------------------------------------- what is indexed

def fact_text(r: dict) -> str:
    """A fact-pattern record (facts.record) as indexed text: claims, pattern and what decided it."""
    return "\n".join(x for x in [r.get("medium") or "", r.get("desc") or "", " | ".join(r.get("claims") or []),
                                 r.get("pattern") or "", r.get("decisive") or "", ", ".join(r.get("keywords") or [])] if x)


def raw_text(d: dict) -> str:
    """A benchlib decision record as indexed text: what MET-44/45 retrieved over."""
    return "\n".join([d.get("medium") or "", d.get("desc") or "", "\n".join(d.get("quotes") or []), d.get("find") or ""])
