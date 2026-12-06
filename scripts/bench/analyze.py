"""Score the benchmark on the laptop from the job outputs in the Drive run folder.

    python scripts/bench/analyze.py stage1     # verdicts on the ad's own words, probe, gate thresholds, timing
    python scripts/bench/analyze.py stage2     # thinking against no thinking
    python scripts/bench/analyze.py stage3     # draft posts: verdict arms, computed checks, replies, cascades
    python scripts/bench/analyze.py sheet      # blind rating sheet for two people
    python scripts/bench/analyze.py stage4     # the one confirming run on test meetings

Each command prints tables and writes scripts/bench/results/<stage>.json. Thresholds come from
calibration meetings only. Only stage4 reads the test split, and it applies the stage1 thresholds as they are.
"""
import csv
import json
import os
import random
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "lib"), str(ROOT)]
import benchlib as B
from uyum import discount as D
from uyum import metrics
from uyum.rules import RULES, base_article

RUN = Path("G:/My Drive/uyum_runs/bench-1205")
OUT = Path(os.environ["BENCH_OUT"]) if os.environ.get("BENCH_OUT") else RUN / "out"      # BENCH_OUT: score a dry run
DRY = bool(os.environ.get("BENCH_OUT"))
V2 = Path("G:/My Drive/uyum_runs/board-v2-20261204-162706/full")
RES = OUT / "results" if DRY else HERE / "results"
RES.mkdir(exist_ok=True)
TITLES = {"genel": "General", "ortulu_reklam": "Undisclosed advertising", "indirim_fiyat": "Discounts and pricing",
          "ispat": "Substantiation", "sunum": "Presentation"}
TR_TITLES = {"ortulu_reklam": "reklam ibaresi", "indirim_fiyat": "indirim ve fiyat bilgisi", "sunum": "dipnot ve sunum"}
RECALL = 0.90          # a gate must keep this share of calibration violations


def jl(path):
    return B.read_jsonl(path)


def auc(y, s):
    return float(metrics.auroc(np.asarray(y), np.asarray(s, dtype=float)))


def boot(y, cols, n=2000, seed=0):
    """Bootstrap over rows (one row per decision within a rule). cols: {name: scores}.
    Returns {name: (auroc, lo, hi)} and the resampled AUROCs for paired differences."""
    y = np.asarray(y)
    rng = np.random.default_rng(seed)
    draws = {k: [] for k in cols}
    for _ in range(n):
        idx = rng.integers(0, len(y), len(y))
        if y[idx].min() == y[idx].max():
            continue
        for k, s in cols.items():
            draws[k].append(auc(y[idx], np.asarray(s)[idx]))
    out = {k: (auc(y, s), float(np.percentile(draws[k], 2.5)), float(np.percentile(draws[k], 97.5))) for k, s in cols.items()}
    return out, {k: np.array(v) for k, v in draws.items()}


def fuse(model_score, vote):
    """Mean of the model's probability and the retrieval vote. No fitted weights."""
    return 0.5 * (1 / (1 + np.exp(-np.asarray(model_score, dtype=float))) + np.asarray(vote, dtype=float))


FUSED = "C1+B2 retrieval and probe"


def table(header, rows):
    widths = [max(len(str(r[i])) for r in [header] + rows) for i in range(len(header))]
    line = lambda r: "| " + " | ".join(str(c).ljust(w) for c, w in zip(r, widths)) + " |"
    return "\n".join([line(header), "| " + " | ".join("-" * w for w in widths) + " |"] + [line(r) for r in rows])


def against_cleared(rows, scores, cleared, rules):
    """Per rule, this rule's violations against two kinds of other ads: the ones the Board cleared, and the
    ones that broke a different rule. A scorer that only spots the topic does well on the second and not the first.
    Added after Stage 3 showed the adapters flagging most cleared ads; defined before the test meetings were scored."""
    out = {}
    for rule in rules:
        idx = [i for i, r in enumerate(rows) if r["rule"] == rule]
        if not idx:
            continue
        y = np.array([rows[i]["label"] for i in idx])
        c = np.array([rows[i]["decision_id"] in cleared for i in idx])
        cols = {k: np.asarray(v, dtype=float)[idx] for k, v in scores.items()}
        out[rule] = {"n": {"violations": int(y.sum()), "cleared": int(c.sum()), "other_rule": int(((y == 0) & ~c).sum())}}
        for key, keep in (("cleared", (y == 1) | c), ("other_rule", (y == 1) | ((y == 0) & ~c))):
            if len(set(y[keep].tolist())) < 2:
                continue
            ci, draws = boot(y[keep], {k: v[keep] for k, v in cols.items()})
            out[rule][key] = {k: [round(x, 3) for x in ci[k]] for k in cols}
            if "A1 base" in draws:
                out[rule][key + "_minus_base"] = {a: [round(ci[a][0] - ci["A1 base"][0], 3)] + [round(float(np.percentile(draws[a] - draws["A1 base"], q)), 3)
                                                                                              for q in (2.5, 97.5)] for a in ("A3 V1", "A5 V2") if a in draws}
        out[rule]["cleared_yes"] = {k: [int((v[c] > (0.5 if k in ("C1 retrieval", FUSED) else 0.0)).sum()), int(c.sum())] for k, v in cols.items()}
        out[rule]["violation_yes"] = {k: [int((v[y == 1] > (0.5 if k in ("C1 retrieval", FUSED) else 0.0)).sum()), int(y.sum())] for k, v in cols.items()}
    return out


def print_against_cleared(res, names, where):
    cell = lambda x: f"{x[0]:.3f} ({x[1]:.2f}–{x[2]:.2f})"
    for key, title in (("cleared", "against the ads the Board cleared"), ("other_rule", "against ads that broke a different rule")):
        body = [[TITLES[r], f"{v['n']['violations']}/{v['n'][key]}"] + [cell(v[key][k]) for k in names] for r, v in res.items() if key in v]
        print(f"\nAUROC of each rule's violations {title}, {where} (95% interval)\n")
        print(table(["Rule", "viol./others"] + names, body))
    body = [[TITLES[r]] + ["{:+.3f} ({:+.2f} to {:+.2f})".format(*v["cleared_minus_base"][a]) if a in v.get("cleared_minus_base", {}) else "-" for a in ("A3 V1", "A5 V2")]
            for r, v in res.items()]
    print(f"\nAdapter minus base, AUROC against cleared ads, {where} (95% interval)\n")
    print(table(["Rule", "V1 − base", "V2 − base"], body))
    body = [[TITLES[r]] + ["{}/{} · {}/{}".format(*v["violation_yes"][k], *v["cleared_yes"][k]) for k in names] for r, v in res.items()]
    print(f"\nThe scorer's own yes: violations · cleared ads, {where}\n")
    print(table(["Rule"] + names, body))


# ------------------------------------------------------------------ stage 1

def probe():
    """The V2 run's probe: logistic regression on layer-31 features of its training rows."""
    from uyum import model as M
    from uyum.dataset import balanced_sample, grouped_dev_split, read_jsonl

    pool = [e for e in read_jsonl(ROOT / "data/dataset/train.jsonl") if e["rule"] in B.RULES5]
    pool, dev = grouped_dev_split(pool, 300)
    train = balanced_sample(pool, 4000)
    ft = np.load(next(V2.glob("zeroshot_train-*.npz")))["L31"]
    fd = np.load(next(V2.glob("zeroshot_dev-*.npz")))["L31"]
    assert len(train) == len(ft) and len(dev) == len(fd), (len(train), len(ft), len(dev), len(fd))
    clf = M.fit_probe(ft, [e["label"] for e in train])
    dev_auc = auc([e["label"] for e in dev], M.probe_margin(clf, fd))
    print(f"probe refit: grouped dev AUROC {dev_auc:.3f} (the V2 run logged 0.919)")
    return clf, dev_auc


