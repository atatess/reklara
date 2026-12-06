"""Scoring, calibration and triage thresholds. NumPy only.

Convention: `margin` is logit(EVET) - logit(HAYIR); label 1 = violation.
"""

from __future__ import annotations

import numpy as np


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-np.clip(np.asarray(x, dtype=float), -60, 60)))


def auroc(y, score) -> float:
    y = np.asarray(y)
    score = np.asarray(score, dtype=float)
    pos, neg = score[y == 1], score[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    order = np.argsort(score, kind="mergesort")
    ranks = np.empty(len(score))
    sorted_scores = score[order]
    i = 0
    while i < len(score):  # average ranks over ties
        j = i
        while j + 1 < len(score) and sorted_scores[j + 1] == sorted_scores[i]:
            j += 1
        ranks[order[i: j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return float((ranks[y == 1].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def brier(y, p) -> float:
    return float(np.mean((np.asarray(p, dtype=float) - np.asarray(y)) ** 2))


def ece(y, p, bins: int = 10) -> float:
    """Expected calibration error of P(violation), equal-width bins."""
    y, p = np.asarray(y), np.asarray(p, dtype=float)
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    total = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            total += m.mean() * abs(y[m].mean() - p[m].mean())
    return float(total)


def fit_platt(margin, y, iters: int = 100, l2: float = 1e-4) -> tuple[float, float]:
    """Fit p = sigmoid(a * margin + b) on a calibration split.

    Damped Newton: a step is halved until the loss goes down, and a is kept positive and
    bounded, so a split the margin cannot separate gives a flat fit instead of diverging.
    """
    x = np.asarray(margin, dtype=float)
    y = np.asarray(y, dtype=float)
    scale = x.std() or 1.0
    xs = (x - x.mean()) / scale

    def loss(a, b):
        z = a * xs + b
        return float(np.mean(np.logaddexp(0, z) - y * z) + 0.5 * l2 * a * a)

    base = float(np.clip(y.mean(), 1e-3, 1 - 1e-3))
    a, b = 0.0, float(np.log(base / (1 - base)))
    cur = loss(a, b)
    for _ in range(iters):
        p = sigmoid(a * xs + b)
        w = p * (1 - p) + 1e-6
        g = np.array([np.mean((p - y) * xs) + l2 * a, np.mean(p - y)])
        h = np.array([[np.mean(w * xs * xs) + l2, np.mean(w * xs)],
                      [np.mean(w * xs), np.mean(w)]])
        step = np.linalg.solve(h, g)
        t = 1.0
        while t > 1e-4:
            na, nb = float(np.clip(a - t * step[0], 0.0, 20.0)), float(np.clip(b - t * step[1], -20.0, 20.0))
            nxt = loss(na, nb)
            if nxt <= cur:
                break
            t /= 2
        if t <= 1e-4 or cur - nxt < 1e-10:
            break
        a, b, cur = na, nb, nxt
    return float(a / scale), float(b - a * x.mean() / scale)


def apply_platt(margin, ab) -> np.ndarray:
    return sigmoid(ab[0] * np.asarray(margin, dtype=float) + ab[1])


def triage_thresholds(p_cal, y_cal, miss_rate: float = 0.05, hold_rate: float = 0.10) -> dict:
    """Split-conformal, class-conditional thresholds on calibrated P(violation).

    publish  if p <  t_publish : a true violation lands here with prob <= miss_rate
    fix      if p >  t_fix     : a compliant ad lands here with prob <= hold_rate
    escalate otherwise
    Both guarantees assume new ads are exchangeable with the calibration split.
    """
    p_cal, y_cal = np.asarray(p_cal, dtype=float), np.asarray(y_cal)
    pos = np.sort(p_cal[y_cal == 1])
    neg = np.sort(p_cal[y_cal == 0])
    k = int(np.floor(miss_rate * (len(pos) + 1)))
    t_publish = float(pos[k - 1]) if k >= 1 else 0.0  # k-th smallest violation score
    k = int(np.floor(hold_rate * (len(neg) + 1)))
    t_fix = float(neg[len(neg) - k]) if k >= 1 else 1.0  # k-th largest compliant score
    if t_publish > t_fix:  # classes separate cleanly: no escalation band needed
        t_publish = t_fix = (t_publish + t_fix) / 2
    return {"t_publish": t_publish, "t_fix": t_fix,
            "miss_rate": miss_rate, "hold_rate": hold_rate,
            "n_violation": int(len(pos)), "n_compliant": int(len(neg))}


def triage(p, th: dict) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    out = np.full(p.shape, "escalate", dtype=object)
    out[p < th["t_publish"]] = "publish"
    out[p > th["t_fix"]] = "fix"
    return out


def report(y, p, th: dict | None = None) -> dict:
    y, p = np.asarray(y), np.asarray(p, dtype=float)
    out = {
        "n": int(len(y)),
        "violation_rate": float(y.mean()) if len(y) else float("nan"),
        "auroc": auroc(y, p),
        "brier": brier(y, p),
        "ece": ece(y, p),
        "accuracy@0.5": float(((p >= 0.5) == (y == 1)).mean()),
    }
    if th is not None:
        d = triage(p, th)
        n_pos, n_neg = max(int((y == 1).sum()), 1), max(int((y == 0).sum()), 1)
        out.update({
            "violations_caught": float(((d == "fix") & (y == 1)).sum() / n_pos),
            "violations_missed": float(((d == "publish") & (y == 1)).sum() / n_pos),
            "compliant_held": float(((d == "fix") & (y == 0)).sum() / n_neg),
            "sent_to_review": float((d == "escalate").mean()),
        })
    return out
