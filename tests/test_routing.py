import csv
from pathlib import Path

import pytest

from uyum import batch, serve

ROOT = Path(__file__).resolve().parents[1]
SMOKE = ROOT / "data/ads/mockups_smoke.csv"
CFG = {"platt": [1, 0], "thresholds": {"t_publish": .1, "t_fix": .9}}
RULES_ON = ("ortulu_reklam", "indirim_fiyat", "ispat", "sunum", "genel")


@pytest.fixture
def scored(monkeypatch):
    """A fake model that finds nothing wrong, recording what it was asked."""
    calls = []

    def score(model, processor, examples, **kwargs):
        calls.extend(examples)
        return [-9.] * len(examples)
    monkeypatch.setattr(serve.M, "score", score)
    return calls


def checker():
    return serve.Checker(None, None, {"rules": {r: CFG for r in RULES_ON}})


def test_every_mockup_can_reach_publish(scored, tmp_path):
    summary = batch.run(checker(), batch.read_ads(SMOKE), tmp_path / "out.csv")
    assert summary["publish"] == 8 and summary["error"] == 0
    rows = list(csv.DictReader(open(tmp_path / "out.csv", encoding="utf-8-sig")))
    routed = lambda ad: {r["rule"] for r in rows if r["id"] == ad and r["rule_route"] != "skipped"}
    assert routed("p1_after") == routed("p2_before") == {"ortulu_reklam", "sunum"}
    assert routed("p3_before") == routed("p3_after") == {"indirim_fiyat", "sunum"}


def test_discount_ad_is_judged_by_the_model_and_can_be_fixed(monkeypatch):
    monkeypatch.setattr(serve.M, "score", lambda m, p, examples, **kw: [9.] * len(examples))
    out = checker().check("%70'e varan indirim!", sponsorship_confirmed=False)
    assert out["decision"] == "fix" and out["scope"] == ["indirim_fiyat"]
    assert out["rules"][0]["articles"] == ["Madde 14", "Madde 13"] and out["rules"][0]["note"]


def test_claims_and_unknowns_still_reach_a_person(scored):
    out = checker().check("Türkiye'nin 1 numaralı serumu", sponsorship_confirmed=False)
    assert out["decision"] == "escalate" and "ispat" in out["scope"]
    # Image writing not sent: nothing can be ruled out for lack of a cue.
    image = str(ROOT / "data/ads/images/example_001.png")
    out = checker().check("Yeni sezon", image=image, sponsorship_confirmed=False)
    assert out["scope"] == ["indirim_fiyat", "ispat", "sunum"] and out["decision"] == "escalate"
    # Unknown sponsorship keeps the disclosure rule in.
    assert "ortulu_reklam" in checker().check("Yeni sezon")["scope"]
    # Nothing applicable is not the same as clean.
    out = checker().check("Yeni sezon", sponsorship_confirmed=False)
    assert out["scope"] == [] and out["decision"] == "escalate" and out["review_reason"]
    assert checker().check(sponsorship_confirmed=False)["decision"] == "escalate"


def test_explicit_rules_are_not_filtered(scored):
    out = checker().check("Yeni sezon", rules=["ispat", "genel"])
    assert out["scope"] == ["ispat", "genel"] and out["skipped"] == [] and not scored


def test_one_failing_ad_does_not_stop_the_batch(tmp_path):
    class Flaky:
        def check(self, text, **kwargs):
            if text == "a":
                raise RuntimeError("out of memory")
            return {"decision": "publish", "rules": [], "skipped": []}
    ads = [{"id": i, "expected": "publish", "check": {"text": i}} for i in "ab"]
    summary = batch.run(Flaky(), ads, tmp_path / "out.csv")
    assert summary["error"] == summary["publish"] == 1 and len(summary["mismatched"]) == 1


def test_platform_pilot_manifest_loads():
    if not (ROOT / "data/ads/platform_tr_20261204").exists():
        pytest.skip("third-party ad screenshots are not in the public repo")
    ads = batch.read_ads(ROOT / "data/ads/platform_tr_20261204/curated.csv", own_brand_ads=True)
    assert len(ads) == 49
    assert all(a["check"]["sponsorship_confirmed"] is False and a["check"]["image"] for a in ads)
