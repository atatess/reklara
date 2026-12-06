"""Case-level comparisons on Board filings. Earlier meetings proxy label availability."""
from collections import Counter, defaultdict

from . import metrics
from .pipeline import probabilities

SEVERITY = {"publish": 0, "escalate": 1, "fix": 2}


def overall(decisions):
    return max(decisions, key=SEVERITY.__getitem__)


def replay(calib, cal_margins, test, test_margins, config, specialists):
    if max(row["meeting"] for row in calib) >= min(row["meeting"] for row in test):
        raise ValueError("Initial calibration must precede all test meetings")
    history = defaultdict(list)
    cases = defaultdict(dict)
    for rows, margins, is_test in ((calib, cal_margins, False), (test, test_margins, True)):
        if len(rows) != len(margins):
            raise ValueError("Expected one ordered score per rule row")
        for row, p in zip(rows, probabilities(margins, rows, config)):
            m, rule = row["meeting"], row["rule"]
            history[m, rule].append((row["label"], p))
            if is_test:
                case = cases[m, row["case_id"]]
                if rule in case:
                    raise ValueError(f"Duplicate rule row {row['id']}")
                case[rule] = (row["label"], p)

    reports = {}
    for name, rules, rolling in (
        ("fixed_general", ["genel"], False),
        ("fixed_specialists", specialists, False),
        ("fixed_general_hidden", ["genel", "ortulu_reklam"], False),
        ("rolling_general", ["genel"], True),
        ("rolling_general_hidden", ["genel", "ortulu_reklam"], True),
    ):
        counts = {y: Counter() for y in (0, 1)}
        excluded = 0
        thresholds = {}
        for (meeting, _), scores in sorted(cases.items()):
            if "genel" not in scores or (name == "fixed_specialists" and any(r not in scores for r in rules)):
                excluded += 1
                continue
            decisions = []
            for rule in rules:
                if rule not in scores:
                    continue  # two historical files have only an overall verdict
                key = (meeting, rule)
                if key not in thresholds:
                    fixed = config[rule]["thresholds"]
                    if rolling:
                        prior = [x for m in range(meeting - 5, meeting) for x in history[m, rule]]
                        thresholds[key] = metrics.triage_thresholds([p for y, p in prior], [y for y, p in prior],
                                                                   fixed["miss_rate"], fixed["hold_rate"])
                    else:
                        thresholds[key] = fixed
                decisions.append(metrics.triage([scores[rule][1]], thresholds[key])[0])
            counts[scores["genel"][0]][overall(decisions)] += 1
        reports[name] = {"violations": dict(counts[1]), "cleared": dict(counts[0]), "excluded": excluded}
    return reports
