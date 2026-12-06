"""The V3 train candidate with both audits applied.

    python -X utf8 scripts/11_build_v3_train.py --old-cases old_cases.jsonl --bulletins DIR

Label audit (docs/data/audit-old-labels.md): repair respondents, re-read the PDF
meetings from the originals, drop findings with verdict wording, drop under-cited
family negatives, add no older `ispat` rows, cap rows per advertiser.
Leakage audit (docs/data/audit-old-leakage.md): drop anything linked to calib or
test, including released train rows, and deduplicate. Calib and test are copied
byte for byte (LF). Writes data/dataset-v3/; only release.json is tracked.
"""

import argparse
import collections
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uyum import leakage, oldcases  # noqa: E402
from uyum.dataset import read_jsonl  # noqa: E402
from uyum.oldaudit import bulletin_text, match_originals, segment  # noqa: E402
from uyum.rules import RULES  # noqa: E402

VERSION = "board-citations-v3"
NO_OLD_ROWS = ("ispat",)  # not rare, and older negatives miss more breaches


def filter_old_rows(rows: list[dict], cases: dict[str, dict], cap: int = 10) -> tuple[list[dict], collections.Counter]:
    """Rule-level filters for older rows. `cases` maps decision ID -> case. Released rows pass through."""
    old, kept_base, dropped = [], [], collections.Counter()
    for row in rows:
        if row["meeting"] > leakage.OLD_MEETINGS[1]:
            kept_base.append(row)
            continue
        case = cases[leakage.row_decision(row)]
        pattern = oldcases.UNDER_CITED.get(row["rule"])
        if row["rule"] in NO_OLD_ROWS:
            dropped["rule_without_old_rows"] += 1
        elif (pattern and row["label"] == 0 and case["label"] == "violation"
              and re.search(pattern, case["decision"], re.I)):
            dropped["under_cited_negative"] += 1
        else:
            old.append(dict(row, source="rk_bulletin_old", respondent=case["respondent"]))
    capped = oldcases.cap_per_advertiser(old, cap)
    dropped["advertiser_cap"] = len(old) - len(capped)
    return capped + kept_base, dropped


def encode(rows) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode("utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--old-cases", type=Path, required=True)
    ap.add_argument("--bulletins", type=Path, required=True, help="original rk_NNN.docx/pdf files")
    ap.add_argument("--out", type=Path, default=ROOT / "data/dataset-v3")
    args = ap.parse_args()
    base = ROOT / "data/dataset"
    if args.out.resolve() == base.resolve() or base.resolve() in args.out.resolve().parents:
        ap.error("--out must not be inside data/dataset")

    old, current = read_jsonl(args.old_cases), read_jsonl(ROOT / "data/cases.jsonl")
    blocks = {int(f.stem.split("_")[1]): segment(bulletin_text(f))
              for f in sorted(args.bulletins.glob("rk_*.*")) if f.suffix.lower() in (".docx", ".pdf")}
    selected, case_drops = oldcases.select_cases(old, current, match_originals(old, blocks))
    base_train = read_jsonl(base / "train.jsonl")
    result = leakage.build_candidate(selected, current, base_train)

    prepared = leakage.prepare_old_cases(selected)
    cases = dict(zip(leakage.decision_ids(prepared), prepared))
    rows, row_drops = filter_old_rows(result["rows"], cases)

    older = [r for r in rows if r["meeting"] <= leakage.OLD_MEETINGS[1]]
    overlap = oldcases.overlap_report(older, current)
    assert not any(overlap.values()), overlap
    assert len({r["id"] for r in rows}) == len(rows), "duplicate rule-row ID"

    files = {"train": encode(rows)}
    for split in ("calib", "test"):
        files[split] = (base / f"{split}.jsonl").read_bytes().replace(b"\r\n", b"\n")
    unique = {rule: {str(y): len({r["case_id"] for r in rows if r["rule"] == rule and r["label"] == y})
                     for y in (0, 1)} for rule in RULES}
    release = {
        "version": VERSION,
        "status": "candidate, train split only; not used for any training run",
        "splits": {s: {"rows": b.count(b"\n"), "sha256": hashlib.sha256(b).hexdigest()} for s, b in files.items()},
        "old_cases_sha256": hashlib.sha256(args.old_cases.read_bytes()).hexdigest(),
        "old_rows": len(older),
        "old_case_drops": dict(sorted(case_drops.items())),
        "old_row_drops": dict(sorted(row_drops.items())),
        "overlap_with_calib_test": overlap,
        "unique_cases_by_rule_and_label": unique,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    for split, data in files.items():
        (args.out / f"{split}.jsonl").write_bytes(data)
    (args.out / "release.json").write_bytes((json.dumps(release, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    (args.out / "exclusions.jsonl").write_bytes(encode(result["exclusions"]))
    print(json.dumps(release, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
