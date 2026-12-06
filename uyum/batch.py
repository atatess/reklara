"""Put a CSV of ads through the calibrated checker and save route, probability and article.

    python -m uyum.batch data/ads/platform_tr_20261204/curated.csv \\
        --adapter /content/g4/adapter --own-brand-ads --output runs/batch_platform.csv

CSV columns: `id`, `image_path` (relative to the CSV), `caption`, `ocr_text`, `medium`.
Optional: `sponsorship_confirmed` (1 / 0 / blank = unknown), `evidence_ortulu_reklam`,
and `expected` (publish / fix / escalate), which is compared with the route.

Writes one row per (ad, rule). Needs the Colab G4 (or `--four-bit`) and the adapter.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "runs/full/full/decision_config.json"
FIELDS = ("id", "route", "expected", "rule", "rule_route", "p_violation", "articles", "reason")


def read_ads(csv_path, own_brand_ads: bool = False) -> list[dict]:
    """-> [{id, expected, check: kwargs for Checker.check}]"""
    csv_path = Path(csv_path)
    ads = []
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            cell = lambda k: (row.get(k) or "").strip()
            sponsored = cell("sponsorship_confirmed")
            if sponsored not in ("", "0", "1"):
                raise ValueError(f"{cell('id')}: sponsorship_confirmed must be 1, 0 or blank")
            image = cell("image_path")
            if image:
                image = csv_path.parent / image
                if not image.is_file():
                    raise ValueError(f"{cell('id')}: missing image {image}")
            record = cell("evidence_ortulu_reklam")
            ads.append({"id": cell("id"), "expected": cell("expected"), "check": {
                "text": cell("caption"), "image": str(image) if image else None, "medium": cell("medium"),
                # No column means the writing in the image is unknown; an empty cell means there is none.
                "ocr_text": None if row.get("ocr_text") is None else row["ocr_text"].strip(),
                "sponsorship_confirmed": sponsored == "1" if sponsored else (False if own_brand_ads else None),
                "evidence": {"ortulu_reklam": record} if record else None}})
    return ads


def rows_for(ad: dict, result: dict) -> list[dict]:
    base = {"id": ad["id"], "route": result["decision"], "expected": ad["expected"]}
    rows = [dict(base, rule=r["rule"], rule_route=r["decision"], p_violation=r["p_violation"],
                 articles="; ".join(r["articles"]), reason=r.get("review_reason", ""))
            for r in result["rules"]]
    rows += [dict(base, rule=s["rule"], rule_route="skipped", reason=s["reason"]) for s in result["skipped"]]
    return rows or [dict(base, reason=result.get("review_reason", ""))]


def run(checker, ads: list[dict], output) -> dict:
    """Check every ad, writing as it goes. One failing ad is recorded and the rest still run."""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    summary = {"ads": len(ads), "publish": 0, "fix": 0, "escalate": 0, "error": 0, "mismatched": []}
    with open(output, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, FIELDS, restval="")
        writer.writeheader()
        for ad in ads:
            try:
                result = checker.check(**ad["check"])
                rows = rows_for(ad, result)
                route = result["decision"]
            except Exception as exc:  # e.g. out of memory on one large image
                route = "error"
                rows = [{"id": ad["id"], "route": route, "expected": ad["expected"],
                         "reason": f"{type(exc).__name__}: {exc}"}]
            writer.writerows(rows)
            f.flush()
            summary[route] += 1
            if ad["expected"] and ad["expected"] != route:
                summary["mismatched"].append(f"{ad['id']}: expected {ad['expected']}, got {route}")
            print(f"{ad['id']}: {route}", flush=True)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--adapter", type=Path, required=True, help="extracted PEFT adapter directory")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--own-brand-ads", action="store_true",
                        help="treat a blank sponsorship_confirmed as 0 (the advertiser's own ad)")
    parser.add_argument("--four-bit", action="store_true", help="untested fallback for cards under 70 GB")
    parser.add_argument("--image-tokens", type=int, choices=(512, 1024), default=1024)
    args = parser.parse_args(argv)
    if not (args.adapter / "adapter_config.json").is_file():
        parser.error("--adapter must be the extracted PEFT adapter directory")
    ads = read_ads(args.csv, args.own_brand_ads)
    config = json.loads(args.config.read_text(encoding="utf-8"))

    from peft import PeftModel

    from .model import load
    from .serve import Checker

    model, processor = load(config["model"], four_bit=args.four_bit or config["four_bit"])
    processor.image_processor.max_image_tokens = args.image_tokens
    checker = Checker(PeftModel.from_pretrained(model, args.adapter), processor, config)
    print(json.dumps(run(checker, ads, args.output), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
