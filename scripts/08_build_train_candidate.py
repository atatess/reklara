"""Candidate train split with Board meetings 234-342, filtered against calib/test.

    python scripts/08_build_train_candidate.py --old-cases data/raw/old_cases.jsonl

Writes data/dataset-v3-candidate/{train,calib,test,exclusions}.jsonl and
release.json. Reads data/dataset but never writes to it: calib and test are
copied byte for byte. No model is loaded. Findings and method:
docs/data/audit-old-leakage.md.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uyum import leakage  # noqa: E402
from uyum.dataset import balanced_sample, build_examples, grouped_dev_split, read_jsonl  # noqa: E402
from uyum.rules import RULES  # noqa: E402

VERSION = "board-citations-v3-candidate"
G4_RULES = ("genel", "ortulu_reklam", "indirim_fiyat", "ispat", "sunum")  # the five the G4 run trains


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encode(rows) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode("utf-8")


def lf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def sampling_preview(rows) -> dict:
    """What the G4 notebook's dev holdout and sampler would have to draw from. Counting only."""
    fit, dev = grouped_dev_split([r for r in rows if r["rule"] in G4_RULES], 300)
    rare = {rule: sum(r["rule"] == rule and r["label"] == int(rule != "genel") for r in fit)
            for rule in G4_RULES}
    return {"fit_rows": len(fit), "dev_rows": len(dev), "fit_rare_class": rare,
            "balanced_sample_of_4000": len(balanced_sample(fit, 4000))}


def build(old_path: Path, out: Path, cases_path: Path = ROOT / "data/cases.jsonl",
          base: Path = ROOT / "data/dataset") -> dict:
    out, base = Path(out).resolve(), Path(base).resolve()
    if out == base or base in out.parents:
        raise ValueError(f"Refusing to write into the base dataset: {base}")

    base_bytes = {s: (base / f"{s}.jsonl").read_bytes() for s in ("train", "calib", "test")}
    base_release = json.loads((base / "release.json").read_text(encoding="utf-8"))
    for split, data in base_bytes.items():
        # board-citations-v2 hashes were taken on a CRLF checkout; Git stores LF.
        known = {sha256(lf(data)), sha256(lf(data).replace(b"\n", b"\r\n"))}
        if base_release["splits"][split]["sha256"] not in known:
            raise ValueError(f"{split}.jsonl does not match {base_release['version']}")

    old_cases, current = read_jsonl(old_path), read_jsonl(cases_path)
    rebuilt = build_examples(current)
    for split, data in base_bytes.items():
        if lf(encode([r for r in rebuilt if r["split"] == split])) != lf(data):
            raise ValueError(f"{cases_path.name} no longer reproduces the released {split} split")

    base_train = read_jsonl(base / "train.jsonl")
    result = leakage.build_candidate(old_cases, current, base_train)
    rows, stats = result["rows"], result["stats"]
    if min(len(base_train), len(rows)) >= 1000:  # too small to sample in the test fixtures
        stats["sampling_preview"] = {"base": sampling_preview(base_train), "candidate": sampling_preview(rows)}
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate rule-row ID in the candidate train split")

    files = {"train": encode(rows), "calib": base_bytes["calib"], "test": base_bytes["test"]}
    exclusions = encode(result["exclusions"])
    release = {
        "version": VERSION,
        "status": "candidate, train split only; not used for any training run",
        "base_release": base_release["version"],
        "sources": {
            "old_cases": {"cases": len(old_cases), "sha256": sha256(Path(old_path).read_bytes()),
                          "meetings_used": list(leakage.OLD_MEETINGS)},
            "cases": {"path": "data/cases.jsonl", "cases": len(current),
                      "sha256_lf": sha256(lf(cases_path.read_bytes()))},
        },
        "splits": {s: {"rows": data.count(b"\n"), "sha256": sha256(data)} for s, data in files.items()},
        "exclusions": {"records": len(result["exclusions"]), "sha256": sha256(exclusions)},
        "date_corrections": {str(m): {"from": a, "to": b} for m, (a, b) in leakage.DATE_CORRECTIONS.items()},
        "thresholds": {k: getattr(leakage, k) for k in (
            "NEAR_JACCARD", "NEAR_CONTAINMENT", "NEAR_MIN_SHARED", "EXACT_MIN_WORDS",
            "SAME_FILE_CONTAINMENT", "SAME_FILE_SAME_ADVERTISER_CONTAINMENT", "CROSS_FILE_JACCARD")},
        "stats": stats,
    }
    for split in ("calib", "test"):
        release["splits"][split]["byte_identical_to"] = f"data/dataset/{split}.jsonl"

    out.mkdir(parents=True, exist_ok=True)
    for split, data in files.items():
        (out / f"{split}.jsonl").write_bytes(data)
    (out / "exclusions.jsonl").write_bytes(exclusions)
    (out / "release.json").write_bytes((json.dumps(release, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return release


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--old-cases", type=Path, default=ROOT / "data/raw/old_cases.jsonl")
    ap.add_argument("--out", type=Path, default=ROOT / "data/dataset-v3-candidate")
    args = ap.parse_args()
    release = build(args.old_cases, args.out)
    stats = release["stats"]
    for key, value in stats.items():
        if key not in ("rare_class",):
            print(f"{key}: {value}")
    print()
    parts = ("base_train_released", "candidate_old_part", "candidate_base_part", "candidate_total")
    print(f"{'rule (rare class)':28}" + "".join(f"{p:>24}" for p in parts))
    for rule in RULES:
        first = stats["rare_class"]["candidate_total"][rule]
        label = f"{rule} ({'cleared' if first['rare_label'] == 0 else 'violation'})"
        print(f"{label:28}" + "".join(
            f"{'{rows}r {unique_cases}c {unique_advertisers}a'.format(**stats['rare_class'][p][rule]):>24}"
            for p in parts))
    for split, info in release["splits"].items():
        print(split, info["rows"], info["sha256"])
    print("written to", args.out)


if __name__ == "__main__":
    main()
