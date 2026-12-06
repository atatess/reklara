"""Turn parsed Board cases (and the team's own labelled ads) into examples.

One example = one (ad, rule) pair with a 0/1 label. Splits are by meeting date
so the test set is the most recent Board meetings, and advertisers that appear
in a later split are removed from earlier ones.
"""

from __future__ import annotations

import csv
import json
import random
import re
from pathlib import Path

from .rules import RULES, rule_label

# Meeting numbers. 365+ were decided after Glimmer's 4 Jan 2026 knowledge cutoff.
SPLITS = {"train": (0, 364), "calib": (365, 369), "test": (370, 10_000)}


def read_jsonl(path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path, rows) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def advertiser_key(name: str) -> str:
    """Normalise a respondent name so 'X A.Ş.' and 'X Anonim Şirketi' group together."""
    s = name.lower()
    s = re.sub(r"\b(a\.?ş\.?|ltd\.?|şti\.?|anonim|limited|şirketi|sanayi|ticaret|ve|san\.?|tic\.?)\b", " ", s)
    s = re.sub(r"[^a-z0-9çğıöşü]+", " ", s).split()
    return " ".join(s[:3])


def split_of(meeting: int) -> str:
    for name, (lo, hi) in SPLITS.items():
        if lo <= meeting <= hi:
            return name
    raise ValueError(meeting)


def build_examples(cases: list[dict], rules: list[str] | None = None) -> list[dict]:
    rules = rules or list(RULES)
    later: dict[str, set[str]] = {"train": set(), "calib": set()}
    for c in cases:
        s, k = split_of(c["meeting"]), advertiser_key(c["respondent"])
        if not k:
            continue
        if s == "test":
            later["train"].add(k)
            later["calib"].add(k)
        elif s == "calib":
            later["train"].add(k)

    out = []
    occurrences: dict[str, int] = {}
    for c in cases:
        # A Board file can have separate decisions for several respondents.
        # Keep the shared case_id for splitting; distinguish the individual rows.
        case_id = c["case_id"]
        occurrence = occurrences.get(case_id, 0) + 1
        occurrences[case_id] = occurrence
        decision_id = case_id if occurrence == 1 else f"{case_id}#{occurrence}"
        if not c["findings"]:
            continue
        s, k = split_of(c["meeting"]), advertiser_key(c["respondent"])
        if s in later and k in later[s]:
            continue  # same advertiser shows up in a later split
        for rule in rules:
            y = rule_label(c, rule)
            if y is None:
                continue
            out.append({
                "id": f"{decision_id}:{rule}",
                "case_id": c["case_id"],
                "group": k or c["case_id"],
                "rule": rule,
                "label": y,
                "split": s,
                "source": "rk_bulletin",
                "meeting": c["meeting"],
                "meeting_date": c["meeting_date"],
                "sector": c["sector"],
                "medium": c["medium"],
                "ad_description": c["ad_description"],
                "ad_text": c["findings"],
                "image": None,
            })
    return out


def load_team_ads(csv_path, image_root=None) -> list[dict]:
    """Read data/ads/ads.csv (see data/ads/README.md). One row per ad; one
    `label_<rule>` column per rule, 1 / 0 / blank (= not labelled)."""
    csv_path = Path(csv_path)
    image_root = Path(image_root) if image_root else csv_path.parent
    out = []
    seen_ids, partitions = set(), {}
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if not (row.get("id") or "").strip():
                continue
            item = row["id"] = row["id"].strip()
            if item in seen_ids:
                raise ValueError(f"Duplicate creative ID: {item}")
            seen_ids.add(item)
            split = (row.get("split") or "test").strip() or "test"
            if split not in {"train", "dev", "calib", "test"}:
                raise ValueError(f"Unknown split for {item}: {split}")
            for field in ("advertiser", "campaign", "brand_group", "variant_group", "advertiser_id"):
                key = (row.get(field) or "").strip().casefold()
                if field == "advertiser_id" and key:
                    key = (row.get("platform") or "").strip().casefold() + "/" + key
                if key and partitions.setdefault((field, key), split) != split:
                    raise ValueError(f"{field} {key} spans creative splits")
            image = (row.get("image_path") or "").strip()
            for rule in RULES:
                v = (row.get(f"label_{rule}") or "").strip()
                if v not in ("0", "1"):
                    continue
                out.append({
                    "id": f"{row['id']}:{rule}",
                    "case_id": row["id"],
                    "group": (row.get("campaign") or row.get("advertiser") or row["id"]).strip().lower(),
                    "rule": rule,
                    "label": int(v),
                    "split": split,
                    "source": "team",
                    "medium": (row.get("medium") or "").strip(),
                    "ad_description": (row.get("description") or "").strip(),
                    "ad_text": (row.get("caption") or "").strip(),
                    "ocr_text": row.get("ocr_text"),
                    "image": str(image_root / image) if image else None,
                })
    return out


def grouped_dev_split(rows: list[dict], target_rows: int, seed: int = 0):
    """Hold out whole connected components of case and advertiser IDs before sampling."""
    parent = {}

    def root(key):
        parent.setdefault(key, key)
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    for row in rows:
        case = ("case", row["case_id"])
        group = ("group", row["group"])
        parent[root(case)] = root(group)
    components = {}
    for row in rows:
        components.setdefault(root(("case", row["case_id"])), []).append(row)
    groups = list(components.values())
    if len(groups) < 2 or target_rows < 1:
        raise ValueError("Need at least two independent groups and a positive dev target")
    random.Random(seed).shuffle(groups)
    dev, fit = [], []
    for i, group in enumerate(groups):
        (dev if len(dev) < target_rows and i < len(groups) - 1 else fit).extend(group)
    return fit, dev


def balanced_sample(examples: list[dict], n: int, seed: int = 0, max_oversample: int = 2) -> list[dict]:
    """Equal quotas per rule and class. Shrink the budget to fit the rarest bucket."""
    if n < 1 or max_oversample < 1 or not isinstance(max_oversample, int):
        raise ValueError("Expected a positive budget and integer replication limit")
    rng = random.Random(seed)
    buckets = {(rule, y): [] for rule in sorted({e["rule"] for e in examples}) for y in (0, 1)}
    for row in examples:
        buckets[row["rule"], row["label"]].append(row)
    quota = min(n // len(buckets), min(map(len, buckets.values())) * max_oversample) if buckets else 0
    if not quota:
        raise ValueError("Training needs both labels for each rule and room for every bucket")
    out = []
    for bucket in buckets.values():
        remaining = quota
        while remaining:
            rng.shuffle(bucket)
            draw = bucket[:remaining]
            out.extend(draw)
            remaining -= len(draw)
    rng.shuffle(out)
    return out
