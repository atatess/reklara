"""Population-wide checks behind docs/data/audit-old-labels.md (issue #22).

    python -I -X utf8 scripts/10_old_label_checks.py --cases old_cases.jsonl [--extra dist/old_train_rows.jsonl]

Reads only; writes docs/data/audit-old-labels/checks.json.
"""

import argparse
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uyum.dataset import (advertiser_key, balanced_sample, build_examples, grouped_dev_split,  # noqa: E402
                          read_jsonl, split_of)
from uyum.oldcases import PROCEDURAL_CLEAR, UNDER_CITED, advertiser_keys, file_key, repair  # noqa: E402
from uyum.rules import RULES, base_article, rule_label  # noqa: E402

RARE_BUCKETS = (("genel", 0), ("ortulu_reklam", 1), ("sunum", 1), ("indirim_fiyat", 1), ("haksiz_uygulama", 1))
V2_RULES = ["genel", "ortulu_reklam", "indirim_fiyat", "ispat", "sunum"]
ERAS = (("234-255", 234, 255), ("234-285", 234, 285), ("286-318", 286, 318), ("319-342", 319, 342),
        ("343-364", 343, 364), ("365-374", 365, 374))
# Wider than the filter's patterns: used to find candidates for the manual under-citation review.
KEYWORDS = dict(UNDER_CITED,
                indirim_fiyat=r"indirimli\s+satış|indirim\s+oran|indirimden\s+önceki|indirim\s+öncesi",
                ispat=r"ispatlan|kanıtlan|ispata\s+muhtaç",
                haksiz_uygulama=r"haksız\s+ticari\s+uygulama(?!lar\s+Yönetmeli)"
                                r"|aldatıcı\s+(?:ticari\s+)?(?:eylem|ihmal|uygulama)|saldırgan",
                sunum=r"alt\s*yazı|altyazı|dipnot|durağan\s+yazı|ana\s+vaa[td]",
                ortulu_reklam=r"örtülü\s+reklam")
UNPROVEN = r"ispata\s+muhtaç|ispatlanamadığı|ispat\s+edilemeyen|kanıtlanamadığı"


