"""data/cases.jsonl -> data/dataset/{train,calib,test}.jsonl, plus a summary.

    python scripts/02_build_dataset.py
"""

import collections
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uyum.dataset import build_examples, read_jsonl, write_jsonl  # noqa: E402
from uyum.rules import RULES  # noqa: E402

cases = read_jsonl(ROOT / "data/cases.jsonl")
examples = build_examples(cases)

release = {"version": "board-citations-v2", "splits": {}}
for split in ("train", "calib", "test"):
    rows = [e for e in examples if e["split"] == split]
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError(f"Duplicate rule-row ID in {split}")
    path = ROOT / f"data/dataset/{split}.jsonl"
    write_jsonl(path, rows)
    release["splits"][split] = {"rows": len(rows), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
(ROOT / "data/dataset/release.json").write_text(json.dumps(release, indent=2) + "\n", encoding="utf-8")

counts = collections.Counter((e["split"], e["rule"], e["label"]) for e in examples)
print(f"{'rule':18}" + "".join(f"{s + ' (viol/clear)':>24}" for s in ("train", "calib", "test")))
for rule in RULES:
    print(f"{rule:18}" + "".join(
        f"{str(counts[(s, rule, 1)]) + ' / ' + str(counts[(s, rule, 0)]):>24}"
        for s in ("train", "calib", "test")))
n_cases = {s: len({e["case_id"] for e in examples if e["split"] == s}) for s in ("train", "calib", "test")}
print("cases per split:", n_cases)
