"""Score the retriever on its own (MET-46, parts 2, 5 and 7). No API calls unless --claims is given.

    python scripts/rag/retriever_eval.py                    # calibration decisions as queries
    python scripts/rag/retriever_eval.py --split test       # once, at the end

Queries are decisions from the split with the ad's own words: the medium, the description and the quoted
ad copy, which is what a seller's post gives us. The index holds training decisions only. A decision is
dropped from a query's results when its advertiser shares the strict key with the query's advertiser.

Relevance comes from the articles the Board cited:
    family hit   a violation in a rule family the query decision violated
    article hit  a violation citing one of the same specific articles (7 and 32 are cited in almost every
                 violation, so they do not count)
Writes scripts/bench/results/rag/retriever_{split}.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts/bench/lib")]
import benchlib as B  # noqa: E402
from uyum.rag import facts as F  # noqa: E402
from uyum.rag import keys, search  # noqa: E402
from uyum.rules import base_article  # noqa: E402

RES = ROOT / "scripts/bench/results/rag"
GENERIC = {"7", "32"}


def specific(articles):
    return {base_article(a) for a in articles} - GENERIC


def queries(split):
    cases = B.case_index(B.read_jsonl(ROOT / "data/cases.jsonl"))
    out = []
    for d in B.decisions(B.read_jsonl(ROOT / f"data/dataset/{split}.jsonl"), cases):
        if not d["quotes"]:
            continue
        out.append(dict(d, respondent=cases[d["id"]]["respondent"], families=F.family(d["articles"]),
                        text=f"{d['medium']}\n{d['desc']}\n" + "\n".join(d["quotes"])))
    return out


def index_docs():
    cases = B.case_index(B.read_jsonl(ROOT / "data/cases.jsonl"))
    raw = B.decisions(B.read_jsonl(ROOT / "data/dataset/train.jsonl"), cases)
    for d in raw:
        d["respondent"] = cases[d["id"]]["respondent"]
        d["violation"] = d["y"].get("genel") == 1
        d["families"] = F.family(d["articles"])
    fx = {r["id"]: r for r in F.load(F.OUT / "facts_train.jsonl")} if (F.OUT / "facts_train.jsonl").exists() else {}
    facts = [dict(fx[d["id"]], respondent=d["respondent"], quotes=d["quotes"]) for d in raw if d["id"] in fx]
    return raw, facts


def judge(q, hits):
    fams, arts = set(q["families"]), specific(q["articles"])
    fam = [bool(d["violation"] and fams & set(d["families"])) for d in hits]
    art = [bool(d["violation"] and arts & specific(d["articles"])) for d in hits]
    return fam, art


def evaluate(qs, index, method, k=5, filter_advertiser=True, tfidf=None):
    viol = [q for q in qs if q["y"].get("genel") == 1 and q["families"]]
    viol_ids = {q["id"] for q in viol}
    rows = {"family_hit@1": [], "family_p@5": [], "family_hit@5": [], "article_hit@5": [], "article_p@5": [],
            "same_advertiser@5": [], "cleared_share@5": []}
    for q in qs:
        keep = (lambda d, q=q: not keys.shared(d["respondent"], q["respondent"])) if filter_advertiser else None
        if tfidf is not None:
            sims = tfidf.similarities([q["text"]])[0]
            order = [i for i in np.argsort(-sims) if keep is None or keep(index.docs[i])][:k]
            hits = [index.docs[i] for i in order]
        else:
            hits = [d for d, _ in index.search(q["text"], k=k, method=method, keep=keep)]
        rows["same_advertiser@5"].append(sum(keys.shared(d["respondent"], q["respondent"]) for d in hits))
        rows["cleared_share@5"].append(np.mean([not d["violation"] for d in hits]))
        if q["id"] in viol_ids:
            fam, art = judge(q, hits)
            rows["family_hit@1"].append(fam[0])
            rows["family_p@5"].append(np.mean(fam))
            rows["family_hit@5"].append(any(fam))
            rows["article_hit@5"].append(any(art))
            rows["article_p@5"].append(np.mean(art))
    out = {m: round(float(np.mean(v)), 3) for m, v in rows.items()}
    out["same_advertiser@5"] = int(np.sum(rows["same_advertiser@5"]))
    out["n_queries"], out["n_violation_queries"] = len(qs), len(viol)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="calib")
    ap.add_argument("--methods", default="tfidf," + ",".join(search.METHODS))
    ap.add_argument("--corpora", default="raw,facts")
    a = ap.parse_args()
    qs = queries(a.split)
    raw, facts = index_docs()
    print(f"{len(qs)} queries, index: {len(raw)} raw decisions, {len(facts)} fact records", flush=True)
    results = {}
    corpora = {"raw": search.Index(raw, search.raw_text, name="raw_train")}
    if facts and "facts" in a.corpora:
        corpora["facts"] = search.Index(facts, search.fact_text, name="facts_train")
    for cname, idx in corpora.items():
        tf = B.Retriever(idx.docs) if "tfidf" in a.methods and cname == "raw" else None
        for m in a.methods.split(","):
            if m == "tfidf" and tf is None:
                continue
            name = f"{cname} / {m}"
            results[name] = evaluate(qs, idx, m, tfidf=tf if m == "tfidf" else None)
            print(f"{name:28} {results[name]}", flush=True)
    # Part 7: what the advertiser filter removes, on the best raw setting.
    results["raw / hybrid, no advertiser filter"] = evaluate(qs, corpora["raw"], "hybrid", filter_advertiser=False)
    print("raw / hybrid, no advertiser filter", results["raw / hybrid, no advertiser filter"])
    RES.mkdir(parents=True, exist_ok=True)
    out = RES / f"retriever_{a.split}.json"
    if out.exists():
        results = json.loads(out.read_text(encoding="utf-8")) | results
    (RES / f"retriever_{a.split}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
