"""Judge whether retrieved decisions are useful precedents (MET-46, parts 2, 3, 5 and 6).

    python scripts/rag/judge.py retriever --n 120 --budget 1     # calibration queries, top 3 per method
    python scripts/rag/judge.py citations --budget 0.3           # precedents cited by the explain step

The article-overlap metrics in retriever_eval.py saturate: most violations share a rule family with most
others. Here a second model reads the query decision's findings and a retrieved decision and grades it:
2 same legal issue and similar facts, 1 same rule area but different facts, 0 unrelated. The judge is
Muse Spark 1.3 (a different model from the Ember extractor) and sees only public Board decisions, written
out from the raw text, not from the extracted fact records.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts/bench/lib"), str(ROOT / "scripts/rag")]
import benchlib as B  # noqa: E402
import retriever_eval as R  # noqa: E402
from uyum.rag import keys, llm, retrieve, search  # noqa: E402

RES = ROOT / "scripts/bench/results/rag"
JUDGE = "meta/muse-spark-1.3-contributor"
SYSTEM = (
    "Reklam Kurulu kararlarını karşılaştırıyorsun. A, incelenen reklama ilişkin karardır; B, arama sonucunda bulunan "
    "geçmiş bir karardır. B, A'daki reklamı değerlendiren biri için emsal olarak ne kadar yararlı? "
    "2: aynı hukuki sorun ve benzer olgular (ör. ikisinde de influencer paylaşımında reklam ibaresi yok). "
    "1: aynı kural alanı ama farklı olgular. 0: ilgisiz. Yalnızca şu JSON'u ver: {\"puan\": 0|1|2}"
)


def describe(d, cases):
    c = cases[d["id"]]
    outcome = "İHLAL" if d["y"].get("genel") == 1 else "İHLAL YOK"
    return "\n".join([f"Mecra: {d['medium']}", f"Reklam: {B._clip(d['desc'], 300)}",
                      "Alıntı: " + (B._clip(' | '.join(d['quotes']), 500) or '-'),
                      f"Tespit: {B._clip(d['find'], 700)}", f"Sonuç: {outcome} (Madde {', '.join(d['articles'][:8]) or '-'})",
                      f"Gerekçe: {B._clip(c.get('decision'), 500)}"])


class Judge:
    def __init__(self, path, budget):
        self.path, self.budget, self.spent, self.lock = path, budget, 0.0, threading.Lock()
        self.cache = {}
        if path.exists():
            self.cache = {(r["a"], r["b"]): r["score"] for r in B.read_jsonl(path) if r.get("score") is not None}
        self.key = llm.api_key()

    def __call__(self, pairs):
        """pairs: [(a_id, b_id, a_text, b_text)] -> {(a_id, b_id): score}"""
        todo = list({(a, b): (a, b, ta, tb) for a, b, ta, tb in pairs if (a, b) not in self.cache}.values())

        def one(p):
            a, b, ta, tb = p
            if self.spent >= self.budget:
                return
            res = llm.chat([{"role": "system", "content": SYSTEM},
                            {"role": "user", "content": f"A (incelenen):\n{ta}\n\nB (bulunan):\n{tb}"}],
                           model=JUDGE, effort="low", key=self.key, max_tokens=4000)
            obj = llm.json_object(res.get("text")) or {}
            s = obj.get("puan") if isinstance(obj, dict) else None
            s = int(s) if str(s) in ("0", "1", "2") else None
            with self.lock:
                self.spent += (res.get("usage") or {}).get("cost") or 0
                self.cache[a, b] = s
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"a": a, "b": b, "score": s}) + "\n")

        with ThreadPoolExecutor(16) as ex:
            list(ex.map(one, todo))
        print(f"judged {len(todo)} pairs, ${self.spent:.3f}", flush=True)
        return self.cache


def retriever(n, budget, split="calib", k=3):
    cases = B.case_index(B.read_jsonl(ROOT / "data/cases.jsonl"))
    qs = [q for q in R.queries(split) if q["y"].get("genel") == 1]
    random.Random(0).shuffle(qs)
    qs = qs[:n]
    raw, facts = R.index_docs()
    raw_idx = search.Index(raw, search.raw_text, name="raw_train")
    fact_idx = search.Index(facts, search.fact_text, name="facts_train")
    tf = B.Retriever(raw)
    by_id = {d["id"]: d for d in raw}

    # Part 3 at retrieval level: claims from the ad's own words, then the closest violation per claim.
    cpath = RES / f"claims_{split}_queries.jsonl"
    have = {r["id"]: r["claims"] for r in B.read_jsonl(cpath)} if cpath.exists() else {}
    key = llm.api_key()
    for q in qs:
        if q["id"] not in have:
            item = {"medium": q["medium"], "description": q["desc"], "caption": "\n".join(q["quotes"])}
            cl, _ = retrieve.claims(item, key=key)
            have[q["id"]] = cl
            with open(cpath, "a", encoding="utf-8") as f:
                f.write(json.dumps({"id": q["id"], "claims": cl}, ensure_ascii=False) + "\n")

    runs = {}
    for q in qs:
        other = lambda d, q=q: not keys.shared(d["respondent"], q["respondent"])
        sims = tf.similarities([q["text"]])[0]
        runs.setdefault("raw / tfidf (MET-45)", {})[q["id"]] = [raw[i]["id"] for i in np.argsort(-sims) if other(raw[i])][:k]
        for name, idx, m in (("raw / hybrid", raw_idx, "hybrid"), ("facts / bm25", fact_idx, "bm25"),
                             ("facts / hybrid", fact_idx, "hybrid"), ("facts / hybrid+rerank", fact_idx, "hybrid+rerank")):
            runs.setdefault(name, {})[q["id"]] = [d["id"] for d, _ in idx.search(q["text"], k=k, method=m, keep=other)]
        for m in ("hybrid", "hybrid+rerank"):
            matches = retrieve.for_claims(fact_idx, have[q["id"]], respondent=q["respondent"], compliant=False, method=m)
            ids = [v["id"] for _, v, _ in matches if v][:k]
            runs.setdefault(f"claims / {m}", {})[q["id"]] = ids
    qtext = {q["id"]: describe(q, cases) for q in qs}
    pairs = [(qid, bid, qtext[qid], describe(by_id[bid], cases)) for run in runs.values() for qid, ids in run.items()
             for bid in ids]
    scores = Judge(RES / f"judge_retriever_{split}.jsonl", budget)(pairs)
    out = {}
    for name, run in runs.items():
        top1 = [scores.get((q, ids[0])) for q, ids in run.items() if ids]
        best = [max([scores.get((q, b)) or 0 for b in ids] or [0]) for q, ids in run.items()]
        allk = [scores.get((q, b)) for q, ids in run.items() for b in ids]
        out[name] = {"top1_mean": _mean(top1), "top1_is_2": _mean([s == 2 for s in top1 if s is not None]),
                     f"any_2_in_top{k}": _mean([b == 2 for b in best]), f"mean_top{k}": _mean(allk),
                     "n_queries": len(run), "n_empty": sum(not ids for ids in run.values())}
        print(f"{name:26} {out[name]}")
    # Paired bootstrap over queries against the MET-45 retriever: share of queries whose top result is judged 2.
    base = "raw / tfidf (MET-45)"
    top2 = lambda name, q: float(bool(runs[name][q]) and scores.get((q, runs[name][q][0])) == 2)
    rng, qids = np.random.default_rng(0), list(runs[base])
    for name in runs:
        if name == base:
            continue
        d = np.array([top2(name, q) - top2(base, q) for q in qids])
        boots = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(2000)]
        out[name]["top1_is_2_vs_tfidf_5_50_95"] = [round(float(np.percentile(boots, p)), 3) for p in (5, 50, 95)]
        print(f"{name:26} top-1 judged 2, minus TF-IDF (5/50/95%): {out[name]['top1_is_2_vs_tfidf_5_50_95']}")
    (RES / f"judge_retriever_{split}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    (RES / f"judge_retriever_{split}_runs.json").write_text(json.dumps(runs, indent=0), encoding="utf-8")


def _mean(xs):
    xs = [float(x) for x in xs if x is not None]
    return round(float(np.mean(xs)), 3) if xs else None


def citations(budget):
    """Is each precedent the explain step cited about the same issue as the post?"""
    cases = B.case_index(B.read_jsonl(ROOT / "data/cases.jsonl"))
    raw = {d["id"]: d for d in B.decisions(B.read_jsonl(ROOT / "data/dataset/train.jsonl"), cases)}
    calib = {d["id"]: d for d in B.decisions(B.read_jsonl(ROOT / "data/dataset/calib.jsonl"), cases)}
    drafts = {r["id"]: r for r in B.read_jsonl(ROOT / "scripts/bench/data/t3.jsonl")}
    recs = B.read_jsonl(RES / "ember-low__explain.jsonl")
    pairs = []
    for r in recs:
        if r["set"] == "drafts":
            d = drafts[r["id"]]
            issue = d["note"] if d["version"] == "before" else "Bu paylaşım düzeltilmiş hâlidir; Kurul açısından sorun beklenmez."
            a = f"Mecra: {d['medium']}\nPaylaşım: {d['caption'] or ''} {d.get('image_text') or ''}\nSorun: {issue}"
        else:
            a = describe(calib[r["id"]], cases)
        pairs += [(r["id"], b, a, describe(raw[b], cases)) for b in r["cited_ids"]]
    scores = Judge(RES / "judge_citations.jsonl", budget)(pairs)

    def group(r):
        if r["set"] != "drafts":
            return "board, violation" if calib[r["id"]]["y"].get("genel") == 1 else "board, cleared"
        return {"before": "drafts, violating", "after": "drafts, fixed"}.get(drafts[r["id"]]["version"], "drafts, clean")

    out = {}
    for version in ("drafts, violating", "drafts, fixed", "drafts, clean", "board, violation", "board, cleared"):
        rs = [r for r in recs if group(r) == version]
        cited = [scores.get((r["id"], b)) for r in rs for b in r["cited_ids"]]
        out[version] = {"explained": len(rs), "with_citation": sum(bool(r["cited_ids"]) for r in rs),
                        "citations": len(cited), "judged_2": sum(s == 2 for s in cited), "judged_1": sum(s == 1 for s in cited),
                        "judged_0": sum(s == 0 for s in cited),
                        "invalid_numbers": sum(len(r["cites"]) - len(r["cited_ids"]) for r in rs)}
    print(json.dumps(out, indent=1))
    (RES / "judge_citations.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["retriever", "citations"])
    ap.add_argument("--n", type=int, default=120)
    ap.add_argument("--budget", type=float, default=1.0)
    ap.add_argument("--split", default="calib")
    a = ap.parse_args()
    if a.mode == "retriever":
        retriever(a.n, a.budget, a.split)
    else:
        citations(a.budget)


if __name__ == "__main__":
    main()
