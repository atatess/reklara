"""Audit the labels parsed from Board bulletins before meeting 343 (issue #22).

Inputs are read, never written: the parsed old cases and the original DOCX/PDF
bulletins (untrusted data; run with `python -I -X utf8`).

    python -I -X utf8 scripts/08_audit_old_labels.py sample  --cases old_cases.jsonl
    python -I -X utf8 scripts/08_audit_old_labels.py compare --cases old_cases.jsonl --bulletins DIR
    python -I -X utf8 scripts/08_audit_old_labels.py packets --cases old_cases.jsonl --bulletins DIR --out DIR
    python -I -X utf8 scripts/08_audit_old_labels.py summarize
    python -I -X utf8 scripts/08_audit_old_labels.py leakage --cases old_cases.jsonl [--bulletins DIR]

DOCX needs only the standard library; the PDF bulletins need `pip install pypdfium2`.
"""

import argparse
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uyum.bulletins import parse_articles, parse_outcome, quoted_spans  # noqa: E402
from uyum.dataset import read_jsonl, write_jsonl  # noqa: E402
from uyum.oldaudit import (ERAS, bulletin_text, leak_rates, match_originals, narrative,  # noqa: E402
                           rule_rows, segment, squash, stratified_sample, verdict_auc,
                           weighted_rate, wilson)
from uyum.oldcases import advertiser_name_key, repair, select_cases  # noqa: E402
from uyum.rules import base_article  # noqa: E402

AUDIT = ROOT / "docs/data/audit-old-labels"
SNIPPET = {
    "ortulu_reklam": r"örtülü|etkileyici|reklam\s+olduğu",
    "sunum": r"alt\s*yazı|altyazı|dipnot|durağan\s+yazı|ana\s+vaa[td]",
    "indirim_fiyat": r"indirim|fiyat",
    "haksiz_uygulama": r"haksız\s+ticari\s+uygulama(?!lar\s+Yönetmeli)|aldatıcı\s+(?:ticari\s+)?(?:eylem|ihmal|uygulama)|saldırgan",
    "ispat": r"ispat|kanıtla",
    "genel": r"aykırı",
}


def originals(bulletins: Path) -> dict[int, list[dict]]:
    return {int(f.stem.split("_")[1]): segment(bulletin_text(f))
            for f in sorted(bulletins.glob("rk_*.*")) if f.suffix.lower() in (".docx", ".pdf")}


def clip(s: str, head: int, tail: int) -> str:
    return s if len(s) <= head + tail + 40 else f"{s[:head]} […{len(s) - head - tail} chars…] {s[-tail:]}"


def packet(i: int, row: dict, case: dict, orig: dict) -> str:
    rule = row["rule"]
    neg = row["bucket"] == "negative_on_violation"
    d = orig.get("decision", "")
    head, tail = (900, 1300) if neg else (550, 1050)
    lines = [
        f"#{i} {row['row_id']} era={row['era']} date={case['meeting_date']} bucket={row['bucket']} label={row['label']}",
        f"PARSED label={case['label']} families={sorted({base_article(a) for a in case['articles']})}",
        f"PARSED respondent: {case['respondent'][:200]}",
    ]
    for key in ("respondent", "findings", "ad_description", "decision"):
        if squash(case.get(key, "")) != squash(orig.get(key, "")):
            lines.append(f"DIFF {key}: parsed differs from original ({len(case.get(key, ''))} vs {len(orig.get(key, ''))} chars)")
    lines += [
        f"ORIG respondent: {orig.get('respondent', '')[:200]}",
        f"ORIG ad: {orig.get('ad_description', '')[:220]}",
        f"ORIG findings: {clip(orig.get('findings', ''), 420, 260)}",
        f"ORIG decision: {clip(d, head, tail)}",
    ]
    if len(d) > head + tail + 40:
        middle = d[head:-tail]
        hits = list(re.finditer(SNIPPET[rule], middle, re.I))[:3]
        for m in hits:
            lines.append(f"  mid[{rule}]: …{middle[max(0, m.start() - 110):m.end() + 110]}…")
    return "\n".join(lines)


