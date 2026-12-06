"""Build the extra training rows from pre-343 bulletins that passed the label audit.

    python -I -X utf8 scripts/09_filter_old_cases.py --cases old_cases.jsonl --bulletins DIR --out dist/old_train_rows.jsonl

Only writes `--out`. `data/dataset/` is read to match class shares and is never
modified; the run fails if any row overlaps calibration or test. Without
`--bulletins` (originals), the PDF bulletins are left out.
"""

import argparse
import collections
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uyum.dataset import read_jsonl  # noqa: E402
from uyum.oldaudit import bulletin_text, match_originals, segment  # noqa: E402
from uyum.oldcases import (cap_per_advertiser, era_matched, old_rows, overlap_report,  # noqa: E402
                           select_cases)
from uyum.rules import RULES  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cases", type=Path, required=True, help="parsed old cases (JSONL)")
    ap.add_argument("--bulletins", type=Path, help="directory of the original rk_NNN.docx/pdf files")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cap", type=int, default=10, help="rows per advertiser in each (rule, label) bucket")
    ap.add_argument("--keep-leaky", action="store_true", help="keep findings with verdict wording")
    ap.add_argument("--seed", type=int, default=22)
    ap.add_argument("--report", type=Path, help="also write the counts as JSON")
    args = ap.parse_args()

    dataset = (ROOT / "data/dataset").resolve()
    if dataset in args.out.resolve().parents:
        ap.error("--out must not be inside data/dataset")
    release = json.loads((dataset / "release.json").read_text(encoding="utf-8"))
    for split in ("train", "calib", "test"):
        # release.json hashes the CRLF bytes written on Windows; git checks out LF.
        lf = (dataset / f"{split}.jsonl").read_bytes().replace(b"\r\n", b"\n")
        digests = {hashlib.sha256(b).hexdigest() for b in (lf, lf.replace(b"\n", b"\r\n"))}
        if release["splits"][split]["sha256"] not in digests:
            raise SystemExit(f"data/dataset/{split}.jsonl does not match release.json")

    old = read_jsonl(args.cases)
    current = read_jsonl(ROOT / "data/cases.jsonl")
    originals = None
    if args.bulletins:
        blocks = {int(f.stem.split("_")[1]): segment(bulletin_text(f))
                  for f in sorted(args.bulletins.glob("rk_*.*")) if f.suffix.lower() in (".docx", ".pdf")}
        originals = match_originals(old, blocks)
    cases, dropped = select_cases(old, current, originals, drop_leaky=not args.keep_leaky)
    rows = old_rows(cases, current)
    capped = cap_per_advertiser(rows, args.cap, args.seed)
    train = read_jsonl(dataset / "train.jsonl")
    extra = era_matched(capped, train, seed=args.seed)
    overlap = overlap_report(extra, current)
    if any(overlap.values()):
        raise SystemExit(f"overlap with evaluation data: {overlap}")

    count = lambda rs: collections.Counter((r["rule"], r["label"]) for r in rs)  # noqa: E731
    stages = {"current_train": count(train), "old_eligible": count(rows),
              "old_after_cap": count(capped), "old_added": count(extra)}
    print(f"old cases {len(old)} -> kept {len(cases)}; dropped {dict(dropped)}")
    print(f"{'rule':17}{'label':>6}" + "".join(f"{s:>15}" for s in stages))
    for rule in RULES:
        for label in (1, 0):
            print(f"{rule:17}{label:>6}" + "".join(f"{c[rule, label]:>15}" for c in stages.values()))
    # LF on every OS, so the digest below can be compared across machines.
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in extra).encode("utf-8"))
    digest = hashlib.sha256(args.out.read_bytes()).hexdigest()
    print(f"{len(extra)} rows -> {args.out} sha256={digest}")
    print("overlap with calib/test:", overlap)
    if args.report:
        args.report.write_text(json.dumps({
            "seed": args.seed, "cap": args.cap, "drop_leaky": not args.keep_leaky,
            "originals": bool(originals), "cases_in": len(old), "cases_kept": len(cases),
            "dropped": dict(sorted(dropped.items())), "rows": len(extra), "sha256": digest, "overlap": overlap,
            "counts": {s: {f"{r}|{y}": n for (r, y), n in sorted(c.items())} for s, c in stages.items()},
        }, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
