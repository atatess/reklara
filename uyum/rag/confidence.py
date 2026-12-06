"""Turn Ember's stated probability into a calibrated one and a triage band (MET-47).

Ember's "olasilik" is ordered but not calibrated: on the calibration decisions, an answer of 5% meant a
Board violation about one time in three. Per rule, `fit` maps Ember's number to the violation rate seen on
the calibration split (isotonic, pulled towards the rule's base rate where there are few examples), and picks
the team's triage thresholds on the mapped value (`metrics.triage_thresholds`):

    publish   "no finding": at most `miss_rate` of violations land here (10%: with 16 calibration violations on disclosure, 5% cannot be certified)
    fix       "fix":  at most `hold_rate` of cleared cases land here
    escalate  "check this": everything in between

The thresholds are class-conditional, so they do not depend on how common violations are. The calibrated
probability does: it is a rate among ads the Board was asked about, which are mostly violations. Show the
band to sellers, not the percentage, until real posts (MET-22) allow a recalibration.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from uyum import metrics

PATH = Path(__file__).resolve().parents[2] / "data/rag/confidence_ember_law.json"
BANDS = {"publish": "Belirgin bir sorun bulunmadı", "escalate": "Kontrol edilmeli", "fix": "Düzeltilmeli"}


def _pav(x, y, w):
    """Weighted pool-adjacent-violators: non-decreasing fit of y over sorted x."""
    blocks = [[xi, yi, wi] for xi, yi, wi in zip(x, y, w)]
    out = []
    for b in blocks:
        out.append(b)
        while len(out) > 1 and out[-2][1] > out[-1][1]:
            a, c = out.pop(-2), out.pop()
            wt = a[2] + c[2]
            out.append([a[0], (a[1] * a[2] + c[1] * c[2]) / wt, wt])
    return out


def fit_rule(raw, y, prior_weight: float = 4.0) -> list[list[float]]:
    """Isotonic map from raw score to violation rate, as [[raw, rate], ...] breakpoints.

    Each distinct raw value starts from its observed rate with `prior_weight` pseudo-cases at the rule's base
    rate, so a value seen twice does not get a rate of 0 or 1.
    """
    raw, y = np.asarray(raw, dtype=float), np.asarray(y, dtype=float)
    base = float(y.mean())
    xs = np.unique(raw)
    rates = [(y[raw == v].sum() + prior_weight * base) / ((raw == v).sum() + prior_weight) for v in xs]
    weights = [(raw == v).sum() + prior_weight for v in xs]
    pooled = _pav(list(xs), rates, weights)
    # Each pooled block covers several raw values; keep one point per distinct raw value.
    points, i = [], 0
    for v in xs:
        while i + 1 < len(pooled) and pooled[i + 1][0] <= v:
            i += 1
        points.append([float(v), round(float(pooled[i][1]), 4)])
    return points


def calibrated(points, raw) -> float:
    xs, ps = zip(*points)
    return float(np.interp(raw, xs, ps))


def fit(rows: dict[str, tuple[list, list]], miss_rate=0.10, hold_rate=0.10) -> dict:
    """rows: rule -> (raw scores 0-100, Board labels 0/1), from the calibration split only."""
    out = {}
    for rule, (raw, y) in rows.items():
        points = fit_rule(raw, y)
        p = [calibrated(points, r) for r in raw]
        th = metrics.triage_thresholds(p, y, miss_rate=miss_rate, hold_rate=hold_rate)
        out[rule] = {"points": points, "thresholds": th, "n": len(y), "violation_rate": round(float(np.mean(y)), 4)}
    return out


class Confidence:
    def __init__(self, path: Path | str = PATH, table: dict | None = None):
        self.table = table if table is not None else json.loads(Path(path).read_text(encoding="utf-8"))["rules"]

    def __contains__(self, rule):
        return rule in self.table

    def score(self, rule: str, raw: float | None) -> dict:
        """Calibrated probability, triage decision and band label for one rule."""
        if raw is None or rule not in self.table:
            return {"p_violation": None, "decision": "escalate", "band": BANDS["escalate"]}
        t = self.table[rule]
        p = calibrated(t["points"], raw)
        decision = str(metrics.triage([p], t["thresholds"])[0])
        return {"p_violation": round(p, 4), "decision": decision, "band": BANDS[decision], "raw": raw}
