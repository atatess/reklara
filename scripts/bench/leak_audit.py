"""Check the V1 and V2 splits for leaks between train, calibration and test (MET-45).

    python scripts/bench/leak_audit.py

V1's splits are the archived ones in runs/full/full/dataset. V2's are data/dataset (board-citations-v2).
Writes scripts/bench/results/leak_audit.json. The score check reads V1's test margins from
runs/full/full and V2's from the V2 run folder on Drive (V2_RUN overrides the path).

Checks
  1. Shared case IDs, advertiser groups and Board file numbers across splits.
  2. Exact and near-duplicate ad text (character 4-5-gram TF-IDF, cosine) across splits.
  3. Advertisers that appear in two splits under a stricter name key than uyum.dataset.advertiser_key.
  4. Test AUROC with and without the decisions whose advertiser is also in training.
  5. Pooled AUROC on calibration and test, to compare with V1's logged held-out AUROC of 0.920.
"""
from __future__ import annotations

import collections
import glob
import json
import os
import re
import sys
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from uyum.rag.keys import COMPANY, strict_key  # noqa: E402

V2_RUN = Path(os.environ.get("V2_RUN", "G:/My Drive/uyum_runs/board-v2-20261204-162706/full"))
RULES = ["genel", "ortulu_reklam", "indirim_fiyat", "ispat", "sunum"]
SPLITS = ("train", "calib", "test")
RUNS = {"V1": ROOT / "runs/full/full/dataset", "V2": ROOT / "data/dataset"}


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def norm(s):
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def respondent_index(cases):
    """decision id -> case, numbered the way dataset.build_examples numbers respondents."""
    out, seen = {}, {}
    for c in cases:
        n = seen[c["case_id"]] = seen.get(c["case_id"], 0) + 1
        out[c["case_id"] if n == 1 else f"{c['case_id']}#{n}"] = c
    return out


def audit_split(name, folder, by_decision):
    S = {s: read_jsonl(folder / f"{s}.jsonl") for s in SPLITS}
    dec = {s: {} for s in SPLITS}
    for s, rows in S.items():
        for r in rows:
            dec[s].setdefault(r["id"].rsplit(":", 1)[0], r)
    res = {"decisions": {s: len(v) for s, v in dec.items()}}
    pairs = (("train", "calib"), ("train", "test"), ("calib", "test"))

    # 1. IDs, groups and Board file numbers
    for key in ("case_id", "group"):
        sets = {s: {r[key] for r in dec[s].values()} for s in SPLITS}
        res[f"shared_{key}"] = {f"{a}&{b}": len(sets[a] & sets[b]) for a, b in pairs}
    files = {s: {by_decision[d]["file_no"] for d in dec[s] if d in by_decision} for s in SPLITS}
    res["shared_file_no"] = {f"{a}&{b}": len(files[a] & files[b]) for a, b in pairs}

    # 2. exact and near-duplicate text
    for fld in ("ad_text", "ad_description"):
        T = {s: {norm(r[fld]) for r in dec[s].values() if norm(r[fld])} for s in SPLITS}
        res[f"exact_duplicate_{fld}"] = {f"{a}&{b}": len(T[a] & T[b]) for a, b in pairs}
    docs = {s: [norm(r["ad_description"]) + " || " + norm(r["ad_text"]) for r in dec[s].values()] for s in SPLITS}
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(4, 5), min_df=2, sublinear_tf=True).fit(sum(docs.values(), []))
    X = {s: vec.transform(docs[s]) for s in SPLITS}
    near = {}
    for a, b in (("test", "train"), ("test", "calib"), ("calib", "train")):
        best = (X[a] @ X[b].T).toarray().max(1)
        near[f"{a}->{b}"] = {"max_similarity": round(float(best.max()), 3),
                             **{f">={t}": int((best >= t).sum()) for t in (0.9, 0.8, 0.7)}}
    res["near_duplicates"] = near

    # 3. advertisers shared across splits under the stricter key
    K = {s: collections.defaultdict(list) for s in SPLITS}
    for s in SPLITS:
        for d in dec[s]:
            if d in by_decision:
                K[s][strict_key(by_decision[d]["respondent"])].append(d)
    company = lambda ds: any(COMPANY.search(by_decision[d]["respondent"].lower()) for d in ds)
    shared = {}
    for a, b in (("test", "train"), ("test", "calib"), ("calib", "train")):
        hits = [(k, K[a][k], K[b][k]) for k in K[a] if k and k in K[b] and company(K[a][k]) and company(K[b][k])]
        shared[f"{a}->{b}"] = {
            "decisions": sum(len(h[1]) for h in hits), "of": len(dec[a]), "advertisers": len(hits),
            "examples": [{"key": k, a: by_decision[x[0]]["respondent"], b: by_decision[y[0]]["respondent"],
                          f"n_{a}": len(x), f"n_{b}": len(y)} for k, x, y in sorted(hits, key=lambda h: -len(h[1]))]}
    res["shared_advertisers_strict_key"] = shared
    leaked = {d for _, x, _ in [(k, K["test"][k], K["train"][k]) for k in K["test"]
                                if k and k in K["train"] and company(K["test"][k]) and company(K["train"][k])] for d in x}
    return res, leaked


