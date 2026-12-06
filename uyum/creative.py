"""Paired, development-only comparison on independently labelled static ad images."""
from .cache import file_digest
from .dataset import load_team_ads
from .metrics import auroc
from .model import score


ARMS = ("caption", "caption_ocr", "caption_pixels", "caption_ocr_pixels")


def creative_rows(csv_path):
    rows = [r for r in load_team_ads(csv_path)
            if r["image"] and r["rule"] in {"ortulu_reklam", "sunum"}]
    hashes, partitions = {}, {}
    for row in rows:
        path = row["image"]
        if path not in hashes:
            hashes[path] = file_digest(path)
        if partitions.setdefault(hashes[path], row["split"]) != row["split"]:
            raise ValueError(f"Identical creative image spans splits: {row['id']}")
    return rows


def creative_dev(csv_path):
    rows = [r for r in creative_rows(csv_path) if r["split"] == "dev"]
    if not rows:
        raise ValueError("No labelled dev images for ortulu_reklam or sunum")
    if any(r["ocr_text"] is None for r in rows):
        raise ValueError("Provide the ocr_text column with Turkish OCR output for every dev image")
    return rows


def inputs_for(rows, arm):
    if arm not in ARMS:
        raise ValueError(f"Unknown input recipe: {arm}")
    if "ocr" in arm and any(row["ocr_text"] is None for row in rows):
        raise ValueError("OCR input requires an ocr_text column")
    return [dict(row, ad_description="", image=row["image"] if "pixels" in arm else None,
                 ocr_text=(row["ocr_text"] or "").strip() if "ocr" in arm else "") for row in rows]


def compare_inputs(model, processor, rows):
    result = {}
    for arm in ARMS:
        examples = inputs_for(rows, arm)
        margins = score(model, processor, examples, batch_size=1, max_length=6144)
        per_rule = {}
        for rule in sorted({r["rule"] for r in rows}):
            indices = [i for i, r in enumerate(rows) if r["rule"] == rule]
            labels = [rows[i]["label"] for i in indices]
            per_rule[rule] = {"n": len(indices), "positives": sum(labels),
                              "auroc": auroc(labels, margins[indices]) if len(set(labels)) == 2 else None}
        result[arm] = {"rules": per_rule, "margins": margins.tolist()}
    return result