def stage1():
    rows = jl(OUT / "s1_rows.jsonl")
    y_all = np.array([r["label"] for r in rows])
    z = {name: np.load(OUT / f"s1_{name}.npz") for name in ("A1_base", "C2_base_ctx", "A3_v1", "A5_v2") if (OUT / f"s1_{name}.npz").exists()}
    scores = {"A1 base": z["A1_base"]["margin"]}
    dev_auc = None
    if not DRY:                                               # the tiny dry-run model has other features
        clf, dev_auc = probe()
        scores["B2 probe"] = clf.decision_function(z["A1_base"]["L31"].astype(np.float32))
    for key, name in (("C2_base_ctx", "C2 base+decisions"), ("A3_v1", "A3 V1"), ("A5_v2", "A5 V2")):
        if key in z:
            scores[name] = z[key]["margin"]
    # C1: retrieval vote, no model
    cases = B.case_index(jl(ROOT / "data/cases.jsonl"))
    retriever = B.Retriever(B.decisions(jl(ROOT / "data/dataset/train.jsonl"), cases))
    t2 = {r["id"]: r for r in B.t2_rows([r for r in jl(ROOT / "data/dataset/calib.jsonl") if r["rule"] in B.RULES5], cases)}
    sims = {}
    vote = []
    for r in rows:
        q = B.query_text(t2[r["id"]])
        if r["decision_id"] not in sims:
            sims[r["decision_id"]] = retriever.similarities([q])[0]
        s = sims[r["decision_id"]]
        near = [(s[i], retriever.index[i]["y"][r["rule"]]) for i in np.argsort(-s)[:10] if r["rule"] in retriever.index[i]["y"]]
        vote.append(sum(a * b for a, b in near) / max(sum(a for a, _ in near), 1e-9))
    scores["C1 retrieval"] = np.array(vote)
    if "B2 probe" in scores:
        scores[FUSED] = fuse(scores["B2 probe"], scores["C1 retrieval"])

    names = list(scores)
    result = {"auroc": {}, "diff": {}, "thresholds": {}, "probe_dev_auroc": dev_auc, "n": {}}
    body = []
    for rule in B.RULES5:
        idx = np.array([i for i, r in enumerate(rows) if r["rule"] == rule])
        y = y_all[idx]
        ci, draws = boot(y, {k: scores[k][idx] for k in names})
        result["auroc"][rule] = {k: [round(x, 3) for x in ci[k]] for k in names}
        result["n"][rule] = [int(y.sum()), int((1 - y).sum())]
        body.append([TITLES[rule] + (" *" if rule in B.SERVED else ""), f"{int(y.sum())}/{int((1 - y).sum())}"]
                    + [f"{ci[k][0]:.3f} ({ci[k][1]:.2f}–{ci[k][2]:.2f})" for k in names])
        # decision rule 1: an adapter must beat base, probe and base+decisions by 0.05 on a served rule
        rivals = [k for k in ("A1 base", "B2 probe", "C2 base+decisions") if k in draws]
        best_rival = max(rivals, key=lambda k: ci[k][0])
        result["diff"][rule] = {"best_rival": best_rival}
        for adapter in ("A3 V1", "A5 V2"):
            if adapter in draws:
                d = draws[adapter] - draws[best_rival]
                result["diff"][rule][adapter] = [round(ci[adapter][0] - ci[best_rival][0], 3), round(float(np.percentile(d, 2.5)), 3),
                                                 round(float(np.percentile(d, 97.5)), 3)]
        # gate thresholds: keep RECALL of calibration violations; how many cleared ads does that hold?
        result["thresholds"][rule] = {}
        for k in names:
            s = scores[k][idx]
            thr = float(np.quantile(s[y == 1], 1 - RECALL, method="lower"))
            result["thresholds"][rule][k] = {"threshold": round(thr, 4), "recall": round(float((s[y == 1] >= thr).mean()), 3),
                                             "held": round(float((s[y == 0] >= thr).mean()), 3)}
    print("\nAUROC against the Board, ad's own words, calibration meetings 365–369 (95% interval). * = served rule\n")
    print(table(["Rule", "viol./others"] + names, body))
    print("\nAdapter minus its best rival (base, probe, base+decisions), AUROC difference (95% interval)\n")
    print(table(["Rule", "Best rival", "V1 − rival", "V2 − rival"],
                [[TITLES[r], result["diff"][r]["best_rival"]] + ["{:+.3f} ({:+.2f} to {:+.2f})".format(*result["diff"][r][a]) if a in result["diff"][r] else "-"
                                                                 for a in ("A3 V1", "A5 V2")] for r in B.RULES5]))
    cleared = {r["decision_id"] for r in rows if r["rule"] == "genel" and r["label"] == 0}
    result["against_cleared"] = against_cleared(rows, scores, cleared, B.RULES5)
    print_against_cleared(result["against_cleared"], names, "calibration meetings")
    lab = {(r["decision_id"], r["rule"]): r["label"] for r in rows}
    decisions = sorted({r["decision_id"] for r in rows})
    served = [d for d in decisions if any(lab[(d, x)] == 1 for x in B.SERVED)]
    other = [d for d in decisions if lab[(d, "genel")] == 1 and d not in set(served)]
    result["general_by_kind"] = {}
    for k in names:
        m = {(r["decision_id"], r["rule"]): float(x) for r, x in zip(rows, scores[k])}
        general = lambda pos: round(auc([1] * len(pos) + [0] * len(cleared), [m[(d, "genel")] for d in pos + sorted(cleared)]), 3)
        yes = lambda ds: int(sum(m[(d, "genel")] > (0.5 if k in ("C1 retrieval", FUSED) else 0.0) for d in ds))
        result["general_by_kind"][k] = {"served_rule_violations": [general(served), len(served)], "other_violations": [general(other), len(other)],
                                        "own_yes": {"served": yes(served), "other": yes(other), "cleared": yes(cleared)}}
    print(f"\nGeneral rule against cleared ads, by kind of violation: {len(served)} served-rule violations, {len(other)} others, {len(cleared)} cleared\n")
    print(table(["Scorer", "served-rule violations", "other violations", "own yes: served · other · cleared"],
                [[k, v["served_rule_violations"][0], v["other_violations"][0], "{served} · {other} · {cleared}".format(**v["own_yes"])] for k, v in result["general_by_kind"].items()]))
    print(f"\nShare of the ads without that violation a gate holds when it must keep {RECALL:.0%} of violations (calibration, in sample)\n")
    print(table(["Rule"] + names, [[TITLES[r]] + [f"{result['thresholds'][r][k]['held']:.0%}" for k in names] for r in B.RULES5]))

    summary = json.loads((OUT / "s1_summary.json").read_text(encoding="utf-8")) if (OUT / "s1_summary.json").exists() else {}
    if summary:
        result["timing"], result["gpu"], result["stats"] = summary["timing"], summary["gpu"], summary["stats"]
        print(f"\nTiming on {summary['gpu']}, one request at a time, 30 ads, three served rules per ad\n")
        print(table(["Arm", "per rule check p50 / p95 (s)", "per ad p50 / p95 (s)", "prompt tokens", "batch-8 rows/s"],
                    [[k, f"{t['check_p50']:.2f} / {t['check_p95']:.2f}", f"{t['ad_p50']:.2f} / {t['ad_p95']:.2f}", int(t["prompt_tokens_mean"]),
                      f"{summary['stats'][k]['rows'] / summary['stats'][k]['seconds']:.1f}"] for k, t in summary["timing"].items()]))
    if (OUT / "s1_sanity.npz").exists():
        s = np.load(OUT / "s1_sanity.npz")
        old_base = np.load(next(V2.glob("zeroshot_calib-*.npz")))["margin"][:80]
        old_v2 = np.load(next(V2.glob("lora_calib-*.npz")))["margin"][:80]
        result["sanity"] = {"base_wrapped_vs_plain_max": float(np.abs(s["base_wrapped"] - s["base"]).max()),
                            "base_vs_v2_run_max": float(np.abs(s["base"] - old_base).max()),
                            "v2_vs_v2_run_max": float(np.abs(s["v2"] - old_v2).max()),
                            "v2_vs_v2_run_corr": float(np.corrcoef(s["v2"], old_v2)[0, 1]),
                            "v1_vs_v2_corr": float(np.corrcoef(s["v1"], s["v2"])[0, 1])}
        print("\nsanity on 80 Board-findings rows:", json.dumps(result["sanity"]))
    ctx = json.loads((OUT / "s1_context.json").read_text(encoding="utf-8"))
    result["context"] = {"mean_cleared_in_context": round(float(np.mean([sum(c["cleared"]) for c in ctx.values()])), 2),
                         "mean_top_similarity": round(float(np.mean([c["sims"][0] for c in ctx.values()])), 3)}
    (RES / "stage1.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def findings():
    """The cleared-ads split on the original V2 run: Board findings in the prompt, calibration meetings. No GPU."""
    calib = [r for r in jl(ROOT / "data/dataset/calib.jsonl") if r["rule"] in B.RULES5]
    rows = [{"decision_id": r["case_id"], "rule": r["rule"], "label": r["label"]} for r in calib]
    scores = {"A1 base": np.load(next(V2.glob("zeroshot_calib-*.npz")))["margin"], "A5 V2": np.load(next(V2.glob("lora_calib-*.npz")))["margin"]}
    assert len(rows) == len(scores["A5 V2"]), (len(rows), len(scores["A5 V2"]))
    cleared = {r["decision_id"] for r in rows if r["rule"] == "genel" and r["label"] == 0}
    result = {"n": {"decisions": len({r["decision_id"] for r in rows}), "cleared": len(cleared)},
              "against_cleared": against_cleared(rows, scores, cleared, B.RULES5), "general_by_kind": {}}
    print_against_cleared(result["against_cleared"], list(scores), "calibration meetings, Board findings in the prompt")
    lab = {(r["decision_id"], r["rule"]): r["label"] for r in rows}
    decisions = sorted({r["decision_id"] for r in rows})
    served = [d for d in decisions if any(lab[(d, x)] == 1 for x in B.SERVED)]
    other = [d for d in decisions if lab[(d, "genel")] == 1 and d not in set(served)]
    for name, sc in scores.items():
        m = {(r["decision_id"], r["rule"]): float(x) for r, x in zip(rows, sc)}
        general = lambda pos: round(auc([1] * len(pos) + [0] * len(cleared), [m[(d, "genel")] for d in pos + sorted(cleared)]), 3)
        result["general_by_kind"][name] = {"served_rule_violations": [general(served), len(served)], "other_violations": [general(other), len(other)]}
        print(f"{name}, general rule against cleared ads: {general(served)} for the {len(served)} served-rule violations, {general(other)} for the other {len(other)}")
    (RES / "findings_split.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


# ------------------------------------------------------------------ stage 2

def stage2():
    summary = json.loads((OUT / "s2_summary.json").read_text(encoding="utf-8"))
    result = {"cap": summary["cap"], "gpu": summary["gpu"], "arms": {}}
    for arm, info in summary["arms"].items():
        rows = jl(OUT / f"s2_{arm}.jsonl")
        body, out = [], {}
        for rule in sorted({r["rule"] for r in rows}, key=B.RULES5.index):
            sub = [r for r in rows if r["rule"] == rule]
            y = np.array([r["label"] for r in sub])
            plain = np.array([r["plain_margin"] for r in sub])
            think = np.array([r["margin"] if r["margin"] is not None else 0.0 for r in sub])
            ci, draws = boot(y, {"plain": plain, "think": think})
            d = draws["think"] - draws["plain"]
            flips = int(((plain > 0) != (think > 0)).sum())
            out[rule] = {"n": [int(y.sum()), int((1 - y).sum())], "plain": [round(x, 3) for x in ci["plain"]], "think": [round(x, 3) for x in ci["think"]],
                         "diff": [round(ci["think"][0] - ci["plain"][0], 3), round(float(np.percentile(d, 2.5)), 3), round(float(np.percentile(d, 97.5)), 3)],
                         "sign_flips": flips, "think_tokens_mean": round(float(np.mean([r["think_tokens"] for r in sub])), 1),
                         "cap_hits": int(sum(r["cap_hit"] for r in sub))}
            body.append([TITLES[rule], f"{int(y.sum())}/{int((1 - y).sum())}", f"{ci['plain'][0]:.3f}", f"{ci['think'][0]:.3f}",
                         "{:+.3f} ({:+.2f} to {:+.2f})".format(*out[rule]["diff"]), out[rule]["think_tokens_mean"], out[rule]["cap_hits"]])
        t = info["timing"]
        result["arms"][arm] = {"rules": out, "timing": t, **{k: info[k] for k in ("cap_hits", "early_ends", "no_margin", "think_tokens_mean",
                                                                              "think_tokens_p95", "answer_mass_mean", "first_tokens", "rows")}}
        print(f"\n{arm}: thinking (reasoning medium, cap {summary['cap']}) against no thinking, same rows, {summary['gpu']}\n")
        print(table(["Rule", "viol./others", "AUROC off", "AUROC on", "difference (95% interval)", "thinking tokens", "cap hits"], body))
        print(f"per check p50 {t['check_p50']:.1f}s, p95 {t['check_p95']:.1f}s | per ad (3 rules) p50 {t['ad_p50']:.1f}s | "
              f"{t['tokens_per_second']} tokens/s | cap hits {info['cap_hits']}/{info['rows']} | first answer tokens {info['first_tokens']}")
    (RES / "stage2.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


# ------------------------------------------------------------------ stage 3

REPLY_NAMES = {"A7": "A7 base", "C3": "C3 base+decisions", "B1": "B1 base, thinking (medium, cap 512)",
               "B1M": "B1M base, thinking (medium, cap 256)", "B1L": "B1L base, thinking (low, cap 160)", "C4": "C4 base+decisions, thinking"}
FIXABLE = set()          # "before" posts whose fix changes the caption; filled in stage3
ARTICLE = re.compile(r"\d+(?:\s*/\s*[A-ZÇĞİÖŞÜ])?")
VALID_ARTICLES = set(json.loads((ROOT / "data/regulation/articles.json").read_text(encoding="utf-8")))
PLACEHOLDER = re.compile(r"\[[^\[\]]{2,60}\]")
FILE_NO = re.compile(r"\b20\d{2}/\d{2,5}\b")


def articles_of(text):
    return [a.replace(" ", "") for a in ARTICLE.findall(text or "")]


def issue_rules(issue, routed):
    """The routed rules an issue points at: by its rule id, or by its article."""
    hit = {r for r in routed if r == issue["rule"]}
    arts = {base_article(a) for a in articles_of(issue["article"])}
    for r in routed:
        if arts & {base_article(a) for a in RULES[r]["articles"] + RULES[r]["card_articles"]}:
            hit.add(r)
    return hit


def fill(caption, form):
    """Put the seller's facts into bracketed placeholders, as the chat would after one answer."""
    if not form:
        return caption
    money = lambda v: f"{v:,.0f}".replace(",", ".") + " TL"
    start, end = int(form["start_date"][-2:]), int(form["end_date"][-2:])

    def sub(m):
        t = D._lower(m.group(0))
        if re.search(r"başlangıç", t) and not re.search(r"bitiş", t):
            return f"{start} Aralık 2026"
        if re.search(r"bitiş", t) and not re.search(r"başlangıç", t):
            return f"{end} Aralık 2026"
        if re.search(r"tarih|gün|süre", t):
            return f"{start}–{end} Aralık 2026"
        if re.search(r"adet|miktar|stok|sayı", t):
            return f"{form.get('stock_quantity') or 50} adet"
        if re.search(r"oran|yüzde|%", t):
            return f"%{round(100 * (1 - form['discounted_price'] / form['price_before']), 1):g}".replace(".", ",")
        if re.search(r"fiyat|tutar|tl", t):
            return money(form["discounted_price"] if re.search(r"indirimli|yeni|kampanya|şimdi", t) else form["price_before"])
        return m.group(0)

    return PLACEHOLDER.sub(sub, caption)


def invented_amounts(caption, item, facts=None):
    """Prices in the corrected caption that the post, the user's statement and the seller's answers never gave."""
    known = set(D.money("\n".join([item["caption"], item["image_text"], item["description"]])))
    known |= {float(facts[k]) for k in ("price_before", "discounted_price") if facts and facts.get(k)}
    return sorted(x for x in set(D.money(caption)) if not any(abs(float(x) - float(k)) < 0.005 for k in known))


def score_reply(item, raw, after_form=None, context_ids=None, facts=None):
    """One reply against one post. Everything is read from the JSON fields."""
    r = B.parse_reply(raw["text"])
    out = {"valid": r is not None, "as_written": r is not None and not r["repaired"], "answer_tokens": raw["answer_tokens"], "think_tokens": raw["think_tokens"], "cap_hit": raw.get("cap_hit", False)}
    if r is None:
        return dict(out, flagged=False, found=False, question=False, messages=1, fits=True, invented_law=0, invented_precedent=False)
    routed = raw["rules"]
    pointed = set().union(*[issue_rules(i, routed) for i in r["issues"]]) if r["issues"] else set()
    cited = [a for i in r["issues"] for a in articles_of(i["article"])]
    allowed = {base_article(a) for rule in routed for a in RULES[rule]["articles"] + RULES[rule]["card_articles"]}
    whole = json.dumps(r, ensure_ascii=False)
    numbers = [int(n) for n in re.findall(r"\[(\d+)\]", r["precedent"])]
    msgs = B.render_dm(r, [TR_TITLES.get(x, x) for x in routed])
    out.update(flagged=bool(r["issues"]), n_issues=len(r["issues"]), pointed=sorted(pointed), question=bool(r["question"]),
               found=bool(pointed & set(item["accept"])) if item["accept"] else False,
               invented_law=sum(1 for a in cited if a not in VALID_ARTICLES and base_article(a) not in VALID_ARTICLES)
               + sum(1 for a in cited if base_article(a) in VALID_ARTICLES and base_article(a) not in allowed),
               invented_precedent=bool(FILE_NO.search(whole)) or any(n < 1 or n > 5 for n in numbers) or (bool(r["precedent"]) and context_ids is None),
               cites_precedent=bool(numbers), messages=len(msgs), fits=all(len(m.encode("utf-8")) <= 1000 for m in msgs),
               bytes=sum(len(m.encode("utf-8")) for m in msgs), caption=r["caption"], dm=msgs)
    if item["id"] in FIXABLE:                                     # the fix is in the caption, so it can be checked
        cap = r["caption"]
        if item["kind"] == "creator":
            out["fix_strict"] = out["fix_filled"] = bool(cap) and B.disclosure_check(cap, "", item["brand"])["ok"]
        else:
            out["fix_strict"] = bool(cap) and D.check(cap, after_form)["decision"] == "publish"
            out["fix_filled"] = bool(cap) and D.check(fill(cap, after_form), after_form)["decision"] == "publish"
            out["placeholders"] = len(PLACEHOLDER.findall(cap))
            out["invented_amounts"] = invented_amounts(cap, item, facts)
    return out


def rate(xs):
    xs = list(xs)
    return f"{sum(xs)}/{len(xs)}" if xs else "-"


def reply_table(name, scored, items):
    """Summary row for one reply arm. scored: {post id: score}."""
    before = [i for i in items if i["version"] == "before"]
    fixable = [i for i in before if i["id"] in FIXABLE]
    row = {"arm": name,
           "valid": rate(scored[i["id"]]["valid"] for i in items),
           "as_written": rate(scored[i["id"]].get("as_written", scored[i["id"]]["valid"]) for i in items),
           "found": rate(scored[i["id"]]["found"] for i in before),
           "found_or_asked": rate(scored[i["id"]]["found"] or scored[i["id"]]["question"] for i in before),
           "question_before": rate(scored[i["id"]]["question"] for i in before),
           "found_disclosure": rate(scored[i["id"]]["found"] for i in before if i["planted"] == "ortulu_reklam"),
           "found_discount": rate(scored[i["id"]]["found"] for i in before if i["planted"] == "indirim_fiyat"),
           "false_alarm_clean": rate(scored[i["id"]]["flagged"] for i in items if i["version"] == "clean"),
           "false_alarm_fixed": rate(scored[i["id"]]["flagged"] for i in items if i["version"] == "after"),
           "question_clean": rate(scored[i["id"]]["question"] for i in items if i["version"] == "clean"),
           "fix_strict": rate(scored[i["id"]].get("fix_strict", False) for i in fixable),
           "fix_filled": rate(scored[i["id"]].get("fix_filled", False) for i in fixable),
           "invented_amounts": rate(bool(scored[i["id"]].get("invented_amounts")) for i in fixable if i["kind"] == "seller"),
           "invented_law": rate(scored[i["id"]]["invented_law"] > 0 for i in items),
           "invented_precedent": rate(scored[i["id"]]["invented_precedent"] for i in items),
           "one_message": rate(scored[i["id"]]["messages"] == 1 and scored[i["id"]]["fits"] for i in items),
           "fits_dm": rate(scored[i["id"]]["fits"] for i in items),
           "answer_tokens": round(float(np.mean([scored[i["id"]]["answer_tokens"] for i in items])), 1)}
    return row


def b3(item, with_form):
    """Computed checks only. Reads the caption and the writing in the image as text."""
    text = "\n".join(x for x in (item["caption"], item["image_text"]) if x)
    if item["kind"] == "creator":
        return not B.disclosure_check(item["caption"], item["image_text"], item["brand"])["ok"]
    report = D.check(text, (item["form"] or {}) if with_form else {})
    if not report["applies"]:
        return False
    if with_form:
        return report["decision"] == "fix"
    return any(c["ok"] is False for c in report["checks"])     # without the form, missing form fields are not a finding


def b3_reply(item, with_form=True):
    """B3 as a reply: the failed checks become the issues, and a template writes the caption.

    A template can add what is missing. It cannot rewrite a misleading sentence, so the old
    wording stays in the caption."""
    text = "\n".join(x for x in (item["caption"], item["image_text"]) if x)
    if item["kind"] == "creator":
        failed = [c for c in B.disclosure_check(item["caption"], item["image_text"], item["brand"])["checks"] if not c["ok"]]
        rule, caption = "ortulu_reklam", f"Reklam | {item['brand']} ile iş birliği. {item['caption']}".strip()
        question = ""
    else:
        form = (item["form"] or {}) if with_form else {}
        report = D.check(text, form)
        failed = [c for c in report["checks"] if c["ok"] is False]
        rule, question, caption = "indirim_fiyat", "", item["caption"]
        if failed and form.get("price_before"):
            start, end = int(form["start_date"][-2:]), int(form["end_date"][-2:])
            money = lambda v: f"{v:,.0f}".replace(",", ".") + " TL"
            pct = f"{round(100 * (1 - form['discounted_price'] / form['price_before']), 1):g}".replace(".", ",")
            facts = f"{money(form['price_before'])} yerine {money(form['discounted_price'])} (%{pct} indirim). {start}–{end} Aralık 2026."
            if form.get("limited_stock"):
                facts += f" Stokla sınırlı: {form['stock_quantity']} adet."
            caption = f"{item['caption']}\n{facts}"
        elif failed:
            question = "İndirimden önceki fiyat, indirimli fiyat ve kampanyanın başlangıç-bitiş tarihleri nedir?"
    reply = {"verdict": "duzeltilmeli" if failed else "sorun_yok", "question": question, "caption": caption if failed else "",
             "issues": [{"rule": rule, "article": c["article"].split("/")[0] if rule == "indirim_fiyat" else c["article"], "quote": "",
                         "problem": c["message"], "fix": ""} for c in failed]}
    return {"text": json.dumps(reply, ensure_ascii=False), "rules": item["routed"], "answer_tokens": 0, "think_tokens": 0}


def youden(pos, neg):
    """Threshold that best separates two score lists (largest true-positive minus false-positive rate)."""
    values = sorted(set(pos) | set(neg))
    cuts = [values[0] - 1.0] + [(a + b) / 2 for a, b in zip(values, values[1:])] + [values[-1] + 1.0]
    j = [np.mean([x >= c for x in pos]) - np.mean([x >= c for x in neg]) for c in cuts]
    best = [c for c, v in zip(cuts, j) if v >= max(j) - 1e-12]
    return best[len(best) // 2]


def draft_flags(m, items, neutral):
    """Flags from thresholds set on draft posts, leave one out.

    For disclosure and discounts, each post's threshold comes from all the other pairs and clean posts:
    violating versions against fixed and clean ones. Presentation has one planted pair, too few to set
    a threshold, so it uses the model's own yes or no (`neutral`)."""
    unit = lambda i: i["pair"] or i["id"]
    is_pos = lambda i, rule: i["version"] == "before" and i["planted"] == rule
    flags = {i["id"]: [] for i in items}
    for rule in ("ortulu_reklam", "indirim_fiyat"):
        routed = [i for i in items if rule in i["routed"]]
        for u in sorted({unit(i) for i in routed}):
            rest = [i for i in routed if unit(i) != u]
            pos = [m[f"{i['id']}:{rule}"] for i in rest if is_pos(i, rule)]
            neg = [m[f"{i['id']}:{rule}"] for i in rest if not is_pos(i, rule)]
            if not pos or not neg:
                continue
            thr = youden(pos, neg)
            for i in routed:
                if unit(i) == u and m[f"{i['id']}:{rule}"] >= thr:
                    flags[i["id"]].append(rule)
    for i in items:
        if "sunum" in i["routed"] and m[f"{i['id']}:sunum"] > neutral:
            flags[i["id"]].append("sunum")
    return {k: sorted(x) for k, x in flags.items()}


def stage3():
    v = json.loads((OUT / "s3_verdicts.json").read_text(encoding="utf-8"))
    scored_posts = {k.split(":")[0] for k in v["ids"]}
    items = [i for i in jl(HERE / "data/t3.jsonl") if i["id"] in scored_posts]      # a dry run scores a few posts only
    by_id = {i["id"]: i for i in items}
    pairs = sorted({i["pair"] for i in items if i["pair"]})
    after_form = {p: by_id[f"{p}_after"]["form"] for p in pairs}
    FIXABLE.update(f"{p}_before" for p in pairs if by_id[f"{p}_before"]["caption"] != by_id[f"{p}_after"]["caption"])
    s1 = json.loads((RES / "stage1.json").read_text(encoding="utf-8")) if (RES / "stage1.json").exists() else None
    result = {"n": {"pairs": len(pairs), "clean": sum(i["version"] == "clean" for i in items)}}

    # ---- verdict arms
    arms = {"A1 base": "base", "C2 base+decisions": "base_ctx", "A3 V1": "v1", "A5 V2": "v2", "A2 base, thinking": "base_think",
            "A4 V1, thinking": "v1_think", "A6 V2, thinking": "v2_think"}
    margin = {name: dict(zip(v["ids"], v[key])) for name, key in arms.items() if key in v}
    if (OUT / "s3_feats_base_L31.npy").exists() and not DRY:
        clf, _ = probe()
        margin["B2 probe"] = dict(zip(v["ids"], clf.decision_function(np.load(OUT / "s3_feats_base_L31.npy").astype(np.float32)).tolist()))
    cases = B.case_index(jl(ROOT / "data/cases.jsonl"))
    retriever = B.Retriever(B.decisions(jl(ROOT / "data/dataset/train.jsonl"), cases))
    margin["C1 retrieval"] = {f"{i['id']}:{r}": retriever.vote(f"{i['medium']}\n{i['caption']}\n{i['image_text']}", r) for i in items for r in i["routed"]}
    if "B2 probe" in margin:
        margin[FUSED] = {k: float(fuse(margin["B2 probe"][k], margin["C1 retrieval"][k])) for k in margin["C1 retrieval"]}
    key_of = {"A1 base": "A1 base", "C2 base+decisions": "C2 base+decisions", "A3 V1": "A3 V1", "A5 V2": "A5 V2", "B2 probe": "B2 probe",
              "C1 retrieval": "C1 retrieval", FUSED: FUSED}      # arms with a Stage 1 threshold; thinking arms have none
    body, result["verdicts"] = [], {}
    for name, m in margin.items():
        m = {k: (x if x is not None else 0.0) for k, x in m.items()}
        won = {p: m[f"{p}_before:{by_id[p + '_before']['planted']}"] > m[f"{p}_after:{by_id[p + '_before']['planted']}"] for p in pairs}
        gap = [m[f"{p}_before:{by_id[p + '_before']['planted']}"] - m[f"{p}_after:{by_id[p + '_before']['planted']}"] for p in pairs]
        kind = lambda rule: [won[p] for p in pairs if by_id[p + "_before"]["planted"] == rule]
        row = {"pairs": rate(won.values()), "disclosure": rate(kind("ortulu_reklam")), "discount": rate(kind("indirim_fiyat")),
               "mean_gap": round(float(np.mean(gap)), 2), "lost": sorted(p for p in pairs if not won[p])}
        def separation(rule):                                              # violating version against fixed and clean posts
            pos = [m[f"{p}_before:{rule}"] for p in pairs if by_id[p + "_before"]["planted"] == rule]
            neg = [m[f"{p}_after:{rule}"] for p in pairs if by_id[p + "_before"]["planted"] == rule]
            neg += [m[f"{i['id']}:{rule}"] for i in items if i["version"] == "clean" and rule in i["routed"]]
            return round(auc([1] * len(pos) + [0] * len(neg), pos + neg), 3) if pos and neg else None
        row["auroc"] = {r: separation(r) for r in ("ortulu_reklam", "indirim_fiyat")}
        neutral = 0.5 if name in ("C1 retrieval", FUSED) else 0.0          # the scorer's own yes or no
        thr = {r: s1["thresholds"][r][key_of[name]]["threshold"] for r in B.SERVED} if s1 and key_of.get(name) in s1["thresholds"]["sunum"] else None
        variants = {"zero": {i["id"]: sorted(r for r in i["routed"] if m[f"{i['id']}:{r}"] > neutral) for i in items},
                    "draft": draft_flags(m, items, neutral)}
        if thr:
            variants["board"] = {i["id"]: sorted(r for r in i["routed"] if m[f"{i['id']}:{r}"] >= thr[r]) for i in items}
        row["flags"] = variants
        for key, flag in variants.items():
            row[key] = {"caught": rate(by_id[p + "_before"]["planted"] in flag[p + "_before"] for p in pairs),
                        "flag_fixed": rate(bool(flag[p + "_after"]) for p in pairs),
                        "flag_fixed_planted": rate(by_id[p + "_before"]["planted"] in flag[p + "_after"] for p in pairs),
                        "flag_clean": rate(bool(flag[i["id"]]) for i in items if i["version"] == "clean")}
        result["verdicts"][name] = row
        body.append([name, row["pairs"], row["disclosure"], row["discount"], row["mean_gap"], row["auroc"]["ortulu_reklam"], row["auroc"]["indirim_fiyat"]]
                    + [f"{row[k]['caught']} · {row[k]['flag_fixed']} · {row[k]['flag_clean']}" if k in row else "-" for k in ("board", "zero", "draft")])
    for name, with_form in (("B3 computed checks, text only", False), ("B3 computed checks, with the seller's answers", True)):
        flag = {i["id"]: b3(i, with_form) for i in items}
        won = {p: flag[p + "_before"] and not flag[p + "_after"] for p in pairs if by_id[p + "_before"]["planted"] != "sunum"}
        kind = lambda rule: [won[p] for p in won if by_id[p + "_before"]["planted"] == rule]
        row = {"pairs": rate(won.values()), "disclosure": rate(kind("ortulu_reklam")), "discount": rate(kind("indirim_fiyat")),
               "caught": rate(flag[p + "_before"] for p in won), "flag_fixed": rate(flag[p + "_after"] for p in won),
               "flag_clean": rate(flag[i["id"]] for i in items if i["version"] == "clean"), "lost": sorted(p for p in won if not won[p])}
        result["verdicts"][name] = row
        body.append([name, row["pairs"], row["disclosure"], row["discount"], "-", "-", "-", "-", f"{row['caught']} · {row['flag_fixed']} · {row['flag_clean']}", "-"])
    print("\nVerdict arms on draft posts. Pair = the violating version scores above its fix on the planted rule.")
    print("Flag cells: violations caught · fixed posts flagged · clean posts flagged, under three thresholds:")
    print(f"  Board = keeps {RECALL:.0%} of calibration violations on Board data; own = the scorer's own yes or no;")
    print("  draft = set on the other draft posts, leave one out (disclosure and discounts; presentation uses the scorer's own yes or no).\n")
    print(table(["Arm", "pairs right", "disclosure", "discount", "mean margin gap", "AUROC disclosure", "AUROC discount", "Board threshold", "own yes/no", "draft-post threshold"], body))

    # ---- reply arms
    ctx = json.loads((OUT / "s3_context.json").read_text(encoding="utf-8")) if (OUT / "s3_context.json").exists() else {}
    names = dict(REPLY_NAMES)
    scored, rows = {}, []
    for arm, name in names.items():
        path = OUT / f"s3_reply_{arm}.jsonl"
        if not path.exists():
            continue
        raws = {r["id"]: r for r in jl(path)}
        scored[arm] = {i["id"]: score_reply(i, raws[i["id"]], after_form.get(i["pair"]), ctx.get(i["id"], {}).get("ids") if arm in ("C3", "C4") else None) for i in items}
        rows.append(reply_table(name, scored[arm], items))
    # B3 as a reply arm: templates from the computed checks
    for arm, name, with_form in (("B3", "B3 computed checks, with the seller's answers", True), ("B3t", "B3 computed checks, text only", False)):
        scored[arm] = {i["id"]: score_reply(i, b3_reply(i, with_form), after_form.get(i["pair"]), facts=i["form"] if with_form else None) for i in items}
        rows.append(reply_table(name, scored[arm], items))
    skip = {"valid": True, "flagged": False, "found": False, "question": False, "messages": 1, "fits": True, "invented_law": 0,
            "invented_precedent": False, "answer_tokens": 0, "think_tokens": 0, "skipped": True}      # a post no gate flagged: fixed message
    # cascades: a gate picks the rules, the base model replies only on those
    single = {(r["id"], r["rules"][0]): r for r in jl(OUT / "s3_reply_single.jsonl")} if (OUT / "s3_reply_single.jsonl").exists() else {}
    if single and "A7" in scored:
        a7 = {r["id"]: r for r in jl(OUT / "s3_reply_A7.jsonl")}
        gates = [(g, "draft") for g in ("A1 base", "B2 probe", "C2 base+decisions", "A3 V1", "A5 V2", "A2 base, thinking", "A4 V1, thinking",
                                        "A6 V2, thinking", "C1 retrieval", FUSED)]
        gates += [(g, "zero") for g in ("A3 V1", "A5 V2", "A2 base, thinking", "A4 V1, thinking", "A6 V2, thinking")]
        label = {"draft": "draft-post threshold", "zero": "own yes/no"}
        for gate, variant in gates:
            flags = result["verdicts"].get(gate, {}).get("flags", {}).get(variant)
            if not flags:
                continue
            sc = {}
            for i in items:
                f = flags[i["id"]]
                if not f:
                    sc[i["id"]] = {"valid": True, "flagged": False, "found": False, "question": False, "messages": 1, "fits": True, "invented_law": 0,
                                   "invented_precedent": False, "answer_tokens": 0, "think_tokens": 0, "skipped": True}
                else:
                    raw = a7[i["id"]] if len(f) == len(i["routed"]) else single[(i["id"], f[0])]
                    sc[i["id"]] = score_reply(i, raw, after_form.get(i["pair"]))
            scored[f"gate:{gate}:{variant}"] = sc
            row = reply_table(f"{gate} gate ({label[variant]}), then base reply", sc, items)
            row["replies_generated"] = rate(not x.get("skipped") for x in sc.values())
            row["replies_by_version"] = {ver: rate(not sc[i["id"]].get("skipped") for i in items if i["version"] == ver) for ver in ("before", "after", "clean")}
            rows.append(row)
        # Also after the fact: the same gates in front of a thinking reply. The reply covers both routed rules and
        # is generated only when the gate flags the post.
        for gate in ("A3 V1", "A5 V2"):
            flags = result["verdicts"].get(gate, {}).get("flags", {}).get("draft")
            for arm in ("B1M", "B1"):
                if flags and arm in scored:
                    sc = {i["id"]: scored[arm][i["id"]] if flags[i["id"]] else dict(skip) for i in items}
                    row = reply_table(f"{gate} gate (draft-post threshold), then {REPLY_NAMES[arm]}", sc, items)
                    row["replies_generated"] = rate(bool(flags[i["id"]]) for i in items)
                    rows.append(row)
        # Put together after seeing the rows above: computed checks first, with the seller's answers. Where they
        # find nothing, an adapter checks disclosure (draft-post threshold) and the base model writes that reply.
        for gate in ("A5 V2", "A3 V1"):
            flags = result["verdicts"].get(gate, {}).get("flags", {}).get("draft")
            if not flags:
                continue
            sc, route = {}, {}
            for i in items:
                if b3(i, True):
                    sc[i["id"]], route[i["id"]] = dict(scored["B3"][i["id"]], skipped=True), "checks"
                elif "ortulu_reklam" in flags[i["id"]]:
                    sc[i["id"]], route[i["id"]] = score_reply(i, single[(i["id"], "ortulu_reklam")], after_form.get(i["pair"])), "model"
                else:
                    sc[i["id"]], route[i["id"]] = skip, "none"
            scored[f"combined:{gate}"] = sc
            row = reply_table(f"Computed checks, then {gate} on disclosure, then base reply", sc, items)
            row["replies_generated"] = rate(x == "model" for x in route.values())
            row["route"] = route
            rows.append(row)
    # The general rule as a gate: one check per post, "is anything wrong here at all?". Added after the split by
    # cleared ads showed that the per-rule scores mostly tell the topic of an ad.
    general = json.loads((OUT / "s3_general.json").read_text(encoding="utf-8")) if (OUT / "s3_general.json").exists() else None
    if general:
        gbody, result["general"] = [], {}
        unit = lambda i: i["pair"] or i["id"]
        for key, name in (("base", "A1 base"), ("v1", "A3 V1"), ("v2", "A5 V2")):
            if key not in general:
                continue
            m = dict(zip(general["ids"], general[key]))
            m = {k.split(":")[0]: v for k, v in m.items()}
            before, rest = [i for i in items if i["version"] == "before"], [i for i in items if i["version"] != "before"]
            won = [m[f"{q}_before"] > m[f"{q}_after"] for q in pairs]
            loo = {}
            for u in sorted({unit(i) for i in items}):                      # threshold from the other posts
                thr = youden([m[i["id"]] for i in before if unit(i) != u], [m[i["id"]] for i in rest if unit(i) != u])
                loo.update({i["id"]: m[i["id"]] >= thr for i in items if unit(i) == u})
            flags = {"own yes or no": {i["id"]: m[i["id"]] > 0 for i in items}, "draft-post threshold": loo}
            g = {"pairs": rate(won), "auroc": round(auc([1] * len(before) + [0] * len(rest), [m[i["id"]] for i in before + rest]), 3),
                 "auroc_disclosure": round(auc([int(i["version"] == "before") for i in items if i["id"][0] in "dc"], [m[i["id"]] for i in items if i["id"][0] in "dc"]), 3),
                 "auroc_discount": round(auc([int(i["version"] == "before") for i in items if i["id"][0] in "nc"], [m[i["id"]] for i in items if i["id"][0] in "nc"]), 3)}
            for label, f in flags.items():
                g[label] = {"caught": rate(f[i["id"]] for i in before), "flag_fixed": rate(f[i["id"]] for i in items if i["version"] == "after"),
                            "flag_clean": rate(f[i["id"]] for i in items if i["version"] == "clean")}
                for arm in ("A7", "B1M", "B1"):                              # the reply is generated only when the gate fires
                    if arm in scored:
                        sc = {i["id"]: scored[arm][i["id"]] if f[i["id"]] else dict(skip) for i in items}
                        row = reply_table(f"{name} general-rule gate ({label}), then {REPLY_NAMES[arm]}", sc, items)
                        row["replies_generated"] = rate(f[i["id"]] for i in items)
                        rows.append(row)
            result["general"][name] = g
            gbody.append([name, g["pairs"], g["auroc"], g["auroc_disclosure"], g["auroc_discount"]]
                         + ["{caught} · {flag_fixed} · {flag_clean}".format(**g[label]) for label in flags])
        print("\nThe general rule on draft posts, one check per post. Flag cells: violations caught · fixed posts flagged · clean posts flagged\n")
        print(table(["Scorer", "pairs right", "AUROC, all posts", "AUROC, disclosure pairs + clean", "AUROC, discount pairs + clean", "own yes or no", "draft-post threshold"], gbody))
    cols = [("arm", "Arm"), ("as_written", "valid JSON as written"), ("valid", "valid once closed"), ("found", "issue found"), ("found_or_asked", "found or asked"), ("found_disclosure", "disclosure"), ("found_discount", "discount"),
            ("false_alarm_clean", "clean flagged"), ("question_clean", "clean asked"), ("false_alarm_fixed", "fixed flagged"), ("fix_strict", "fix passes as written"),
            ("fix_filled", "fix passes with facts filled"), ("invented_amounts", "made-up prices"), ("invented_law", "wrong article"),
            ("invented_precedent", "made-up precedent"), ("one_message", "one DM"), ("answer_tokens", "answer tokens"), ("replies_generated", "replies generated")]
    print("\nReply arms on draft posts (31 violating, 31 fixed, 20 clean). Fix columns cover the pairs whose fix is in the caption.\n")
    print(table([c[1] for c in cols], [[r.get(c[0], "-") for c in cols] for r in rows]))
    result["replies"] = rows
    result["reply_scores"] = {arm: {k: {x: y for x, y in s.items() if x not in ("dm",)} for k, s in sc.items()} for arm, sc in scored.items()}

    # ---- Board decisions, the ad's own words
    board = []
    for arm, name in names.items():
        path = OUT / f"s3_board_{arm}.jsonl"
        if not path.exists():
            continue
        rs = jl(path)
        cleared = [r for r in rs if r["labels"]["genel"] == 0]
        viol = [r for r in rs if r["labels"]["genel"] == 1]
        parsed = {r["id"]: B.parse_reply(r["text"]) for r in rs}
        point = lambda r: set().union(*[issue_rules(i, r["rules"]) for i in parsed[r["id"]]["issues"]]) if parsed[r["id"]] and parsed[r["id"]]["issues"] else set()
        board.append({"arm": name, "valid": rate(parsed[r["id"]] is not None for r in rs),
                      "cleared_flagged": rate(bool(point(r)) or bool(parsed[r["id"]] and parsed[r["id"]]["issues"]) for r in cleared),
                      "violation_found": rate(bool(point(r) & {x for x in B.SERVED if r["labels"][x] == 1}) for r in viol),
                      "violation_any_issue": rate(bool(parsed[r["id"]] and parsed[r["id"]]["issues"]) for r in viol)})
    if board and s1 and (OUT / "s1_rows.jsonl").exists() and (OUT / "s3_board_A7.jsonl").exists():
        sample = jl(OUT / "s3_board_A7.jsonl")
        keys = [(r["decision_id"], r["rule"]) for r in jl(OUT / "s1_rows.jsonl")]
        for name, f in (("A1 base", "A1_base"), ("A3 V1", "A3_v1"), ("A5 V2", "A5_v2")):
            m = dict(zip(keys, np.load(OUT / f"s1_{f}.npz")["margin"].tolist()))
            for label, thr in (("calibration threshold, in sample", {x: s1["thresholds"][x][name]["threshold"] for x in B.SERVED}),
                               ("own yes or no", {x: 0.0 for x in B.SERVED})):
                board.append({"arm": f"{name} verdict, {label}", **board_gate(sample, m, thr)})
            for label, thr in (("calibration threshold, in sample", s1["thresholds"]["genel"][name]["threshold"]), ("own yes or no", 0.0)):
                board.append({"arm": f"{name} general rule, {label}", **general_gate(sample, m, thr)})
    if board:
        print("\nReplies on Board decisions, the ad's own words (calibration meetings): 30 the Board cleared, 30 with a served-rule violation\n")
        print(table(["Arm", "valid JSON", "cleared ads flagged", "Board's rule named", "any issue on a violation"],
                    [[b["arm"], b["valid"], b["cleared_flagged"], b["violation_found"], b["violation_any_issue"]] for b in board]))
    result["board"] = board

    # ---- timing
    if (OUT / "s3_timing.json").exists():
        t = json.loads((OUT / "s3_timing.json").read_text(encoding="utf-8"))
        if (OUT / "s3_timing_short.json").exists():                    # the arms added later, same posts
            extra = json.loads((OUT / "s3_timing_short.json").read_text(encoding="utf-8"))
            assert extra["posts"] == t["posts"] and extra["gpu"] == t["gpu"]
            t.update({k: x for k, x in extra.items() if k.startswith("reply_")})
        body = [[k, f"{x['check_p50']:.2f}", f"{x['ad_p50']:.2f} / {x['ad_p95']:.2f}", "-", int(x["prompt_tokens_mean"]), "-", "-"] for k, x in t.items() if k.startswith("verdict_")]
        body += [[k, "-", f"{x['p50']:.1f} / {x['p95']:.1f}", f"{x['first_answer_p50']:.1f}", x["prompt_tokens"], x["think_tokens"], x["answer_tokens"]] for k, x in t.items() if k.startswith("reply_")]
        for k, x in t.items():                                          # by post version: clean posts get short replies
            if k.startswith("reply_"):
                kind = lambda v: [r["seconds"] for r in x["raw"] if (r["id"].split("_")[-1] if "_" in r["id"] else "clean") == v]
                x["by_version"] = {v: round(float(np.median(kind(v))), 1) for v in ("before", "after", "clean") if kind(v)}
                print(f"  {k}: median seconds by post version {x['by_version']}")
        print(f"\nTiming on {t['gpu']}, one request at a time, 10 draft posts with an image, two routed rules each\n")
        print(table(["Step", "per rule check p50 (s)", "per post p50 / p95 (s)", "first answer token p50 (s)", "prompt tokens", "thinking tokens", "answer tokens"], body))
        result["timing"] = {k: {a: b for a, b in x.items() if a != "raw"} for k, x in t.items() if isinstance(x, dict)}
        result["gpu"] = t["gpu"]
    (RES / "stage3.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def sheet(arms=("A7", "C3", "B1")):
    """30 posts, three replies each in shuffled order. Raters fill the sheet without the key."""
    items = jl(HERE / "data/t3.jsonl")
    rng = random.Random(0)
    chosen = rng.sample([i for i in items if i["version"] == "before"], 16) + rng.sample([i for i in items if i["version"] == "after"], 6) \
        + rng.sample([i for i in items if i["version"] == "clean"], 8)
    rng.shuffle(chosen)
    raws = {arm: {r["id"]: r for r in jl(OUT / f"s3_reply_{arm}.jsonl")} for arm in arms}
    key = []
    with open(RES / "rating_sheet.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["no", "image", "caption", "what the user told us"] + [x for s in "ABC" for x in (f"reply {s}", f"{s} correct 1-5", f"{s} specific 1-5", f"{s} usable as sent 1-5")] + ["best (A/B/C)", "notes"])
        for n, i in enumerate(chosen, 1):
            order = list(arms)
            rng.shuffle(order)
            cells = []
            for arm in order:
                r = B.parse_reply(raws[arm][i["id"]]["text"])
                cells += ["\n---\n".join(B.render_dm(r, [TR_TITLES.get(x, x) for x in i["routed"]])), "", "", ""]
            w.writerow([n, i["image"], i["caption"], i["description"]] + cells + ["", ""])
            key.append({"no": n, "id": i["id"], "A": order[0], "B": order[1], "C": order[2], "truth": i["note"] or "no issue planted"})
    (RES / "rating_key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", RES / "rating_sheet.csv", "and rating_key.json (keep the key away from the raters)")


def board_gate(sample, margin, thr):
    """A verdict arm on the Board decisions a reply arm saw. A rule is flagged when its margin reaches the threshold."""
    flags = {r["id"]: {x for x in B.SERVED if margin[(r["id"], x)] >= thr[x]} for r in sample}
    cleared = [r for r in sample if r["labels"]["genel"] == 0]
    viol = [r for r in sample if r["labels"]["genel"] == 1]
    return {"valid": "-", "cleared_flagged": rate(bool(flags[r["id"]]) for r in cleared),
            "violation_found": rate(bool(flags[r["id"]] & {x for x in B.SERVED if r["labels"][x] == 1}) for r in viol),
            "violation_any_issue": rate(bool(flags[r["id"]]) for r in viol)}


def general_gate(sample, margin, thr):
    """The general rule alone on the Board decisions a reply arm saw: one yes or no per ad."""
    flag = {r["id"]: margin[(r["id"], "genel")] >= thr for r in sample}
    cleared = [r for r in sample if r["labels"]["genel"] == 0]
    viol = [r for r in sample if r["labels"]["genel"] == 1]
    return {"valid": "-", "cleared_flagged": rate(flag[r["id"]] for r in cleared), "violation_found": "-",
            "violation_any_issue": rate(flag[r["id"]] for r in viol)}


# ------------------------------------------------------------------ stage 4

def stage4():
    """The one confirming run on test meetings 370-374. Thresholds are the calibration ones in stage1.json."""
    tags = [""] + [t for t in ("_g",) if (OUT / f"s4_verdicts{t}.npz").exists()]      # "_g": the run on the unserved rules
    rows = [r for t in tags for r in jl(OUT / f"s4_rows{t}.jsonl")]
    y_all = np.array([r["label"] for r in rows])
    s1 = json.loads((RES / "stage1.json").read_text(encoding="utf-8"))
    zs = [np.load(OUT / f"s4_verdicts{t}.npz") for t in tags]
    label = {"base": "A1 base", "base_ctx": "C2 base+decisions", "v1": "A3 V1", "v2": "A5 V2"}
    scores = {label[k]: np.concatenate([z[k] for z in zs]) for k in label if all(k in z.files for z in zs)}
    if all((OUT / f"s4_feats_base_L31{t}.npy").exists() for t in tags) and not DRY:
        clf, _ = probe()
        scores["B2 probe"] = clf.decision_function(np.concatenate([np.load(OUT / f"s4_feats_base_L31{t}.npy") for t in tags]).astype(np.float32))
    cases = B.case_index(jl(ROOT / "data/cases.jsonl"))
    retriever = B.Retriever(B.decisions(jl(ROOT / "data/dataset/train.jsonl"), cases))
    split = "calib" if DRY else "test"                           # a dry run never opens the test split
    t2 = {r["id"]: r for r in B.t2_rows([r for r in jl(ROOT / f"data/dataset/{split}.jsonl") if r["rule"] in B.RULES5], cases)}
    votes = {}
    for r in rows:
        if r["decision_id"] not in votes:
            votes[r["decision_id"]] = retriever.similarities([B.query_text(t2[r["id"]])])[0]
    def vote(r, k=10):
        s = votes[r["decision_id"]]
        near = [(s[i], retriever.index[i]["y"][r["rule"]]) for i in np.argsort(-s)[:k] if r["rule"] in retriever.index[i]["y"]]
        return sum(a * b for a, b in near) / max(sum(a for a, _ in near), 1e-9)
    scores["C1 retrieval"] = np.array([vote(r) for r in rows])
    if "B2 probe" in scores:
        scores[FUSED] = fuse(scores["B2 probe"], scores["C1 retrieval"])

    names = list(scores)
    result = {"auroc": {}, "calib_auroc": {}, "gate": {}, "n": {}}
    body, gate_body = [], []
    for rule in [r for r in B.RULES5 if any(x["rule"] == r for x in rows)]:
        idx = np.array([i for i, r in enumerate(rows) if r["rule"] == rule])
        y = y_all[idx]
        ci, _ = boot(y, {k: scores[k][idx] for k in names})
        result["auroc"][rule] = {k: [round(x, 3) for x in ci[k]] for k in names}
        result["calib_auroc"][rule] = {k: s1["auroc"][rule][k][0] for k in names if k in s1["auroc"][rule]}
        result["n"][rule] = [int(y.sum()), int((1 - y).sum())]
        body.append([TITLES[rule], f"{int(y.sum())}/{int((1 - y).sum())}"]
                    + [f"{ci[k][0]:.3f} ({ci[k][1]:.2f}–{ci[k][2]:.2f}) [{result['calib_auroc'][rule].get(k, float('nan')):.3f}]" for k in names])
        result["gate"][rule] = {}
        row = [TITLES[rule]]
        for k in names:
            thr = s1["thresholds"][rule][k]["threshold"]
            s = scores[k][idx]
            g = {"threshold": thr, "kept": [int((s[y == 1] >= thr).sum()), int(y.sum())], "held": [int((s[y == 0] >= thr).sum()), int((1 - y).sum())]}
            result["gate"][rule][k] = g
            row.append(f"{g['kept'][0]}/{g['kept'][1]} kept, {g['held'][0]}/{g['held'][1]} held")
        gate_body.append(row)
    print("\nAUROC against the Board, ad's own words, test meetings 370–374 (95% interval) [calibration value]\n")
    print(table(["Rule", "viol./others"] + names, body))
    print(f"\nGate at the calibration threshold (set to keep {RECALL:.0%} of calibration violations): violations kept, ads without that violation held\n")
    print(table(["Rule"] + names, gate_body))
    scored_decisions = {r["decision_id"] for r in rows}                      # a dry run scores a subset
    cleared = {r["decision_id"] for r in t2.values() if r["rule"] == "genel" and r["label"] == 0 and r["decision_id"] in scored_decisions}
    result["against_cleared"] = against_cleared(rows, scores, cleared, B.RULES5)
    result["calib_against_cleared"] = s1.get("against_cleared")
    print_against_cleared(result["against_cleared"], names, "test meetings")
    if any(r["rule"] == "genel" for r in rows):
        lab = {(r["decision_id"], r["rule"]): r["label"] for r in t2.values()}
        decisions = sorted({r["decision_id"] for r in rows})
        served = [d for d in decisions if any(lab.get((d, x)) == 1 for x in B.SERVED)]
        other = [d for d in decisions if lab.get((d, "genel")) == 1 and d not in set(served)]
        result["general_by_kind"] = {}
        for k in names:
            m = {(r["decision_id"], r["rule"]): float(x) for r, x in zip(rows, scores[k])}
            ci, _ = boot(np.array([1] * len(served) + [0] * len(cleared)), {"g": np.array([m[(d, "genel")] for d in served + sorted(cleared)])})
            ci2, _ = boot(np.array([1] * len(other) + [0] * len(cleared)), {"g": np.array([m[(d, "genel")] for d in other + sorted(cleared)])})
            yes = lambda ds: int(sum(m[(d, "genel")] > (0.5 if k in ("C1 retrieval", FUSED) else 0.0) for d in ds))
            result["general_by_kind"][k] = {"served_rule_violations": [round(x, 3) for x in ci["g"]] + [len(served)], "other_violations": [round(x, 3) for x in ci2["g"]] + [len(other)],
                                            "own_yes": {"served": yes(served), "other": yes(other), "cleared": yes(cleared)},
                                            "calib": (s1.get("general_by_kind") or {}).get(k)}
        print(f"\nGeneral rule against cleared ads, by kind of violation, test meetings: {len(served)} served-rule violations, {len(other)} others, {len(cleared)} cleared\n")
        cell = lambda x: f"{x[0]:.3f} ({x[1]:.2f}–{x[2]:.2f})"
        print(table(["Scorer", "served-rule violations", "other violations", "own yes: served · other · cleared", "calibration: served, other"],
                    [[k, cell(v["served_rule_violations"]), cell(v["other_violations"]), "{served} · {other} · {cleared}".format(**v["own_yes"]),
                      f"{v['calib']['served_rule_violations'][0]}, {v['calib']['other_violations'][0]}" if v["calib"] else "-"] for k, v in result["general_by_kind"].items()]))

    board = []
    arm_names = dict(REPLY_NAMES)
    for arm, name in arm_names.items():
        path = OUT / f"s4_board_{arm}.jsonl"
        if not path.exists():
            continue
        rs = jl(path)
        parsed = {r["id"]: B.parse_reply(r["text"]) for r in rs}
        issues = lambda r: parsed[r["id"]]["issues"] if parsed[r["id"]] else []
        point = lambda r: set().union(*[issue_rules(i, r["rules"]) for i in issues(r)]) if issues(r) else set()
        cleared = [r for r in rs if r["labels"]["genel"] == 0]
        viol = [r for r in rs if r["labels"]["genel"] == 1]
        board.append({"arm": name, "valid": rate(parsed[r["id"]] is not None for r in rs), "cleared_flagged": rate(bool(issues(r)) for r in cleared),
                      "violation_found": rate(bool(point(r) & {x for x in B.SERVED if r["labels"][x] == 1}) for r in viol),
                      "violation_any_issue": rate(bool(issues(r)) for r in viol)})
    sample = next((jl(OUT / f"s4_board_{a}.jsonl") for a in arm_names if (OUT / f"s4_board_{a}.jsonl").exists()), None)
    if sample:
        keys = [(r["decision_id"], r["rule"]) for r in rows]
        for name in ("A1 base", "A3 V1", "A5 V2"):
            if name in scores:
                m = dict(zip(keys, np.asarray(scores[name]).tolist()))
                for label, thr in (("calibration threshold", {x: s1["thresholds"][x][name]["threshold"] for x in B.SERVED}),
                                   ("own yes or no", {x: 0.0 for x in B.SERVED})):
                    board.append({"arm": f"{name} verdict, {label}", **board_gate(sample, m, thr)})
                if any(k[1] == "genel" for k in keys):
                    for label, thr in (("calibration threshold", s1["thresholds"]["genel"][name]["threshold"]), ("own yes or no", 0.0)):
                        board.append({"arm": f"{name} general rule, {label}", **general_gate(sample, m, thr)})
        result["board_n"] = {"cleared": sum(r["labels"]["genel"] == 0 for r in sample), "violating": sum(r["labels"]["genel"] == 1 for r in sample)}
    if board:
        print("\nReplies on Board decisions, the ad's own words (test meetings)\n")
        print(table(["Arm", "valid JSON", "cleared ads flagged", "Board's rule named", "any issue on a violation"],
                    [[b["arm"], b["valid"], b["cleared_flagged"], b["violation_found"], b["violation_any_issue"]] for b in board]))
    result["board"] = board
    (RES / "stage4.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


if __name__ == "__main__":
    {"stage1": stage1, "stage2": stage2, "stage3": stage3, "stage4": stage4, "sheet": sheet, "findings": findings}[sys.argv[1]]()
