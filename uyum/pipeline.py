"""Calibrate margins, pick triage thresholds, and report, per rule."""

from __future__ import annotations

import json

import numpy as np

from . import metrics

MIN_PER_CLASS = 15  # below this a rule borrows the pooled calibration


def _arr(examples, key):
    return np.array([e[key] for e in examples])


def calibrate(margin_cal, cal_examples, miss_rate=0.05, hold_rate=0.10) -> dict:
    """-> {rule: {"platt": [a, b], "thresholds": {...}}, "_pooled": {...}}"""
    y, rules = _arr(cal_examples, "label"), _arr(cal_examples, "rule")
    margin_cal = np.asarray(margin_cal, dtype=float)

    def fit(mask):
        ab = metrics.fit_platt(margin_cal[mask], y[mask])
        p = metrics.apply_platt(margin_cal[mask], ab)
        return {"platt": list(ab), "thresholds": metrics.triage_thresholds(p, y[mask], miss_rate, hold_rate)}

    cfg = {"_pooled": fit(np.ones(len(y), dtype=bool))}
    for rule in sorted(set(rules)):
        m = rules == rule
        enough = min((y[m] == 1).sum(), (y[m] == 0).sum()) >= MIN_PER_CLASS
        cfg[rule] = fit(m) if enough else dict(cfg["_pooled"], borrowed=True)
    return cfg


def probabilities(margin, examples, cfg) -> np.ndarray:
    margin = np.asarray(margin, dtype=float)
    p = np.empty(len(margin))
    for i, e in enumerate(examples):
        p[i] = metrics.apply_platt(margin[i], cfg.get(e["rule"], cfg["_pooled"])["platt"])
    return p


def evaluate(margin, examples, cfg) -> dict:
    """Per-rule report on a held-out split, using cfg from `calibrate`."""
    y, rules = _arr(examples, "label"), _arr(examples, "rule")
    p = probabilities(margin, examples, cfg)
    out = {}
    for rule in sorted(set(rules)):
        m = rules == rule
        out[rule] = metrics.report(y[m], p[m], cfg.get(rule, cfg["_pooled"])["thresholds"])
    return out


def table(reports: dict[str, dict], cols=("n", "violation_rate", "auroc", "ece", "violations_caught",
                                          "violations_missed", "compliant_held", "sent_to_review")) -> str:
    """reports: {method: {rule: report}} -> fixed-width text table."""
    lines = [f"{'method':12}{'rule':18}" + "".join(f"{c[:11]:>12}" for c in cols)]
    for method, by_rule in reports.items():
        for rule, r in by_rule.items():
            cells = "".join(f"{r[c]:>12d}" if c == "n" else f"{r.get(c, float('nan')):>12.3f}" for c in cols)
            lines.append(f"{method:12}{rule:18}{cells}")
    return "\n".join(lines)


def save_config(path, cfg, extra: dict | None = None) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"rules": cfg, **(extra or {})}, f, ensure_ascii=False, indent=1)
