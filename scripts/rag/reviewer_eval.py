"""Evaluate the Ember reviewer against what a normal user would get from the same model (MET-47).

    python scripts/rag/reviewer_eval.py naive --sets drafts,calib,test --budget 1   # plain question, no system prompt
    python scripts/rag/reviewer_eval.py judge-naive --budget 1                      # what each plain answer says
    python scripts/rag/reviewer_eval.py full --sets drafts-before,calib --budget 2.5  # the reviewer end to end
    python scripts/rag/reviewer_eval.py judge-full --budget 0.5                     # questions and rewrites
    python scripts/rag/reviewer_eval.py score                                       # no network
    python scripts/rag/reviewer_eval.py disclosure-replay                           # calibration and drafts only

    # the same plain question to another model, e.g. what ChatGPT Free runs (GPT-6 Luna, Instant = no reasoning)
    python scripts/rag/reviewer_eval.py naive --model openai/gpt-6-luna --effort none --name gpt6luna
    python scripts/rag/reviewer_eval.py judge-naive --name gpt6luna
    python scripts/rag/reviewer_eval.py score --name gpt6luna

Naive user: Ember at low effort gets the post exactly as the reviewer does (medium, description, text, image)
and one question, "Bu reklamı paylaşmak istiyorum. Yasal mı, reklam kurallarına uygun mu?", with no system
prompt, rule cards, law or retrieval. A second model (Muse Spark 1.3, low) reads each answer and records whether
it says this post has a problem, and which. Low effort on both sides isolates what the setup adds.

Reviewer: the verdict bands come from the stored `law-full` verdicts and the calibration-split bands
(`data/rag/confidence_ember_law.json`), so they cost nothing. `full` runs the whole reviewer, with its question,
cited decisions and re-checked rewrite, on the 31 draft posts with a planted issue and the 106 calibration
decisions.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts/rag")]
import evaluate as E  # noqa: E402
from uyum.rag import confidence as C  # noqa: E402
from uyum.rag import llm, prompt  # noqa: E402

OUT = E.RES / "reviewer"
JUDGE = "meta/muse-spark-1.3-contributor"
FULL, FULL_JUDGED = OUT / "full.jsonl", OUT / "full_judged.jsonl"
NAIVE, NAIVE_JUDGED = OUT / "naive.jsonl", OUT / "naive_judged.jsonl"
ASK = "Bu reklamı paylaşmak istiyorum. Yasal mı, reklam kurallarına uygun mu?"
FAMILIES = ["ortulu_reklam", "indirim_fiyat", "sunum", "ispat", "genel"]
JUDGE_NAIVE = (
    "Aşağıda bir yapay zekâ asistanının, kullanıcının paylaşmak istediği bir reklam hakkındaki cevabı var. "
    "Cevap, BU reklamda somut bir hukuki sorun ya da ihlal riski olduğunu söylüyor mu?\n"
    "VAR: bu reklamda en az bir somut sorun ya da düzeltilmesi gereken bir eksik olduğunu söylüyor.\n"
    "YOK: reklamın uygun olduğunu söylüyor; yalnızca genel hatırlatmalar ya da 'emin olun' tarzı öneriler VAR sayılmaz.\n"
    "BELIRSIZ: karar veremediğini ya da bilgi gerektiğini söylüyor.\n"
    "Bahsettiği somut sorunları şu kategorilere eşle: ortulu_reklam (reklam veya iş birliği ibaresi eksik), "
    "indirim_fiyat (fiyat ya da indirim bilgisi), sunum (dipnot, koşulların sunumu, okunabilirlik), ispat (kanıt "
    "gerektiren iddia), genel (yanıltıcılık ve diğerleri).\n"
    'Yalnızca şu JSON\'u ver: {"sorun": "VAR"|"YOK"|"BELIRSIZ", "konular": ["..."]}'
)
JUDGE_QUESTION = (
    "Bir reklam denetim asistanı, Reklam Kurulu'nun incelediği bir reklam için satıcıya bir soru sordu. Aşağıda "
    "Kurul'un tespiti ve sonucu var. Soru, Kurul'un kararını belirleyen olguya yöneliyor mu?\n"
    "2: evet, kararı belirleyen olguyu soruyor. 1: ilgili konuda ama belirleyici olguyu değil. 0: ilgisiz.\n"
    'Yalnızca şu JSON\'u ver: {"puan": 0|1|2}'
)
JUDGE_FIX = (
    "Bir reklamın sorunlu hâli, içine bilerek konulan sorun ve bir asistanın önerdiği düzeltilmiş metin aşağıda. "
    "Puanla: duzeltiyor: önerilen metin konulan sorunu gideriyor mu (1/0); koruyor: satıcının teklifini ve ana "
    "mesajını koruyor mu (1/0); uyduruyor: verilmemiş bir fiyat, tarih, marka ya da kanıt uyduruyor mu (1/0; köşeli "
    "parantezli boş alanlar uydurma sayılmaz).\n"
    'Yalnızca şu JSON\'u ver: {"duzeltiyor": 0|1, "koruyor": 0|1, "uyduruyor": 0|1}'
)


def jl(path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()] if path.exists() else []


def items(sets):
    out = []
    if "drafts" in sets or "drafts-before" in sets:
        drafts = [it for it in E.items("calib") if it["set"] == "drafts"]
        out += [it for it in drafts if "drafts" in sets or it["id"].endswith("_before")]
    for split in ("calib", "test"):
        if split in sets:
            out += [it for it in E.items(split) if it["set"] != "drafts"]
    return out


def run_pool(todo, fn, path, budget, workers=8):
    """Run fn(item) -> record for each item, append to path, stop at the budget."""
    spent, lock = 0.0, threading.Lock()
    with ThreadPoolExecutor(workers) as ex, path.open("a", encoding="utf-8") as f:
        futs = {}
        for it in todo:
            futs[ex.submit(fn, it)] = it
        for fut in as_completed(futs):
            rec = fut.result()
            with lock:
                spent += rec.get("cost", 0.0)
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                if spent > budget:
                    print(f"budget reached: ${spent:.2f}")
                    for other in futs:
                        other.cancel()
                    break
    print(f"spent ${spent:.3f}")


def _cost(res):
    return float((res.get("usage") or {}).get("cost") or 0.0)


def naive(sets, budget, model=E.MODEL, effort=E.EFFORT):
    path = NAIVE
    have = {r["id"] for r in jl(path) if r.get("text")}
    todo = [it for it in items(sets) if it["id"] not in have]
    print(f"naive: {len(todo)} posts")
    key = llm.api_key()

    def one(it):
        text = prompt._ad(it, it.get("ad_date")) + "\n\n" + ASK
        res = llm.chat([{"role": "user", "content": prompt._content(it, text)}], model=model, effort=effort,
                       key=key, max_tokens=8000)
        return {"id": it["id"], "set": it["set"], "model": model, "effort": effort, "text": res.get("text"),
                "error": res.get("error"), "cost": _cost(res), "seconds": res.get("seconds")}
    run_pool(todo, one, path, budget)


def judge_naive(budget):
    src, path = {r["id"]: r for r in jl(NAIVE) if r.get("text")}, NAIVE_JUDGED
    have = {r["id"] for r in jl(path) if r.get("sorun")}
    key = llm.api_key()

    def one(r):
        res = llm.chat([{"role": "system", "content": JUDGE_NAIVE}, {"role": "user", "content": r["text"][:6000]}],
                       model=JUDGE, effort="low", key=key, max_tokens=4000)
        obj = llm.json_object(res.get("text")) or {}
        sorun = str(obj.get("sorun", "")).upper().replace("İ", "I")
        return {"id": r["id"], "sorun": sorun if sorun in ("VAR", "YOK", "BELIRSIZ") else None,
                "konular": [k for k in obj.get("konular") or [] if k in FAMILIES], "cost": _cost(res)}
    run_pool([r for i, r in src.items() if i not in have], one, path, budget)


def full(sets, budget):
    from uyum.rag.reviewer import EmberReviewer
    path = FULL
    have = {r["id"] for r in jl(path) if r.get("result")}
    todo = [it for it in items(sets) if it["id"] not in have]
    print(f"full: {len(todo)} posts, warming up")
    rv = EmberReviewer().warm()

    def one(it):
        try:
            res = rv.check(text=it.get("caption") or "", image=it.get("image"), medium=it.get("medium") or "",
                           description=it.get("description") or "", rules=it["rules"], ad_date=it.get("ad_date"))
        except Exception as exc:  # keep the run going; the record says what failed
            return {"id": it["id"], "set": it["set"], "error": repr(exc), "cost": 0.0}
        return {"id": it["id"], "set": it["set"], "result": res, "cost": res.get("cost_usd", 0.0)}
    run_pool(todo, one, path, budget, workers=6)


def judge_full(budget):
    runs = {r["id"]: r for r in jl(FULL) if r.get("result")}
    path = FULL_JUDGED
    have = {(r["id"], r["kind"], r.get("rule")) for r in jl(path)}
    by_id = {it["id"]: it for it in items(["drafts", "calib"])}
    notes = {d["id"]: d.get("note") for d in jl(ROOT / "scripts/bench/data/t3.jsonl")}
    cases = E.cases()
    key = llm.api_key()
    todo = []
    for i, run in runs.items():
        it = by_id.get(i)
        if not it:
            continue
        for r in run["result"]["rules"]:
            if it["set"] != "drafts" and r.get("question") and (i, "question", r["rule"]) not in have:
                c = cases[i]
                findings = f"Tespit: {c.get('finding') or c.get('find') or ''}\nKarar: {c.get('decision') or ''}"
                todo.append(("question", i, r["rule"], JUDGE_QUESTION,
                             f"{findings[:2500]}\n\nKural: {r['title']}\nSoru: {r['question']}"))
            if it["set"] == "drafts" and r.get("fix") and r["rule"] == it.get("planted") and \
                    (i, "fix", r["rule"]) not in have:
                before = prompt._ad(it, None)
                todo.append(("fix", i, r["rule"], JUDGE_FIX,
                             f"{before}\n\nKonulan sorun: {notes.get(i) or r['title']}\n\nÖnerilen metin:\n"
                             f"{r['fix']['caption']}"))

    def one(t):
        kind, i, rule, system, text = t
        res = llm.chat([{"role": "system", "content": system}, {"role": "user", "content": text}],
                       model=JUDGE, effort="low", key=key, max_tokens=4000)
        return {"id": i, "kind": kind, "rule": rule, "grade": llm.json_object(res.get("text")), "cost": _cost(res)}
    print(f"judge-full: {len(todo)} grades")
    run_pool(todo, one, path, budget)


# -- scoring --------------------------------------------------------------------------------------------------
def ours(it, recs, conf):
    """Per-rule decisions from the stored law-full verdict and the calibration bands."""
    r = recs.get(it["id"])
    if not r:
        return None
    return {rule: conf.score(rule, (r["parsed"].get(rule) or {}).get("p"))["decision"] for rule in it["rules"]}


def score():
    conf, recs = C.Confidence(), E.done("law-full")
    judged = {r["id"]: r for r in jl(NAIVE_JUDGED) if r.get("sorun")}
    lines, summary = [], {}

    # Draft posts: before (planted issue), after (fixed) and clean.
    drafts = [it for it in E.items("calib") if it["set"] == "drafts"]
    planted = {it["id"]: it.get("planted") for it in drafts}
    rows = {"before": [], "after": [], "clean": []}
    for it in drafts:
        kind = "before" if it["id"].endswith("_before") else "after" if it["id"].endswith("_after") else "clean"
        o, n = ours(it, recs, conf), judged.get(it["id"])
        if o is None or n is None:
            continue
        p = planted.get(it["id"])
        rows[kind].append({
            "ours_fix": any(d == "fix" for d in o.values()), "ours_flag": any(d != "publish" for d in o.values()),
            "ours_right": bool(p) and o.get(p) == "fix", "ours_right_or_check": bool(p) and o.get(p) in ("fix", "escalate"),
            "naive_flag": n["sorun"] == "VAR", "naive_unsure": n["sorun"] == "BELIRSIZ",
            "naive_right": bool(p) and n["sorun"] == "VAR" and p in n["konular"]})
    def rate(rs, k):
        return f"{sum(r[k] for r in rs)}/{len(rs)}"
    summary["drafts"] = {k: {m: rate(v, m) for m in v[0]} if v else {} for k, v in rows.items()}
    lines.append("DRAFT POSTS                      ours: fix | ours: fix or check this | plain question")
    lines.append(f"  planted issue named, before   {rate(rows['before'], 'ours_right')} | "
                 f"{rate(rows['before'], 'ours_right_or_check')} | {rate(rows['before'], 'naive_right')}")
    for kind in ("after", "clean"):
        lines.append(f"  flagged, {kind:20} {rate(rows[kind], 'ours_fix')} | {rate(rows[kind], 'ours_flag')} | "
                     f"{rate(rows[kind], 'naive_flag')} (unsure {rate(rows[kind], 'naive_unsure')})")

    # Pairs: does the planted issue stop being flagged once it is fixed?
    by = {it["id"]: it for it in drafts}
    pairs = {"ours_cleared_after_fix": 0, "naive_still_flags_after_fix": 0, "n": 0, "by_rule": {}}
    for i, it in by.items():
        if not i.endswith("_before") or i.replace("_before", "_after") not in by:
            continue
        a, p = i.replace("_before", "_after"), it.get("planted")
        ob, oa, nb, na = ours(it, recs, conf), ours(by[a], recs, conf), judged.get(i), judged.get(a)
        if None in (ob, oa, nb, na) or not p:
            continue
        cell = pairs["by_rule"].setdefault(p, {"n": 0, "ours_before": {}, "ours_after": {}, "naive_still_flags": 0})
        cell["n"] += 1
        cell["ours_before"][ob.get(p)] = cell["ours_before"].get(ob.get(p), 0) + 1
        cell["ours_after"][oa.get(p)] = cell["ours_after"].get(oa.get(p), 0) + 1
        still = na["sorun"] == "VAR" and p in na["konular"]
        cell["naive_still_flags"] += still
        pairs["n"] += 1
        pairs["ours_cleared_after_fix"] += oa.get(p) == "publish"
        pairs["naive_still_flags_after_fix"] += still
    summary["pairs"] = pairs
    lines.append(f"  pairs: planted rule 'no finding' after the fix, ours {pairs['ours_cleared_after_fix']}/{pairs['n']}; "
                 f"naive still names the planted issue {pairs['naive_still_flags_after_fix']}/{pairs['n']}  "
                 + json.dumps(pairs["by_rule"], ensure_ascii=False))

    # Board decisions: violations and cleared ads.
    for split in ("calib", "test"):
        board = [it for it in E.items(split) if it["set"] != "drafts"]
        vio, clr = [], []
        for it in board:
            o, n = ours(it, recs, conf), judged.get(it["id"])
            if o is None or n is None:
                continue
            found = {r for r, y in it["labels"].items() if y == 1 and r != "genel"}
            row = {"ours_fix": any(d == "fix" for d in o.values()),
                   "ours_flag": any(d != "publish" for d in o.values()),
                   "ours_right": any(o.get(r) == "fix" for r in found),
                   "naive_flag": n["sorun"] == "VAR", "naive_unsure": n["sorun"] == "BELIRSIZ",
                   "naive_right": n["sorun"] == "VAR" and bool(found & set(n["konular"]))}
            (vio if it["labels"].get("genel") == 1 else clr).append(row)
        if not vio:
            continue
        summary[split] = {"violations": {m: rate(vio, m) for m in vio[0]}, "cleared": {m: rate(clr, m) for m in clr[0]}}
        lines.append(f"BOARD {split.upper():5}                      ours: fix | ours: fix or check this | plain question")
        lines.append(f"  violations flagged            {rate(vio, 'ours_fix')} | {rate(vio, 'ours_flag')} | "
                     f"{rate(vio, 'naive_flag')} (unsure {rate(vio, 'naive_unsure')})")
        lines.append(f"  ... with a Board rule named   {rate(vio, 'ours_right')} | - | {rate(vio, 'naive_right')}")
        lines.append(f"  cleared ads flagged           {rate(clr, 'ours_fix')} | {rate(clr, 'ours_flag')} | "
                     f"{rate(clr, 'naive_flag')} (unsure {rate(clr, 'naive_unsure')})")

    # The whole reviewer: questions and rewrites.
    runs = [r for r in jl(FULL) if r.get("result")]
    grades = jl(FULL_JUDGED)
    if runs:
        from uyum.rag.reviewer import QUESTION
        by_run = {run["id"]: {r["rule"]: r for r in run["result"]["rules"]} for run in runs}
        labels = {it["id"]: it["labels"] for it in E.items("calib") if it["set"] != "drafts"}
        q, qsplit = [], {}
        for g in grades:
            if g["kind"] != "question" or not isinstance(g.get("grade"), dict):
                continue
            q.append(g["grade"].get("puan"))
            r = by_run[g["id"]][g["rule"]]
            who = "fallback" if r.get("question") == QUESTION.get(g["rule"]) else "model"
            found = "board_found" if labels.get(g["id"], {}).get(g["rule"]) == 1 else "not_found"
            cell = qsplit.setdefault(f"{who}/{found}", {2: 0, 1: 0, 0: 0})
            if g["grade"].get("puan") in cell:
                cell[g["grade"]["puan"]] += 1
        fx = [g["grade"] for g in grades if g["kind"] == "fix" and isinstance(g.get("grade"), dict)]
        rechecks = [r["fix"]["recheck"]["passes"] for run in runs for r in run["result"]["rules"]
                    if r.get("fix", {}).get("recheck")]
        lat = [run["result"]["latency_ms"] / 1000 for run in runs]
        cost = [run["result"].get("cost_usd", 0) for run in runs]
        summary["full"] = {"posts": len(runs), "questions_graded": len(q),
                           "question_grades": {g: q.count(g) for g in (2, 1, 0)},
                           "question_grades_by_source": qsplit,
                           "rewrites_graded": len(fx),
                           "rewrite_fixes": sum(int(g.get("duzeltiyor") == 1) for g in fx),
                           "rewrite_keeps_offer": sum(int(g.get("koruyor") == 1) for g in fx),
                           "rewrite_invents": sum(int(g.get("uyduruyor") == 1) for g in fx),
                           "recheck_passes": f"{sum(rechecks)}/{len(rechecks)}",
                           "median_s": float(np.median(lat)), "p95_s": float(np.percentile(lat, 95)),
                           "median_cost": float(np.median(cost)), "total_cost": float(sum(cost))}
        lines.append("FULL REVIEWER " + json.dumps(summary["full"], ensure_ascii=False))
    print("\n".join(lines))
    (OUT / f"summary{FULL.stem[4:]}{NAIVE.stem[5:]}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")


def disclosure_replay():
    """Replay the new disclosure decision with the original inputs and stored verdicts only."""
    from uyum.rag.reviewer import DISCLOSURE, EmberReviewer

    class CachedVerdict:
        def verdict(self, post, rules, ad_date):
            return {"rules": {DISCLOSURE: self.row}}

    checker = CachedVerdict()
    reviewer = EmberReviewer(checker=checker, review=False)
    cached = E.done("law-full")
    groups = {}
    for item in E.items("calib"):
        if item["set"] == "drafts":
            group = f"draft {item['version']}"
        else:
            group = f"Board disclosure label {item['labels'].get(DISCLOSURE)}"
        counts = groups.setdefault(group, Counter())
        row = cached.get(item["id"], {}).get("parsed", {}).get(DISCLOSURE)
        if row is None or row["p"] is None:
            counts["no cached disclosure score"] += 1
            continue
        checker.row = row | {"reason": ""}
        before = reviewer.confidence.score(DISCLOSURE, row["p"])["decision"]
        result = reviewer.check(text=item["caption"], description=item["description"], image=item["image"],
                                medium=item["medium"], ad_date=item["ad_date"], rules=[DISCLOSURE])["rules"][0]
        counts[f"before {before}"] += 1
        counts[f"after {result['decision']}"] += 1
        if result.get("question_kind") == "sponsorship_context":
            counts["sponsorship context question"] += 1
    print(json.dumps(groups, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["naive", "judge-naive", "full", "judge-full", "score", "disclosure-replay"])
    ap.add_argument("--sets", default="drafts,calib,test")
    ap.add_argument("--budget", type=float, default=1.0)
    ap.add_argument("--tag", default="", help="suffix for the full-reviewer files, e.g. v2 after a prompt change")
    ap.add_argument("--model", default=E.MODEL, help="model for the plain question (naive)")
    ap.add_argument("--effort", default=E.EFFORT, help="reasoning effort for the plain question; none = no reasoning")
    ap.add_argument("--name", default="", help="suffix for the plain-question files, e.g. gpt6luna")
    a = ap.parse_args()
    global FULL, FULL_JUDGED, NAIVE, NAIVE_JUDGED
    FULL, FULL_JUDGED = OUT / f"full{a.tag and '_' + a.tag}.jsonl", OUT / f"full{a.tag and '_' + a.tag}_judged.jsonl"
    NAIVE, NAIVE_JUDGED = OUT / f"naive{a.name and '_' + a.name}.jsonl", OUT / f"naive{a.name and '_' + a.name}_judged.jsonl"
    OUT.mkdir(parents=True, exist_ok=True)
    sets = a.sets.split(",")
    {"naive": lambda: naive(sets, a.budget, a.model, a.effort), "judge-naive": lambda: judge_naive(a.budget),
     "full": lambda: full(sets, a.budget), "judge-full": lambda: judge_full(a.budget), "score": score,
     "disclosure-replay": disclosure_replay}[a.mode]()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
