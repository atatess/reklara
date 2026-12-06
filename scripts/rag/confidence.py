"""Fit Ember's confidence bands on calibration decisions, then report them once on test (MET-47). No network.

    python scripts/rag/confidence.py fit     # writes data/rag/confidence_ember_law.json
    python scripts/rag/confidence.py test    # reads it; never refits

Scores are the stored verdicts of the recommended setup (Ember low with the law block, arm `law-full`).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts/rag")]
import evaluate as E  # noqa: E402
from uyum import metrics  # noqa: E402
from uyum.rag import confidence as C  # noqa: E402

ARM = "law-full"
RULES = ["genel", "ortulu_reklam", "indirim_fiyat", "sunum", "ispat"]
OUT = E.RES / "confidence"


def rows(split):
    """rule -> (ids, raw scores, labels) for Board decisions the arm scored."""
    recs = E.done(ARM)
    board = [it for it in E.items(split) if it["set"] != "drafts"]
    out = {}
    for rule in RULES:
        ids, raw, y = [], [], []
        for it in board:
            r = recs.get(it["id"])
            if r and rule in it["labels"] and (v := r["parsed"].get(rule)) and v["p"] is not None:
                ids.append(it["id"]), raw.append(v["p"]), y.append(it["labels"][rule])
        out[rule] = (ids, raw, y)
    return out


def table(split, conf):
    lines, res = [], {}
    for rule, (ids, raw, y) in rows(split).items():
        y = np.array(y)
        p = np.array([conf.score(rule, r)["p_violation"] for r in raw])
        stated = np.array(raw, dtype=float) / 100
        th = conf.table[rule]["thresholds"]
        rep = metrics.report(y, p, th)
        res[rule] = rep | {"brier_stated": metrics.brier(y, stated), "ece_stated": metrics.ece(y, stated)}
        lines.append(f"{rule:14} n={rep['n']:3} viol={y.sum():3}  AUROC {rep['auroc']:.2f}  "
                     f"Brier stated {res[rule]['brier_stated']:.3f} -> {rep['brier']:.3f}  "
                     f"ECE {res[rule]['ece_stated']:.3f} -> {rep['ece']:.3f}  | caught {rep['violations_caught']:.2f} "
                     f"missed {rep['violations_missed']:.2f} cleared-held {rep['compliant_held']:.2f} "
                     f"to-check {rep['sent_to_review']:.2f}")
    print("\n".join(lines))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["fit", "test"])
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.mode == "fit":
        data = {rule: (raw, y) for rule, (_, raw, y) in rows("calib").items()}
        fitted = C.fit(data)
        C.PATH.write_text(json.dumps({"arm": ARM, "split": "calib", "miss_rate": 0.10, "hold_rate": 0.10,
                                      "rules": fitted}, ensure_ascii=False, indent=1), encoding="utf-8")
        for rule, t in fitted.items():
            th = t["thresholds"]
            print(f"{rule:14} publish < {th['t_publish']:.3f}  fix > {th['t_fix']:.3f}  points {t['points']}")
        res = table("calib", C.Confidence())
        (OUT / "calib.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    else:
        res = table("test", C.Confidence())
        (OUT / "test.json").write_text(json.dumps(res, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