def summarize(sample: list[dict], judgments: dict[str, dict]) -> dict:
    """Error counts per (check, rule, era) with Wilson intervals and population-weighted rates."""
    missing = [r["row_id"] for r in sample if r["row_id"] not in judgments]
    if missing:
        raise ValueError(f"{len(missing)} sampled rows have no judgment, e.g. {missing[:3]}")
    checks = ("label", "articles", "row_label", "findings", "respondent", "leak",
              "procedural_clear", "incidental_positive")
    out: dict = {}
    for check in checks:
        groups = collections.defaultdict(lambda: [0, 0])
        strata = collections.defaultdict(lambda: [0, 0, 0])
        for row in sample:
            j = judgments[row["row_id"]]
            if j.get(check) is None:
                continue
            wrong = int(bool(j[check]))
            rule, era, bucket = row["rule"], row["era"], row["bucket"]
            for key in (("all", "all", "all"), (rule, "all", "all"), ("all", era, "all"),
                        (rule, era, "all"), (rule, "all", bucket), (rule, era, bucket),
                        ("all", "all", bucket)):
                groups[key][0] += wrong
                groups[key][1] += 1
            s = strata[era, rule, bucket]
            s[0] += wrong
            s[1] += 1
            s[2] = row["stratum_size"]
        table = {}
        for key, (k, n) in sorted(groups.items()):
            lo, hi = wilson(k, n)
            table["|".join(key)] = {"errors": k, "n": n, "rate": k / n, "wilson95": [round(lo, 4), round(hi, 4)]}
        weighted = {}
        for rule, bucket in sorted({(r, b) for _, r, b in strata}):
            part = [tuple(v) for (e, r, b), v in strata.items() if (r, b) == (rule, bucket)]
            rate, lo, hi = weighted_rate(part)
            weighted[f"{rule}|{bucket}"] = {"rate": round(rate, 4), "ci95": [round(lo, 4), round(hi, 4)],
                                            "population": sum(p[2] for p in part)}
        out[check] = {"counts": table, "weighted_by_stratum": weighted}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("sample", "compare", "packets", "summarize", "leakage"))
    ap.add_argument("--cases", type=Path)
    ap.add_argument("--bulletins", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--seed", type=int, default=22)
    ap.add_argument("--per-file", type=int, default=10)
    args = ap.parse_args()

    if args.command == "summarize":
        sample = read_jsonl(AUDIT / "sample.jsonl")
        judged = {j["row_id"]: j for j in read_jsonl(AUDIT / "judgments.jsonl")}
        result = summarize(sample, judged)
        (AUDIT / "error_rates.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
        for check, block in result.items():
            total = block["counts"].get("all|all|all")
            if total:
                print(f"{check:10} {total['errors']:4}/{total['n']:<4} {total['rate']:.3f} {total['wilson95']}")
        return

    cases = read_jsonl(args.cases)
    if args.command == "leakage":
        current = [c for c in read_jsonl(ROOT / "data/cases.jsonl") if 343 <= c["meeting"] <= 364]
        groups = {name: [c for c in cases if lo <= c["meeting"] <= hi] for name, lo, hi in ERAS[1:]}
        groups["old 234-342"] = [c for c in cases if 234 <= c["meeting"] <= 342]
        groups["current train 343-364"] = current
        if args.bulletins:
            matched = match_originals(cases, originals(args.bulletins))
            kept, _ = select_cases(cases, read_jsonl(ROOT / "data/cases.jsonl"), matched, drop_leaky=False)
            groups["old repaired, before leak filter"] = kept
        auc_groups = {k: v for k, v in groups.items() if k != "old repaired, before leak filter"}
        key = lambda c: advertiser_name_key(repair(c)["respondent"])  # noqa: E731
        views = {
            "narrative (quoted ad copy removed)": lambda c: narrative(c["findings"]),
            "quoted ad copy only": lambda c: " ".join(quoted_spans(c["findings"], 3)),
            "findings as trained": lambda c: c["findings"],
        }
        result = {"marker_rates": leak_rates(groups),
                  "verdict_auroc": {name: verdict_auc(auc_groups, key, view) for name, view in views.items()}}
        (AUDIT / "leakage.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        for name, block in result["marker_rates"].items():
            for label, r in block.items():
                print(f"{name:34} {label:9} n={r['n']:5} " + " ".join(
                    f"{k}={100 * v['rate']:.1f}%" for k, v in r.items() if k != "n" and v["rate"] is not None))
        for view, block in result["verdict_auroc"].items():
            for name, v in block.items():
                print(f"AUROC {view:36} {name:24} {v['auroc_mean']:.3f} +- {v['auroc_sd']:.3f} ({v['clear']}/{v['violation']})")
        return

    if args.command == "sample":
        sample = stratified_sample(cases, seed=args.seed)
        write_jsonl(AUDIT / "sample.jsonl", sample)
        print(len(sample), "rows from", sum(1 for _ in rule_rows(cases)), "->", AUDIT / "sample.jsonl")
        return

    matched = match_originals(cases, originals(args.bulletins))
    if args.command == "compare":
        counts: collections.Counter = collections.Counter()
        for case, orig in zip(cases, matched):
            kind = "pdf" if case["meeting"] == 289 or case["meeting"] >= 337 else "docx"
            counts["cases", kind] += 1
            if orig is None:
                counts["unmatched", kind] += 1
                continue
            for key in ("respondent", "ad_description", "findings", "decision"):
                if squash(case.get(key, "")) != squash(orig.get(key, "")):
                    counts[key, kind] += 1
            # The same verdict and citation readers on the independently extracted decision.
            verdict = parse_outcome(orig.get("decision", ""))[0]
            counts["verdict", kind] += verdict != case["label"]
            articles = parse_articles(orig.get("decision", "")) if verdict == "violation" else []
            counts["articles", kind] += set(articles) != set(case["articles"])
        result = {f"{key[0]}|{key[1]}": n for key, n in sorted(counts.items())}
        (AUDIT / "fidelity.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
        for key, n in sorted(counts.items()):
            print(f"{key[0]:16} {key[1]:5} {n}")
        return

    index: collections.Counter = collections.Counter()
    by_key = {}
    for case, orig in zip(cases, matched):
        index[case["case_id"]] += 1
        by_key[case["case_id"], index[case["case_id"]]] = (case, orig or {})
    sample = read_jsonl(AUDIT / "sample.jsonl")
    args.out.mkdir(parents=True, exist_ok=True)
    for start in range(0, len(sample), args.per_file):
        chunk = [packet(i, r, *by_key[r["case_id"], r["occurrence"]])
                 for i, r in enumerate(sample[start:start + args.per_file], start)]
        (args.out / f"packet_{start // args.per_file:02d}.txt").write_text("\n\n".join(chunk) + "\n", encoding="utf-8")
    print("wrote packets to", args.out)


if __name__ == "__main__":
    main()