def between(cases, lo, hi):
    return [c for c in cases if lo <= c["meeting"] <= hi]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cases", type=Path, required=True)
    ap.add_argument("--extra", type=Path, help="rows written by 09_filter_old_cases.py")
    args = ap.parse_args()
    old = read_jsonl(args.cases)
    current = read_jsonl(ROOT / "data/cases.jsonl")
    train = read_jsonl(ROOT / "data/dataset/train.jsonl")
    out: dict = {}

    held = [repair(c) for c in current if split_of(c["meeting"]) in ("calib", "test")]
    held_keys = set().union(*(advertiser_keys(c["respondent"]) for c in held))
    held_files = {c["file_no"] for c in held}
    shares = lambda name: bool(advertiser_keys(name) & held_keys)  # noqa: E731

    # The pool proposed in the issue-22 note: build_examples on the unrepaired parse.
    raw = between(old, 234, 342)
    rows = [r for r in build_examples(raw + current) if r["meeting"] <= 342]
    names = collections.defaultdict(set)
    for c in raw:
        names[c["case_id"]].add(repair(c)["respondent"])
    leaked = [r for r in rows if any(shares(n) for n in names[r["case_id"]])]
    count = collections.Counter((r["rule"], r["label"]) for r in rows)
    bad = collections.Counter((r["rule"], r["label"]) for r in leaked)
    out["issue_22_proposed_pool"] = {
        "rows": len(rows), "cases": len({r["case_id"] for r in rows}),
        "rows_sharing_advertiser_with_calib_or_test": len(leaked),
        "cases_sharing_advertiser_with_calib_or_test": len({r["case_id"] for r in leaked}),
        "rare_rows": {f"{r}|{y}": [count[r, y], bad[r, y]] for r, y in RARE_BUCKETS},
    }

    names = collections.defaultdict(set)
    for c in current:
        if split_of(c["meeting"]) == "train":
            names[c["case_id"]].add(repair(c)["respondent"])
    hit = [r for r in train if any(shares(n) for n in names[r["case_id"]])]
    out["current_train_v2"] = {"rows_sharing_advertiser_with_calib_or_test": len(hit),
                               "cases": len({r["case_id"] for r in hit})}

    dated = {}
    for article, since in (("23/A", "2026-08-01"), ("24/A", "2019-06-30"), ("28/A", "2022-03-01"),
                           ("28/B", "2022-03-01"), ("28/C", "2022-03-01")):
        early = [c["case_id"] for c in old + current if c["meeting_date"] and c["meeting_date"] < since
                 and any(base_article(a) == article for a in c["articles"])]
        dated[article] = {"in_force": since, "cited_before": len(early), "examples": early[:8]}
    for name, cs in (("old 234-342", raw), ("current train 343-364", between(current, 343, 364)),
                     ("test 370-374", between(current, 370, 374))):
        dated["23/A"][name] = sum(any(a.startswith("23/A") for a in c["articles"]) for c in cs)
    dated["28-B written with a hyphen, parsed as article 4"] = [
        c["case_id"] for c in old if "28-B" in c["decision"] and "4" in c["articles"]]
    out["article_dates"] = dated

    screens: dict = {}
    for name, lo, hi in ERAS[1:5]:
        cs = between(old + current, lo, hi)
        screens[name] = {}
        for rule, pattern in KEYWORDS.items():
            negative = [c for c in cs if c["label"] == "violation" and rule_label(c, rule) == 0]
            screens[name][rule] = [sum(bool(re.search(pattern, c["decision"], re.I)) for c in negative), len(negative)]
    out["keyword_hits_in_family_negatives_on_violations"] = screens

    unproven, bare, six = {}, {}, {}
    for name, lo, hi in ERAS:
        violations = [c for c in between(old + current, lo, hi) if c["label"] == "violation"]
        bare[name] = [sum(not c["articles"] for c in violations), len(violations)]
        said = [c for c in violations if c["articles"] and re.search(UNPROVEN, c["decision"], re.I)]
        unproven[name] = [sum(not rule_label(c, "ispat") for c in said), len(said)]
        cited = [c for c in violations if c["articles"]]
        six[name] = [sum("6" in {base_article(a) for a in c["articles"]} and not rule_label(c, "ortulu_reklam")
                         for c in cited), len(cited)]
    out["violations_without_article_list"] = bare
    out["unproven_claim_wording_without_article_8_or_9"] = unproven
    out["article_6_without_22_or_23"] = six

    by_file = collections.defaultdict(list)
    for c in raw:
        by_file[file_key(c["file_no"])].append(repair(c))
    multi = [v for v in by_file.values() if len({c["meeting"] for c in v}) > 1]
    flips = [v for v in multi if len({c["label"] for c in v} - {"unknown"}) > 1]
    one = lambda v: len({advertiser_key(c["respondent"]) for c in v}) == 1  # noqa: E731
    later = collections.defaultdict(set)
    for c in between(current, 343, 364):
        later[file_key(c["file_no"])].add(advertiser_key(repair(c)["respondent"]))
    out["files"] = {
        "old_file_numbers_in_several_meetings": len(multi),
        "of_those_one_advertiser": sum(map(one, multi)),
        "with_different_verdicts": len(flips),
        "with_different_verdicts_and_one_advertiser": sum(map(one, flips)),
        "old_file_numbers_in_calib_or_test": len(set(by_file) & held_files),
        "old_decisions_decided_again_in_343_364": sum(
            bool({advertiser_key(c["respondent"]) for c in v} & later.get(k, set())) for k, v in by_file.items()),
    }

    out["procedural_or_scope_clears"] = {}
    for name, cs in (("old 234-342", raw), ("current train 343-364", between(current, 343, 364))):
        clears = [c for c in cs if c["label"] == "clear"]
        out["procedural_or_scope_clears"][name] = [
            sum(bool(PROCEDURAL_CLEAR.search(c["decision"])) for c in clears), len(clears)]

    if args.extra:
        extra = read_jsonl(args.extra)
        budget = {}
        for label, rules in (("five V2 rules", V2_RULES), ("all six rules", list(RULES))):
            for name, pool in (("train", train), ("train + filtered old", train + extra)):
                fit, _ = grouped_dev_split([r for r in pool if r["rule"] in rules], 300)
                sample = balanced_sample(fit, 400 * 2 * len(rules))
                buckets = collections.Counter((r["rule"], r["label"]) for r in fit)
                share = {f"{rule}|{y}": round(sum(r["meeting"] <= 342 for r in sample
                                                  if (r["rule"], r["label"]) == (rule, y))
                                              / (len(sample) // (2 * len(rules))), 3)
                         for rule in rules for y in (0, 1)}
                budget[f"{label}, {name}"] = {"fit_rows": len(fit), "smallest_bucket": min(buckets.values()),
                                              "sample_rows": len(sample),
                                              "per_bucket": len(sample) // (2 * len(rules)), "old_share": share}
        out["sampling_budget"] = budget

    path = ROOT / "docs/data/audit-old-labels/checks.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
