import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("build_v3", ROOT / "scripts/11_build_v3_train.py")
build_v3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_v3)


def row(i, rule, label, meeting=300, advertiser=None):
    return {"id": f"c{i}:{rule}", "case_id": f"c{i}", "rule": rule, "label": label, "meeting": meeting,
            "group": advertiser or f"adv{i}", "source": "rk_bulletin"}


def test_older_row_filters_and_released_rows_pass_through():
    rows = [row(1, "ispat", 1), row(2, "ispat", 1, meeting=350), row(3, "genel", 0)]
    rows += [row(i, "genel", 1, advertiser="same publisher") for i in range(10, 25)]
    cases = {r["case_id"]: {"label": "violation", "decision": "", "respondent": r["group"]} for r in rows}
    kept, dropped = build_v3.filter_old_rows(rows, cases, cap=10)
    ids = {r["case_id"] for r in kept}
    assert "c1" not in ids and "c2" in ids and "c3" in ids
    assert dropped["rule_without_old_rows"] == 1 and dropped["advertiser_cap"] == 5
    assert [r["source"] for r in kept if r["case_id"] == "c2"] == ["rk_bulletin"]