def auroc_with_without(test_rows, margins, leaked):
    rows = [r for r in test_rows if r["rule"] in RULES]
    assert len(rows) == len(margins), (len(rows), len(margins))
    did = np.array([r["id"].rsplit(":", 1)[0] for r in rows])
    y = np.array([r["label"] for r in rows])
    rule = np.array([r["rule"] for r in rows])
    out_ = np.isin(did, list(leaked))
    res = {}
    for ru in RULES:
        s = rule == ru
        res[ru] = {"all": round(float(roc_auc_score(y[s], margins[s])), 4),
                   "without_shared_advertisers": round(float(roc_auc_score(y[s & ~out_], margins[s & ~out_])), 4),
                   "rows_removed": int((s & out_).sum())}
    return res


def main():
    by_decision = respondent_index(read_jsonl(ROOT / "data/cases.jsonl"))
    report, leaked = {}, {}
    for name, folder in RUNS.items():
        report[name], leaked[name] = audit_split(name, folder, by_decision)

    scores = {}
    v1_test = read_jsonl(RUNS["V1"] / "test.jsonl")
    scores["V1 LoRA"] = auroc_with_without(v1_test, np.load(ROOT / "runs/full/full/lora_test.npz")["margin"], leaked["V1"])
    pooled = {}
    for s in ("test", "calib"):
        rows = [r for r in read_jsonl(RUNS["V1"] / f"{s}.jsonl") if r["rule"] in RULES]
        m = np.load(ROOT / f"runs/full/full/lora_{s}.npz")["margin"]
        pooled[f"V1 LoRA {s}"] = round(float(roc_auc_score([r["label"] for r in rows], m)), 4)
    v2_files = {k: glob.glob(str(V2_RUN / f"{k}_test-*.npz")) for k in ("zeroshot", "lora")}
    if all(v2_files.values()):
        v2_test = read_jsonl(RUNS["V2"] / "test.jsonl")
        for k, label in (("zeroshot", "V2 frozen base"), ("lora", "V2 LoRA")):
            scores[label] = auroc_with_without(v2_test, np.load(v2_files[k][0])["margin"], leaked["V2"])
        for s in ("test", "calib"):
            rows = [r for r in read_jsonl(RUNS["V2"] / f"{s}.jsonl") if r["rule"] in RULES]
            for k, label in (("zeroshot", "V2 frozen base"), ("lora", "V2 LoRA")):
                m = np.load(glob.glob(str(V2_RUN / f"{k}_{s}-*.npz"))[0])["margin"]
                pooled[f"{label} {s}"] = round(float(roc_auc_score([r["label"] for r in rows], m)), 4)
    else:
        print(f"V2 margins not found under {V2_RUN}; skipping the V2 score check")
    report["test_auroc_with_and_without_shared_advertisers"] = scores
    report["pooled_auroc"] = pooled
    report["notes"] = [
        "V1 logged a held-out AUROC of 0.920 at its selected step. Its pooled test AUROC is lower, so the "
        "logged set was not the test split. V1's notebook is not archived, so its dev set cannot be confirmed.",
        "V2 chose its step on 300 grouped dev rows held out from training (training.log).",
    ]

    out = ROOT / "scripts/bench/results/leak_audit.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    for name in RUNS:
        r = report[name]
        sh = r["shared_advertisers_strict_key"]["test->train"]
        print(f"{name}: shared case IDs {r['shared_case_id']}, groups {r['shared_group']}, files {r['shared_file_no']}")
        print(f"    near-duplicates {r['near_duplicates']}")
        print(f"    test decisions whose advertiser is also in train: {sh['decisions']} of {sh['of']} ({sh['advertisers']} advertisers)")
    for label, res in scores.items():
        print(label, {k: f"{v['all']:.3f} -> {v['without_shared_advertisers']:.3f}" for k, v in res.items()})
    print("pooled", pooled)
    print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
