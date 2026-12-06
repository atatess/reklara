"""End-to-end test of each retrieval part on Muse Ember at low effort (MET-46).

    python scripts/rag/evaluate.py run --arms law-reg,law-full --budget 3
    python scripts/rag/evaluate.py explain --budget 1      # part 6
    python scripts/rag/evaluate.py score                    # no network, every table
    python scripts/rag/evaluate.py test --arms law-full,<best> --budget 2   # once, at the end

The sets are the MET-45 ones: 82 draft posts and 106 calibration decisions with the ad's own words (test: 162).
Baselines are the MET-45 Ember runs: rule cards only (`norag`) and rule cards with the nearest decisions by
character TF-IDF (`tfidf-rag`).

Arms, each adding one part:
    cards                      rule cards only, as MET-45's norag (the test baseline: MET-45 ran norag on calibration only)
    law-reg                    part 1: plus the whole regulation with effective dates
    law-full                   part 1: plus Law 6502 and the Board's guidelines
    law-full+post5             parts 2, 5, 7: plus the 5 closest fact-pattern records to the whole post
    law-full+claims            part 3: plus, for each claim, the closest violation in its rule family
    law-full+claims+compliant  part 4: plus the closest cleared decision and each violation's compliant version
    cards+post5                parts 2, 5, 7 without part 1: rule cards and the 5 closest fact-pattern records
    law-full+post5+compliant   part 4 on the best arm: plus the closest cleared decision and each violation's fix
Part 6 (`explain`) takes the flagged rules from one arm's verdict and asks a second call to explain and cite.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts/bench"), str(ROOT / "scripts/bench/lib"), str(ROOT / "scripts/rag")]
import api_rag as A  # noqa: E402
import benchlib as B  # noqa: E402
from uyum.rag import facts as F  # noqa: E402
from uyum.rag import law, llm, prompt, retrieve, search  # noqa: E402

RES = ROOT / "scripts/bench/results/rag"
MODEL, EFFORT = "meta/muse-ember", "low"
TODAY = "2026-12-05"
METHOD = "hybrid"
ARMS = {
    "cards": {"law": ()},
    "law-reg": {"law": ("regulation",)},
    "law-full": {"law": ("regulation", "law", "guidelines")},
    "law-full+post5": {"law": ("regulation", "law", "guidelines"), "ctx": "post5"},
    "law-full+claims": {"law": ("regulation", "law", "guidelines"), "ctx": "claims"},
    "law-full+claims+compliant": {"law": ("regulation", "law", "guidelines"), "ctx": "claims+compliant"},
    "cards+post5": {"law": (), "ctx": "post5"},
    "law-full+post5+compliant": {"law": ("regulation", "law", "guidelines"), "ctx": "post5+compliant"},
}

_cases = None


def cases():
    global _cases
    if _cases is None:
        _cases = B.case_index(B.read_jsonl(ROOT / "data/cases.jsonl"))
    return _cases


def items(split="calib"):
    board = A.board_items(split, n=90 if split == "calib" else 120, seed=0 if split == "calib" else 1)
    for it in board:
        c = cases()[it["id"]]
        it["ad_date"] = c.get("ad_date") or c.get("meeting_date")
        it["respondent"] = c.get("respondent") or ""
    drafts = A.draft_items() if split == "calib" else []
    for it in drafts:
        it["ad_date"], it["respondent"] = TODAY, ""
    return drafts + board


_index = None


def index():
    global _index
    if _index is None:
        recs = F.load(F.OUT / "facts_train.jsonl")
        for r in recs:
            r["respondent"] = cases()[r["id"]]["respondent"]
        _index = search.Index(recs, search.fact_text, name="facts_train")
    return _index


# ---------------------------------------------------------------- claims (cached; one call per post)

def claims_for(its, budget):
    path = RES / "claims.jsonl"
    have = {}
    if path.exists():
        have = {r["id"]: r for r in B.read_jsonl(path) if r.get("claims") is not None}
    todo = [it for it in its if it["id"] not in have]
    key, lock, spent = llm.api_key(), threading.Lock(), [0.0]

    def one(it):
        if spent[0] >= budget:
            return
        cl, res = retrieve.claims(it, effort=EFFORT, key=key)
        rec = {"id": it["id"], "claims": cl if "text" in res else None, "error": res.get("error"),
               "cost": (res.get("usage") or {}).get("cost"), "seconds": round(res.get("seconds", 0), 2)}
        with lock:
            spent[0] += rec["cost"] or 0
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    if todo:
        with ThreadPoolExecutor(16) as ex:
            list(ex.map(one, todo))
        print(f"claims: {len(todo)} posts, ${spent[0]:.3f}", flush=True)
    return {r["id"]: r for r in B.read_jsonl(path) if r.get("claims") is not None}


def contexts(its, kind, budget=1.0):
    """Context text and cited decision ids per item, cached in contexts_<kind>.json."""
    path = RES / f"contexts_{kind}.json"
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    missing = [it for it in its if it["id"] not in saved]
    if missing:
        cl = claims_for(missing, budget) if kind.startswith("claims") else {}
        for n, it in enumerate(missing, 1):
            if kind.startswith("post5"):
                recs = retrieve.whole_post(index(), it, respondent=it["respondent"], method=METHOD)
                if kind.endswith("compliant"):
                    recs += retrieve.closest_cleared(index(), it, exclude={d["id"] for d in recs},
                                                     respondent=it["respondent"], method=METHOD)
                text, cited = retrieve.records_block(recs, compliant=kind.endswith("compliant"))
            else:
                c = (cl.get(it["id"]) or {}).get("claims") or []
                m = retrieve.for_claims(index(), c, respondent=it["respondent"], compliant=kind.endswith("compliant"),
                                        method=METHOD)
                text, cited = retrieve.claims_block(m, compliant=kind.endswith("compliant"))
            saved[it["id"]] = {"text": text, "cited": [d["id"] for d in cited]}
            if n % 25 == 0:
                print(f"  contexts {kind}: {n}/{len(missing)}", flush=True)
        RES.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(saved, ensure_ascii=False, indent=0), encoding="utf-8")
    return saved


# ---------------------------------------------------------------- verdict calls

def arm_path(arm):
    return RES / f"ember-low__{arm}.jsonl"


def done(arm):
    p = arm_path(arm)
    return {r["id"]: r for r in B.read_jsonl(p) if r.get("parsed") is not None} if p.exists() else {}


def run(arms, its, budget):
    RES.mkdir(parents=True, exist_ok=True)
    key, spend = llm.api_key(), A.Spend(budget)
    jobs = []
    for arm in arms:
        cfg = ARMS[arm]
        lawtext = law.law_block(cfg["law"]) if cfg["law"] else ""
        ctx = contexts(its, cfg["ctx"]) if cfg.get("ctx") else {}
        have = done(arm)
        jobs += [(arm, lawtext, ctx.get(it["id"], {}), it) for it in its if it["id"] not in have]
    order = {it["id"]: i for i, it in enumerate(its)}
    jobs.sort(key=lambda j: order[j[3]["id"]])
    print(f"{len(jobs)} calls", flush=True)
    lock = threading.Lock()

    def one(arm, lawtext, ctx, it):
        if spend.over():
            return None
        msgs = prompt.verdict_messages(it, context=ctx.get("text", ""), law=lawtext, ad_date=it["ad_date"])
        res = llm.chat(msgs, model=MODEL, effort=EFFORT, key=key)
        u = res.get("usage") or {}
        rec = {"id": it["id"], "set": it["set"], "arm": arm, "parsed": A.parse(res.get("text"), it["rules"]),
               "text": (res.get("text") or "")[:1500], "error": res.get("error"), "seconds": round(res.get("seconds", 0), 2),
               "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
               "cached_tokens": (u.get("prompt_tokens_details") or {}).get("cached_tokens"), "cost": u.get("cost"),
               "cited": ctx.get("cited", [])}
        total = spend.add(rec["cost"])
        with lock, open(arm_path(arm), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec, total

    # One call per arm first, so the shared law prefix is cached before the parallel calls start.
    first = {}
    for j in jobs:
        first.setdefault(j[0], j)
    for j in first.values():
        one(*j)
    jobs = [j for j in jobs if j not in first.values()]
    n = 0
    with ThreadPoolExecutor(16) as ex:
        for fu in as_completed([ex.submit(one, *j) for j in jobs]):
            r = fu.result()
            if r:
                n += 1
                rec, total = r
                if n % 50 == 0 or rec["error"] or rec["parsed"] is None:
                    print(f"  {n}/{len(jobs)} ${total:.3f} {rec['arm']} {rec['id']} "
                          f"{rec['error'] or ('unparsed' if rec['parsed'] is None else 'ok')}", flush=True)
    print(f"spent ${spend.total:.3f}", flush=True)


# ---------------------------------------------------------------- part 6: explain and cite

def explain(its, budget, verdict_arm="law-full+post5", ctx_kind="post5+compliant"):
    """Verdict without retrieval; retrieval only for the explanation of what was flagged."""
    path = RES / f"ember-low__explain.jsonl"
    have = {r["id"] for r in B.read_jsonl(path)} if path.exists() else set()
    verdicts = done(verdict_arm)
    flagged = {i: [r for r, v in rec["parsed"].items() if v["yes"]] for i, rec in verdicts.items()}
    todo = [it for it in its if flagged.get(it["id"]) and it["id"] not in have]
    ctx = contexts(todo, ctx_kind)
    lawtext = law.law_block(ARMS[verdict_arm]["law"]) if ARMS[verdict_arm]["law"] else ""
    key, spend, lock = llm.api_key(), A.Spend(budget), threading.Lock()

    def one(it):
        if spend.over():
            return
        c = ctx[it["id"]]
        res = llm.chat(prompt.explain_messages(it, flagged[it["id"]], c["text"], law=lawtext, ad_date=it["ad_date"]),
                       model=MODEL, effort=EFFORT, key=key, max_tokens=8000)
        obj = llm.json_object(res.get("text")) or {}
        cites = [int(x) for x in obj.get("emsal") or [] if str(x).isdigit()] if isinstance(obj, dict) else []
        rec = {"id": it["id"], "set": it["set"], "verdict_arm": verdict_arm, "context": ctx_kind, "flagged": flagged[it["id"]], "explanation": obj.get("aciklama"),
               "fix": obj.get("duzeltme"), "cites": cites, "n_context": len(c["cited"]),
               "cited_ids": [c["cited"][i - 1] for i in cites if 1 <= i <= len(c["cited"])],
               "error": res.get("error"), "cost": (res.get("usage") or {}).get("cost"),
               "seconds": round(res.get("seconds", 0), 2)}
        spend.add(rec["cost"])
        with lock, open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    with ThreadPoolExecutor(16) as ex:
        list(ex.map(one, todo))
    print(f"explain: {len(todo)} posts, ${spend.total:.3f}", flush=True)


# ---------------------------------------------------------------- scoring

def score_arm(recs, board, drafts):
    sc, yes = {}, {}
    for r in recs.values():
        for rule, v in r["parsed"].items():
            if v["p"] is not None:
                sc[r["id"], rule] = v["p"]
            yes[r["id"], rule] = v["yes"]
    b = [it for it in board if any((it["id"], r) in sc for r in it["rules"])]
    d = [it for it in drafts if any((it["id"], r) in sc for r in it["rules"])]
    out = {}
    if d:
        out["drafts"] = A.draft_metrics(d, sc, yes) | {"n": len(d)}
    if b:
        out["board"] = A.board_metrics(b, sc) | {"own_yes": A.own_yes_board(b, yes), "n": len(b)}
    return out, sc


def bootstrap_diff(board, sc_a, sc_b, rule, vs_cleared=True, n=2000, seed=0):
    """Paired bootstrap of AUROC(b) - AUROC(a) over decisions: median and 90% interval."""
    cleared = {it["id"] for it in board if it["labels"].get("genel") == 0}
    rows = [it for it in board if rule in it["labels"] and (it["id"], rule) in sc_a and (it["id"], rule) in sc_b
            and (not vs_cleared or rule == "genel" or it["labels"][rule] == 1 or it["id"] in cleared)]
    y = np.array([it["labels"][rule] for it in rows])
    a = np.array([sc_a[it["id"], rule] for it in rows])
    b = np.array([sc_b[it["id"], rule] for it in rows])
    rng, diffs = np.random.default_rng(seed), []
    for _ in range(n):
        i = rng.integers(0, len(rows), len(rows))
        if len(set(y[i])) == 2:
            diffs.append(A._auc(y[i], b[i]) - A._auc(y[i], a[i]))
    diffs = [x for x in diffs if not np.isnan(x)]
    return [round(float(np.percentile(diffs, q)), 3) for q in (5, 50, 95)] if diffs else None


def score(split="calib"):
    its = items(split)
    board = [it for it in its if it["set"].startswith("board")]
    drafts = [it for it in its if it["set"] == "drafts"]
    arms = {"norag (MET-45)": A.done(MODEL, "low-norag"), "tfidf-rag (MET-45)": A.done(MODEL, "low")}
    arms |= {a: done(a) for a in ARMS if done(a)}
    ids = {it["id"] for it in its}
    summary, scores = {}, {}
    for name, recs in arms.items():
        recs = {i: r for i, r in recs.items() if i in ids}
        if not recs:
            continue
        summary[name], scores[name] = score_arm(recs, board, drafts)
        raw = [r for r in recs.values()]
        secs = sorted(r["seconds"] for r in raw if r.get("seconds"))
        summary[name]["cost_per_call"] = round(float(np.mean([r.get("cost") or 0 for r in raw])), 5)
        summary[name]["median_s"] = secs[len(secs) // 2] if secs else None
        summary[name]["cached_share"] = round(float(np.mean([(r.get("cached_tokens") or 0) / max(1, r.get("prompt_tokens") or 1)
                                                             for r in raw])), 2)
    # MET-45 ran rule cards without retrieval on calibration only; on test the `cards` arm is that baseline.
    base_name = "norag (MET-45)" if "norag (MET-45)" in scores else "cards"
    base = scores.get(base_name)
    if base and board:
        for name, sc in scores.items():
            if name == base_name:
                continue
            summary[name]["vs_norag_bootstrap"] = {
                f"{r}{'' if r == 'genel' else ' vs cleared'}": bootstrap_diff(board, base, sc, r)
                for r in ("genel", "ortulu_reklam", "indirim_fiyat", "sunum", "ispat")}
    RES.mkdir(parents=True, exist_ok=True)
    (RES / f"summary_{split}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    show(summary)
    return summary


def show(summary):
    print(f"\n{'arm':28} {'pairs':>6} {'AUCdisc':>7} {'AUCdisco':>8} {'caught':>7} {'fixedfl':>7} {'cleanfl':>7} | "
          f"{'genel':>5} {'ortulu':>11} {'indirim':>11} {'sunum':>11} {'ispat':>11} {'own yes':>12} | {'$/call':>7} {'s':>5}")
    for name, s in summary.items():
        d, b = s.get("drafts", {}), s.get("board", {})
        f = lambda r: f"{b[r]['all']:.2f}/{b[r]['vs_cleared']:.2f}" if r in b else ""
        oy = b.get("own_yes", {})
        print(f"{name:28} {d.get('pairs_right', ''):>6} {d.get('auroc_ortulu_reklam', float('nan')):7.3f} "
              f"{d.get('auroc_indirim_fiyat', float('nan')):8.3f} {d.get('caught', ''):>7} {d.get('fixed_flagged', ''):>7} "
              f"{d.get('clean_flagged', ''):>7} | {b['genel']['all'] if b else float('nan'):5.2f} {f('ortulu_reklam'):>11} "
              f"{f('indirim_fiyat'):>11} {f('sunum'):>11} {f('ispat'):>11} "
              f"{oy.get('cleared_flagged', '') + ' ' + oy.get('served_violation_flagged', ''):>12} | "
              f"{s['cost_per_call']:7.4f} {s['median_s'] or 0:5.1f}")
        if s.get("vs_norag_bootstrap"):
            print(f"{'':28}   vs no retrieval (5/50/95%): " + "; ".join(f"{k} {v}" for k, v in s["vs_norag_bootstrap"].items()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["run", "explain", "score", "test", "contexts"])
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--budget", type=float, default=2.0)
    ap.add_argument("--sets", default="drafts,board")
    ap.add_argument("--verdict-arm", default="law-full+post5")
    ap.add_argument("--ctx", default="post5+compliant")
    a = ap.parse_args()
    split = "test" if a.mode == "test" else "calib"
    its = [it for it in items(split) if ("drafts" if it["set"] == "drafts" else "board") in a.sets.split(",")]
    if a.mode in ("run", "test"):
        run(a.arms.split(","), its, a.budget)
        score(split)
    elif a.mode == "contexts":
        for arm in a.arms.split(","):
            if ARMS[arm].get("ctx"):
                contexts(its, ARMS[arm]["ctx"], a.budget)
    elif a.mode == "explain":
        explain(its, a.budget, a.verdict_arm, a.ctx)
    else:
        score(split)


if __name__ == "__main__":
    main()
